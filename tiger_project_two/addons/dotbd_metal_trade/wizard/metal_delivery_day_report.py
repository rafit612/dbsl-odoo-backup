from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.product import _fmt, counts_text

KINDS = [('delivery', 'Delivery Report'), ('to_bill', 'Bill To Create')]


class MetalDeliveryDayReport(models.TransientModel):
    """What left each warehouse: date, invoice, product, customer and kg, one section per warehouse with its total —
    the store's daily delivery report — and, from the same rows, the goods that left but have no bill yet
    ("Bill To Create"). Client 2026-10-26."""
    _name = 'metal.delivery.day.report'
    _description = 'Daily Delivery Report'

    def _default_date_from(self):
        # the bill report looks back to the beginning: an unbilled delivery of last month still needs its bill
        return False if self.env.context.get('default_kind') == 'to_bill' else fields.Date.context_today(self)

    kind = fields.Selection(KINDS, 'Report', required=True, default='delivery')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    date_from = fields.Date('From', default=_default_date_from, help="Empty: from the first delivery.")
    date_to = fields.Date('To', required=True, default=fields.Date.context_today)
    warehouse_ids = fields.Many2many('stock.warehouse', string='Warehouses', domain="[('company_id', '=', company_id)]",
                                     help="Leave empty for every warehouse.")
    location_ids = fields.Many2many('stock.location', string='Stores',
                                    domain="[('usage', '=', 'internal'), ('company_id', '=', company_id)]",
                                    help="Only what left these stores (and the locations inside them). Leave empty "
                                         "for every store.")
    include_returns = fields.Boolean('Customer Returns', default=True,
                                     help="Goods brought back by customers, as negative kg.")

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for report in self:
            if report.date_from and report.date_from > report.date_to:
                raise UserError(self.env._('The start date is after the end date.'))

    def _utc(self, day, end=False):
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        moment = datetime.combine(day + timedelta(days=1) if end else day, time.min)
        return tz.localize(moment).astimezone(pytz.utc).replace(tzinfo=None)

    def _domain(self):
        self.ensure_one()
        domain = [('company_id', '=', self.company_id.id), ('date', '<', self._utc(self.date_to, end=True))]
        if self.date_from:
            domain.append(('date', '>=', self._utc(self.date_from)))
        if self.warehouse_ids:
            domain.append(('warehouse_id', 'in', self.warehouse_ids.ids))
        if self.location_ids:
            domain.append(('location_id', 'child_of', self.location_ids.ids))
        if self.kind == 'to_bill' or not self.include_returns:
            domain.append(('kind', '=', 'delivery'))
        return domain

    def _local_date(self, value):
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        return pytz.utc.localize(value).astimezone(tz).date()

    # ------------------------------------------------------------------ what is still to bill

    @api.model
    def _mt_unbilled(self, sale_lines, company):
        """{(picking id, sale line id): kg delivered on that picking for that line and not invoiced yet}.

        An order line is billed in the order its goods left: the oldest deliveries count as invoiced first, so what
        is left to bill sits on the newest ones. Returns lower what is left to bill; a draft invoice counts as made.
        """
        result = {}
        rows = self.env['metal.delivery.report'].search(
            [('sale_line_id', 'in', sale_lines.ids), ('company_id', '=', company.id)], order='date, id')
        by_line = defaultdict(lambda: self.env['metal.delivery.report'])
        for row in rows:
            by_line[row.sale_line_id] |= row
        for line, line_rows in by_line.items():
            product_uom = line.product_id.uom_id
            invoiced = line.product_uom_id._compute_quantity(line.qty_invoiced, product_uom, round=False) \
                if line.product_uom_id else line.qty_invoiced
            left = max(sum(line_rows.mapped('weight_qty')) - invoiced, 0.0)
            per_picking = defaultdict(float)
            order = []
            for row in line_rows.filtered(lambda r: r.kind == 'delivery'):
                if row.picking_id.id not in per_picking:
                    order.append(row.picking_id.id)
                per_picking[row.picking_id.id] += row.weight_qty
            for picking_id in reversed(order):  # newest first
                unbilled = min(per_picking[picking_id], left)
                left -= unbilled
                result[(picking_id, line.id)] = unbilled
        return result

    @api.model
    def _mt_unit_price(self, line, company):
        """Net price per product unit of an order line, in company currency."""
        if not line or not line.product_uom_qty:
            return 0.0
        price = line.price_subtotal / line.product_uom_qty
        if line.product_uom_id and line.product_uom_id != line.product_id.uom_id:
            price = line.product_uom_id._compute_price(price, line.product_id.uom_id)
        if line.currency_id and line.currency_id != company.currency_id:
            price = line.currency_id._convert(price, company.currency_id, company, fields.Date.context_today(self))
        return price

    # ------------------------------------------------------------------ the rows

    def _sections(self):
        """[{warehouse, rows: [...], kg, to_bill_kg, amount}], one row per delivery, product and customer (the coils of
        one product on one delivery are summed). The bill report keeps only the rows with kg still to bill."""
        self.ensure_one()
        lines = self.env['metal.delivery.report'].search(self._domain(), order='date, id')
        unbilled = self._mt_unbilled(lines.sale_line_id, self.company_id)
        currency = self.company_id.currency_id
        grouped = defaultdict(lambda: {'kg': 0.0, 'to_bill': 0.0, 'amount': 0.0, 'counts': defaultdict(float),
                                       'lines': self.env['metal.delivery.report']})
        for line in lines:
            key = (line.warehouse_id, line.picking_id, line.product_id, line.partner_id, line.kind)
            row = grouped[key]
            row['kg'] += line.weight_qty
            if line.count_uom_id:
                row['counts'][line.count_uom_id] += line.count_qty
            row['lines'] |= line
        for row in grouped.values():
            done = set()
            for line in row['lines'].filtered(lambda l: l.kind == 'delivery'):
                if not line.sale_line_id:  # goods left without an order: nothing will bill them
                    row['to_bill'] += line.weight_qty
                    continue
                key = (line.picking_id.id, line.sale_line_id.id)
                if key in done:
                    continue
                done.add(key)
                kg = min(unbilled.get(key, 0.0), sum(row['lines'].filtered(
                    lambda l: l.sale_line_id == line.sale_line_id and l.kind == 'delivery').mapped('weight_qty')))
                row['to_bill'] += kg
                row['amount'] += kg * self._mt_unit_price(line.sale_line_id.sudo(), self.company_id)
        sections = {}
        for (warehouse, picking, product, partner, kind), row in grouped.items():
            if self.kind == 'to_bill' and product.uom_id.compare(row['to_bill'], 0) <= 0:
                continue
            first = row['lines'][0]
            section = sections.setdefault(warehouse, {
                'warehouse': warehouse.name or self.env._('No warehouse'), 'rows': [], 'kg': 0.0, 'to_bill_kg': 0.0,
                'amount': 0.0, 'counts': defaultdict(float)})
            invoices = ', '.join(dict.fromkeys(n for n in row['lines'].mapped('invoice_names') if n))
            to_bill = row['to_bill'] if kind == 'delivery' else 0.0
            if kind == 'return':
                status = self.env._('Return')
            elif product.uom_id.compare(to_bill, 0) <= 0:
                # no invoice and nothing left to bill: the goods came back
                status = self.env._('Billed') if invoices else self.env._('Nothing to bill')
            elif not first.order_id:
                status = self.env._('No sales order')
            elif invoices:
                status = self.env._('Partly billed')
            else:
                status = self.env._('Bill to create')
            section['rows'].append({
                'date': fields.Date.to_string(self._local_date(first.date)),
                'invoice': invoices or self.env._('Not invoiced'), 'invoiced': bool(invoices),
                'order': first.order_id.name or '', 'delivery': picking.name or '',
                'product': product.display_name, 'customer': partner.display_name or '',
                'kg': row['kg'], 'kg_text': _fmt(row['kg']), 'counts': counts_text(row['counts']),
                'to_bill_kg': to_bill, 'to_bill_text': _fmt(to_bill), 'status': status,
                'to_bill': product.uom_id.compare(to_bill, 0) > 0,
                'amount': row['amount'], 'amount_text': currency.format(row['amount']) if row['amount'] else '',
                'kind': kind,
            })
            section['kg'] += row['kg']
            section['to_bill_kg'] += to_bill
            section['amount'] += row['amount']
            for uom, qty in row['counts'].items():
                section['counts'][uom] += qty
        result = sorted(sections.values(), key=lambda s: s['warehouse'])
        for section in result:
            section['rows'].sort(key=lambda r: (r['date'], r['invoice'], r['delivery'], r['product']))
            section['kg_text'] = _fmt(section['kg'])
            section['to_bill_text'] = _fmt(section['to_bill_kg'])
            section['amount_text'] = currency.format(section['amount'])
            section['counts_text'] = counts_text(section['counts'])
        return result

    def _report_data(self):
        self.ensure_one()
        sections = self._sections()
        counts = defaultdict(float)
        for section in sections:
            for uom, qty in section['counts'].items():
                counts[uom] += qty
        if not self.date_from:
            period = self.env._('up to %s', fields.Date.to_string(self.date_to))
        elif self.date_from == self.date_to:
            period = fields.Date.to_string(self.date_from)
        else:
            period = '%s – %s' % (fields.Date.to_string(self.date_from), fields.Date.to_string(self.date_to))
        to_bill = sum(s['to_bill_kg'] for s in sections)
        return {'sections': sections, 'kg_text': _fmt(sum(s['kg'] for s in sections)), 'counts_text': counts_text(counts),
                'to_bill_text': _fmt(to_bill), 'has_to_bill': bool(to_bill),
                'amount_text': self.company_id.currency_id.format(sum(s['amount'] for s in sections)),
                'period': period, 'stores': ', '.join(self.location_ids.mapped('complete_name')),
                'title': self.env._('BILL TO CREATE') if self.kind == 'to_bill' else self.env._('DELIVERY REPORT')}

    def action_print(self):
        self.ensure_one()
        if not self._sections():
            raise UserError(self.env._('Every delivery of this period has its bill.') if self.kind == 'to_bill'
                            else self.env._('Nothing was delivered in this period.'))
        return self.env.ref('dotbd_metal_trade.action_report_metal_delivery_day').report_action(self)

    def action_view(self):
        """The same rows on screen, grouped by warehouse, to filter or export."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_delivery_report')
        domain = self._domain()
        if self.kind == 'to_bill':
            rows = self.env['metal.delivery.report'].search(domain)
            unbilled = self._mt_unbilled(rows.sale_line_id, self.company_id)
            keep = rows.filtered(lambda r: not r.sale_line_id or unbilled.get((r.picking_id.id, r.sale_line_id.id)))
            domain = [('id', 'in', keep.ids)]
        data = self._report_data()
        action.update({'domain': domain, 'context': {'group_by': ['warehouse_id'], 'create': False},
                       'view_mode': 'list,pivot,graph',
                       'views': [(False, 'list'), (False, 'pivot'), (False, 'graph')],
                       'name': '%s %s' % (dict(KINDS)[self.kind], data['period'])})
        return action
