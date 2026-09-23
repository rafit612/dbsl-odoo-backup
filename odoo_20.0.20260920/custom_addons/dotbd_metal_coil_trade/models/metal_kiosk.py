from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models

from .metal_access import require_feature
from .product import _fmt


class MetalKiosk(models.AbstractModel):
    """Data for the sales and inventory kiosk screens (03 AD-10)."""
    _name = 'metal.kiosk'
    _description = 'Metal Trade Kiosk Data'

    @api.model
    def _day_bounds(self):
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        today = datetime.now(tz).date()
        start = tz.localize(datetime.combine(today, time.min)).astimezone(pytz.utc).replace(tzinfo=None)
        return start, start + timedelta(days=1)

    @api.model
    def _warehouses(self):
        return [{'id': wh.id, 'name': wh.name, 'code': wh.code}
                for wh in self.env['stock.warehouse'].search([('company_id', 'in', self.env.companies.ids)])]

    @api.model
    def _local_time(self, value):
        return fields.Datetime.context_timestamp(self, value).strftime('%d %b %H:%M') if value else ''

    @api.model
    def _picking_weight(self, picking):
        moves = picking.move_ids.filtered(lambda m: m.state != 'cancel')
        units = moves.product_id.uom_id
        weight = sum(moves.mapped('product_qty'))
        return '%s %s' % (_fmt(weight), units[:1].name or '') if len(units) <= 1 else _fmt(weight)

    @api.model
    def _delivery_card(self, picking):
        order = picking.sale_id
        currency = picking.company_id.currency_id
        due = order.mt_previous_due if order and self.env.user.has_group('dotbd_metal_coil_trade.group_customer_due') else 0.0
        return {
            'id': picking.id,
            'name': picking.name,
            'sale_id': order.id,
            'sale_name': order.name or picking.origin or '',
            'partner': picking.partner_id.display_name or '',
            'scheduled': self._local_time(picking.scheduled_date),
            'warehouse': picking.picking_type_id.warehouse_id.code or '',
            'weight': self._picking_weight(picking),
            'items': picking.mt_count_summary or '',
            'ready': picking.state == 'assigned' and not picking.mt_has_shortage,
            'short': picking.mt_has_shortage,
            'state': dict(picking._fields['state']._description_selection(self.env)).get(picking.state),
            'payment': dict(order._fields['mt_payment_state']._description_selection(self.env)).get(order.mt_payment_state) if order else '',
            'due': currency.format(due) if due else '',
            'backorder': bool(picking.backorder_id),
        }

    @api.model
    def get_sales_data(self, warehouse_id=False):
        require_feature(self.env, 'group_sales_kiosk', self.env._('Sales Kiosk'))
        start, end = self._day_bounds()
        domain = [('picking_type_code', '=', 'outgoing'), ('state', 'not in', ('draft', 'done', 'cancel')),
                  ('sale_id', '!=', False), ('company_id', 'in', self.env.companies.ids)]
        if warehouse_id:
            domain.append(('picking_type_id.warehouse_id', '=', warehouse_id))
        pickings = self.env['stock.picking'].search(domain, order='scheduled_date, id', limit=300)
        late = pickings.filtered(lambda p: p.scheduled_date < start)
        today = pickings.filtered(lambda p: start <= p.scheduled_date < end)
        upcoming = pickings - late - today
        return_domain = [('mt_adjust_state', '=', 'pending'), ('company_id', 'in', self.env.companies.ids)]
        if warehouse_id:
            return_domain.append(('picking_type_id.warehouse_id', '=', warehouse_id))
        returns = self.env['stock.picking'].search(return_domain, order='date_done desc', limit=100)
        return {
            'warehouses': self._warehouses(),
            'late': [self._delivery_card(p) for p in late],
            'today': [self._delivery_card(p) for p in today],
            'upcoming': [self._delivery_card(p) for p in upcoming],
            'returns': [dict(self._delivery_card(p), scheduled=self._local_time(p.date_done)) for p in returns],
            'refreshed': self._local_time(fields.Datetime.now()),
        }

    @api.model
    def _stock_lines(self, picking):
        lines = []
        own_wh = picking.picking_type_id.warehouse_id
        for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel') and m.product_id.is_storable):
            product = move.product_id
            uom = product.uom_id
            demand = move.product_qty
            reserved = move.uom_id._compute_quantity(move.quantity, uom, round=False)
            missing = max(demand - reserved, 0.0)
            rows = product._mt_stock_by_warehouse(move.company_id)
            elsewhere = [r for r in rows if r['warehouse'] != own_wh and uom.compare(r['free'], 0) > 0]
            if uom.compare(missing, 0) <= 0:
                status = 'ready'
            elif uom.compare(sum(r['free'] for r in elsewhere), missing) >= 0:
                status = 'elsewhere'
            else:
                status = 'short'
            lines.append({
                'product': product.display_name,
                'demand': product._mt_format_qty(demand, move.mt_count_qty, move.mt_count_uom_id),
                'reserved': '%s %s' % (_fmt(reserved), uom.name),
                'missing': '%s %s' % (_fmt(missing), uom.name) if uom.compare(missing, 0) > 0 else '',
                'elsewhere': ' · '.join('%s: %s' % (r['warehouse'].code, product._mt_format_weight_counts(r['free'], r['free_counts']))
                                        for r in elsewhere),
                'status': status,
            })
        return lines

    @api.model
    def get_stock_data(self, warehouse_id=False):
        require_feature(self.env, 'group_stock_kiosk', self.env._('Inventory Kiosk'))
        start, end = self._day_bounds()
        Picking = self.env['stock.picking']
        base = [('company_id', 'in', self.env.companies.ids), ('state', 'not in', ('draft', 'done', 'cancel'))]
        if warehouse_id:
            base.append(('picking_type_id.warehouse_id', '=', warehouse_id))
        deliveries = Picking.search(base + [('picking_type_code', '=', 'outgoing'), ('scheduled_date', '<', end)],
                                    order='scheduled_date, id', limit=200)
        transfers = Picking.search(
            [('company_id', 'in', self.env.companies.ids), ('state', 'not in', ('draft', 'done', 'cancel')),
             ('picking_type_code', '=', 'internal')] + (
                ['|', ('location_dest_id.warehouse_id', '=', warehouse_id), ('picking_type_id.warehouse_id', '=', warehouse_id)]
                if warehouse_id else []),
            order='scheduled_date, id', limit=100)
        returns = Picking.search(base + [('picking_type_code', '=', 'incoming'), ('return_id', '!=', False)],
                                 order='scheduled_date, id', limit=100)
        receipts = Picking.search(base + [('picking_type_code', '=', 'incoming'), ('return_id', '=', False),
                                          ('scheduled_date', '<', end)], order='scheduled_date, id', limit=100)
        process_domain = [('state', '=', 'draft'), ('company_id', 'in', self.env.companies.ids)]
        if warehouse_id:
            process_domain.append(('warehouse_id', '=', warehouse_id))
        processes = self.env['metal.process.order'].search(process_domain, limit=50)

        def card(picking):
            return dict(self._delivery_card(picking),
                        source=picking.location_id.warehouse_id.code or picking.location_id.display_name,
                        destination=picking.location_dest_id.warehouse_id.code or picking.location_dest_id.display_name,
                        for_delivery=picking.mt_source_for_picking_id.name or '')

        return {
            'warehouses': self._warehouses(),
            'deliveries': [dict(card(p), late=p.scheduled_date < start, lines=self._stock_lines(p)) for p in deliveries],
            'transfers': [card(p) for p in transfers],
            'returns': [card(p) for p in returns],
            'receipts': [card(p) for p in receipts],
            'processes': [{
                'id': o.id, 'name': o.name, 'product': o.product_id.display_name, 'lot': o.lot_id.name or '',
                'weight': '%s %s' % (_fmt(o.consumed_qty), o.uom_id.name), 'items': o.output_summary or '',
            } for o in processes],
            'refreshed': self._local_time(fields.Datetime.now()),
        }
