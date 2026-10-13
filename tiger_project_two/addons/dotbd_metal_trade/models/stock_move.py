from odoo import api, fields, models
from odoo.exceptions import UserError

from .product import _fmt


def round_count(count, like):
    """Whole numbers stay whole (coils, pieces); otherwise keep 2 decimals."""
    if float(like).is_integer():
        return float(round(count))
    return round(count, 2)


class StockMove(models.Model):
    _inherit = 'stock.move'

    mt_allowed_count_uom_ids = fields.Many2many('uom.uom', compute='_compute_mt_allowed_count_uom_ids')
    mt_count_uom_id = fields.Many2one('uom.uom', 'Coil/Piece', index='btree_not_null',
                                      domain="[('id', 'in', mt_allowed_count_uom_ids)]")
    mt_count_qty = fields.Float('Coil/Piece Qty', digits='Product Unit', copy=False)
    mt_count_done = fields.Float('Coil/Piece Done', compute='_compute_mt_count_done', digits='Product Unit')
    mt_size = fields.Char('Size', help="Size the customer asked for, from the order line.")
    mt_process_id = fields.Many2one('metal.process.order', 'Processing Order', index='btree_not_null', copy=False)
    mt_process_unit_cost = fields.Float('Processing Unit Cost', digits=0, copy=False)  # unrounded: outputs must add up to the input value
    mt_stock_hint = fields.Char('Stock in Warehouses', compute='_compute_mt_stock_hint')
    mt_location_hint = fields.Char('Stock by Location', compute='_compute_mt_stock_hint')
    # set by "ship directly from the other warehouse"; kept on backorders (copy) so the order line keeps counting it
    mt_sourced_delivery = fields.Boolean('Shipped from Another Warehouse', readonly=True)

    @api.depends('product_id')
    def _compute_mt_allowed_count_uom_ids(self):
        for move in self:
            move.mt_allowed_count_uom_ids = move.product_id.product_tmpl_id.mt_form_ids.count_uom_id

    @api.depends('move_line_ids.mt_count_qty')
    def _compute_mt_count_done(self):
        for move in self:
            move.mt_count_done = sum(move.move_line_ids.mapped('mt_count_qty'))

    def _compute_mt_stock_hint(self):
        for move in self:
            if (move.product_id.is_storable and move.state not in ('done', 'cancel')
                    and move.picking_type_id.code in ('outgoing', 'internal')):
                warehouse = move.location_id.warehouse_id or move.picking_type_id.warehouse_id
                move.mt_stock_hint = move.product_id._mt_stock_hint(move.company_id, warehouse)
                move.mt_location_hint = move.product_id._mt_location_hint(move.company_id, warehouse)
            else:
                move.mt_stock_hint = move.mt_location_hint = False

    def _mt_reserve_lots(self, lots):
        """Reserve exactly these lots for this move, dropping whatever Odoo had reserved."""
        self.ensure_one()
        MoveLine = self.env['stock.move.line'].sudo()
        self.move_line_ids.filtered(lambda ml: ml.state not in ('done', 'cancel')).unlink()
        remaining = self.product_qty
        for lot in lots:
            quants = self.env['stock.quant'].sudo().search([
                ('product_id', '=', self.product_id.id), ('lot_id', '=', lot.id),
                ('location_id', 'child_of', self.location_id.id), ('quantity', '>', 0)])
            for quant in quants:
                take = min(quant.quantity - quant.reserved_quantity, remaining)
                if self.product_id.uom_id.compare(take, 0) <= 0:
                    continue
                MoveLine.create({
                    'move_id': self.id, 'picking_id': self.picking_id.id, 'product_id': self.product_id.id,
                    'product_uom_id': self.product_uom.id, 'quantity': take, 'lot_id': lot.id,
                    'location_id': quant.location_id.id, 'location_dest_id': self.location_dest_id.id,
                    'mt_count_uom_id': self.mt_count_uom_id.id,
                })
                remaining -= take
                if self.product_id.uom_id.compare(remaining, 0) <= 0:
                    return

    def _mt_lines_without_lot(self):
        """Lines of a lot-tracked product that are about to leave without a lot: Odoo refuses them at validation."""
        return self.filtered(lambda m: m.product_id.tracking != 'none' and m.state not in ('done', 'cancel')) \
            .move_line_ids.filtered(lambda l: not l.lot_id and not l.lot_name and not l.product_uom_id.is_zero(l.quantity))

    def _mt_unlabelled_stock(self):
        """Free kg of this product lying in the move's store without any lot (received before lots were used,
        or put in by an adjustment without one)."""
        self.ensure_one()
        quants = self.env['stock.quant'].sudo().search([
            ('product_id', '=', self.product_id.id), ('lot_id', '=', False), ('quantity', '>', 0),
            ('location_id', 'child_of', self.location_id.id), ('location_id.usage', '=', 'internal'),
            ('company_id', '=', self.company_id.id)])
        mine = sum(self.move_line_ids.filtered(lambda l: not l.lot_id).mapped('quantity_product_uom'))
        return max(sum(q.quantity - q.reserved_quantity for q in quants) + mine, 0.0)

    def _mt_supply_lots(self, lots):
        """Reserve these lots; what they cannot cover is taken from stock without a lot, which gets the first
        lot (client 2026-10-13: the store types the right lot instead of meeting Odoo's "supply a lot" error).
        Returns the kg that were given the lot."""
        self.ensure_one()
        self._mt_reserve_lots(lots)
        uom = self.product_id.uom_id
        short = self.product_qty - sum(self.move_line_ids.mapped('quantity_product_uom'))
        if uom.compare(short, 0) <= 0:
            return 0.0
        given = self._mt_give_lot_to_unlabelled_stock(lots[:1], short)
        if given:
            self._mt_reserve_lots(lots)
        return given

    def _mt_give_lot_to_unlabelled_stock(self, lot, qty):
        """Put the lot on up to ``qty`` kg of free stock that has none, store by store. Only the label moves:
        quantity, place and value stay. Told in the chatter of the transfer and of the lot."""
        self.ensure_one()
        product, uom = self.product_id, self.product_id.uom_id
        if product.lot_valuated:
            raise UserError(self.env._(
                "%s is valued per lot: correct its stock without a lot with an inventory adjustment.", product.display_name))
        Quant = self.env['stock.quant'].sudo()
        quants = Quant.search([
            ('product_id', '=', product.id), ('lot_id', '=', False), ('quantity', '>', 0),
            ('location_id', 'child_of', self.location_id.id), ('location_id.usage', '=', 'internal'),
            ('company_id', '=', self.company_id.id)])
        done, places = 0.0, []
        for quant in quants:
            take = min(quant.quantity - quant.reserved_quantity, qty - done)
            if uom.compare(take, 0) <= 0:
                continue
            location, package, owner, in_date = quant.location_id, quant.package_id, quant.owner_id, quant.in_date
            Quant._update_available_quantity(product, location, -take, package_id=package, owner_id=owner)
            Quant._update_available_quantity(product, location, take, lot_id=lot, package_id=package, owner_id=owner,
                                             in_date=in_date)
            done += take
            places.append('%s: %s %s' % (location.complete_name, _fmt(take), uom.name))
            if uom.compare(done, qty) >= 0:
                break
        if done:
            body = self.env._(
                'Lot %(lot)s given to stock of %(product)s that had no lot (%(places)s) by %(user)s.',
                lot=lot.name, product=product.display_name, places='; '.join(places), user=self.env.user.name)
            if self.picking_id:
                self.picking_id.message_post(body=body)
            lot.sudo().message_post(body=body)
        return done

    def _prepare_merge_moves_distinct_fields(self):
        # a coil line and a piece line of the same product must stay separate moves
        return super()._prepare_merge_moves_distinct_fields() + ['mt_count_uom_id']

    # ------------------------------------------------------------------ count on validation

    def _mt_fill_line_counts(self):
        """If the store did not type counts, spread the move count over its lines by weight (03 AD-2)."""
        for move in self:
            if not move.mt_count_qty or move.state in ('done', 'cancel'):
                continue
            lines = move.move_line_ids.filtered(lambda l: not l.product_uom_id.is_zero(l.quantity))
            if not lines or any(lines.mapped('mt_count_qty')):
                continue
            demand = move.product_qty
            done = sum(lines.mapped('quantity_product_uom'))
            if not done:
                continue
            if move.product_id.uom_id.compare(done, demand) >= 0:
                total = move.mt_count_qty
            else:
                total = round_count(move.mt_count_qty * done / demand, move.mt_count_qty) if demand else 0.0
            remaining = total
            for index, line in enumerate(lines):
                if index == len(lines) - 1:
                    share = max(remaining, 0.0)
                else:
                    share = min(round_count(total * line.quantity_product_uom / done, total), max(remaining, 0.0))
                    remaining -= share
                line.write({'mt_count_qty': share, 'mt_count_uom_id': line.mt_count_uom_id.id or move.mt_count_uom_id.id})

    def _action_done(self, cancel_backorder=False):
        self._mt_fill_line_counts()
        moves = super()._action_done(cancel_backorder=cancel_backorder)
        for move in moves.filtered(lambda m: m.state == 'done'):
            done_count = sum(move.move_line_ids.mapped('mt_count_qty'))
            if done_count or move.mt_count_qty:
                move.mt_count_qty = done_count
        return moves

    def _split(self, qty, restrict_partner_id=False):
        count = self.mt_count_qty
        vals_list = super()._split(qty, restrict_partner_id=restrict_partner_id)
        if vals_list and count:
            done_count = sum(self.move_line_ids.mapped('mt_count_qty'))
            if done_count:
                rest = max(count - done_count, 0.0)
            else:
                original = self.product_qty + qty
                rest = round_count(count * qty / original, count) if original else 0.0
            for vals in vals_list:
                vals['mt_count_qty'] = rest
            self.mt_count_qty = max(count - rest, 0.0)
        return vals_list

    # ------------------------------------------------------------------ LC lots on receipt

    def _mt_lc(self):
        self.ensure_one()
        return self.purchase_line_id.order_id.mt_lc_id

    def _prepare_move_line_vals(self, quantity=None, reserved_quant=None):
        vals = super()._prepare_move_line_vals(quantity=quantity, reserved_quant=reserved_quant)
        vals['mt_count_uom_id'] = self.mt_count_uom_id.id
        lc = self._mt_lc()
        if (lc and not vals.get('lot_id') and self.product_id.tracking == 'lot'
                and self.picking_type_id.use_create_lots):
            # goods of the second shipment get their own lot, so their costs never average with the first
            shipment = self.picking_id.mt_shipment_id
            base = shipment._mt_lot_base() if shipment else lc.name
            lot = self.env['stock.lot']._mt_find_lc_lot(lc, self.product_id, self.company_id, name=base)
            if lot:
                vals['lot_id'] = lot.id
            else:
                vals['lot_name'] = base
        return vals

    # ------------------------------------------------------------------ processing order valuation

    def _get_value_from_production(self, quantity, at_date=None):
        """Output of a processing order is valued at the cost of the consumed input (03 AD-3)."""
        self.ensure_one()
        if not self.mt_process_id or not self._is_in():
            return super()._get_value_from_production(quantity, at_date)
        value = quantity * self.mt_process_unit_cost
        return {
            'value': value,
            'quantity': quantity,
            'description': self.env._(
                '%(value)s for %(quantity)s %(unit)s from processing order %(order)s',
                value=self.company_currency_id.format(value), quantity=quantity,
                unit=self.product_id.uom_id.name, order=self.mt_process_id.name),
        }


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    mt_allowed_count_uom_ids = fields.Many2many('uom.uom', compute='_compute_mt_allowed_count_uom_ids')
    mt_count_uom_id = fields.Many2one(
        'uom.uom', 'Coil/Piece', compute='_compute_mt_count_uom_id', store=True, readonly=False, precompute=True,
        domain="[('id', 'in', mt_allowed_count_uom_ids)]")
    mt_count_qty = fields.Float('Coil/Piece Qty', digits='Product Unit', copy=False)
    mt_lc_id = fields.Many2one(related='lot_id.mt_lc_id', string='LC')

    @api.depends('product_id')
    def _compute_mt_allowed_count_uom_ids(self):
        for line in self:
            line.mt_allowed_count_uom_ids = line.product_id.product_tmpl_id.mt_form_ids.count_uom_id

    @api.depends('move_id.mt_count_uom_id')
    def _compute_mt_count_uom_id(self):
        for line in self:
            line.mt_count_uom_id = line.mt_count_uom_id or line.move_id.mt_count_uom_id

    def _get_aggregated_properties(self, move_line=False, move=False):
        """Delivery slip rows are split per form so coils and pieces of one product print separately."""
        properties = super()._get_aggregated_properties(move_line=move_line, move=move)
        form = (move or move_line.move_id).mt_count_uom_id
        if form:
            properties['line_key'] = '%s_mt%s' % (properties['line_key'], form.id)
        properties['mt_count_uom'] = form
        # a size asked on the order prints on its own row of the delivery slip
        size = (move or move_line.move_id).mt_size
        if size:
            properties['line_key'] = '%s_sz%s' % (properties['line_key'], size)
        properties['mt_size'] = size or ''
        return properties

    def _get_aggregated_product_quantities(self, **kwargs):
        """Delivery slip of a done transfer groups move lines; add the count so the PDF can print it."""
        aggregated = super()._get_aggregated_product_quantities(**kwargs)
        for move_line in self.filtered('mt_count_qty'):
            key = self._get_aggregated_properties(move_line=move_line)['line_key']
            if key in aggregated:
                aggregated[key]['mt_count'] = aggregated[key].get('mt_count', 0.0) + move_line.mt_count_qty
        return aggregated

    def _prepare_new_lot_vals(self):
        vals = super()._prepare_new_lot_vals()
        # the LC of the shipping list the coil came with (an order's next shipment may come under a new LC)
        lc = (self.mt_packing_line_id.packing_id.lc_id or self.move_id.purchase_line_id.order_id.mt_lc_id
              or self.move_id.mt_process_id.lc_id)
        if lc:
            vals['mt_lc_id'] = lc.id
        shipment = self.picking_id.mt_shipment_id
        if shipment:
            vals['mt_shipment_id'] = shipment.id
        packing = self.mt_packing_line_id.packing_id
        if packing:
            vals['mt_packing_id'] = packing.id
        order = self.move_id.purchase_line_id.order_id
        if order:
            vals['mt_purchase_id'] = order.id
        return vals


class StockRule(models.Model):
    _inherit = 'stock.rule'

    def _get_custom_move_fields(self):
        return super()._get_custom_move_fields() + ['mt_count_qty', 'mt_count_uom_id', 'mt_size']


class StockScrap(models.Model):
    _inherit = 'stock.scrap'

    mt_process_id = fields.Many2one('metal.process.order', 'Processing Order', index='btree_not_null', readonly=True)

