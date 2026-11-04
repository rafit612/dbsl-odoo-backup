from collections import defaultdict

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature
from .product import _fmt, counts_text
from .stock_move import round_count


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    mt_shipment_id = fields.Many2one('metal.lc.shipment', 'LC Shipment', index='btree_not_null', copy=False,
                                     check_company=True, help="Partial shipment of the Letter of Credit this "
                                                              "receipt belongs to; its costs stay with it.")
    mt_adjust_state = fields.Selection([
        ('none', 'Not a Sales Return'),
        ('pending', 'Waiting for Decision'),
        ('exchange', 'Exchanged'),
        ('credit', 'Credited'),
        ('no_change', 'No Financial Change'),
    ], string='Return Adjustment', default='none', copy=False, tracking=True, index=True)
    mt_count_summary = fields.Char('Coils / Pieces', compute='_compute_mt_count_summary')
    mt_source_for_picking_id = fields.Many2one(
        'stock.picking', 'Supplies Delivery', copy=False, index='btree_not_null', readonly=True,
        help="Delivery that waits for this transfer.")
    mt_supply_picking_ids = fields.One2many('stock.picking', 'mt_source_for_picking_id', 'Supply Transfers')
    mt_supply_count = fields.Integer('Supply Transfer Count', compute='_compute_mt_supply_count')
    mt_has_shortage = fields.Boolean('Short of Stock', compute='_compute_mt_has_shortage')

    @api.depends('move_ids.mt_count_qty', 'move_ids.mt_count_uom_id', 'move_ids.state')
    def _compute_mt_count_summary(self):
        for picking in self:
            totals = defaultdict(float)
            for move in picking.move_ids.filtered(lambda m: m.state != 'cancel' and m.mt_count_qty and m.mt_count_uom_id):
                totals[move.mt_count_uom_id] += move.mt_count_qty
            picking.mt_count_summary = counts_text(totals)

    def _compute_mt_supply_count(self):
        for picking in self:
            picking.mt_supply_count = len(picking.mt_supply_picking_ids)

    @api.depends('state', 'picking_type_code', 'move_ids.state', 'move_ids.quantity', 'move_ids.product_uom_qty')
    def _compute_mt_has_shortage(self):
        for picking in self:
            picking.mt_has_shortage = (
                picking.picking_type_code == 'outgoing'
                and picking.state in ('confirmed', 'waiting', 'assigned')
                and any(move.product_id.is_storable and move.product_uom.compare(move.quantity, move.product_uom_qty) < 0
                        for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))))

    # ------------------------------------------------------------------ validation hooks

    def _mt_fill_lc_lots(self):
        """Give every incoming line the lot of its LC — and of its shipment when there is one.

        Lines are prepared when the order is confirmed, before anybody chose the shipment, so the lot is
        settled here, at validation, when the shipment on the receipt is known (client 2026-09-21).
        """
        for line in self.move_line_ids.filtered(lambda l: l.product_id.tracking == 'lot' and l.state != 'done'):
            lc = line.move_id._mt_lc()
            if not lc:
                continue
            base = self.mt_shipment_id._mt_lot_base() if self.mt_shipment_id else lc.name
            if (line.lot_id and line.lot_id.name == base) or (line.lot_name and line.lot_name == base):
                continue
            if (line.lot_id and self.mt_shipment_id and line.lot_id.mt_shipment_id
                    and line.lot_id.mt_shipment_id != self.mt_shipment_id and self.picking_type_id.use_create_lots):
                line.lot_id = False  # a lot of another shipment was pre-filled at confirmation
            if line.lot_id or line.lot_name:
                continue
            lot = self.env['stock.lot']._mt_find_lc_lot(lc, line.product_id, line.company_id, name=base)
            if lot:
                line.lot_id = lot
            else:
                line.lot_name = base

    def _mt_check_weight_ranges(self):
        """Pieces going out must weigh what pieces can weigh (client 2026-09-21), same rule as the quotation."""
        errors = []
        for move in self.move_ids.filtered(lambda m: m.state not in ('done', 'cancel') and m.mt_count_uom_id):
            form = move.product_id.product_tmpl_id._mt_form(move.mt_count_uom_id)
            if not form:
                continue
            count = sum(move.move_line_ids.mapped('mt_count_qty')) or move.mt_count_qty
            weight = move.product_uom._compute_quantity(move.quantity, move.product_id.uom_id, round=False)
            error = form._mt_range_error(weight, count)
            if error:
                errors.append(error)
        if errors:
            raise UserError(self.env._(
                "Correct the weight or the number of pieces before validating:\n%s", '\n'.join(errors)))

    def button_validate(self):
        for picking in self.filtered(lambda p: p.picking_type_code in ('outgoing', 'internal')):
            picking._mt_check_weight_ranges()
        self._mt_fill_lc_lots()
        # ask once which coil / LC leaves, unless the sale order already said so (client 2026-09-21)
        # ...and whenever the stock reserved has no lot at all: the store gives the right one there instead of
        # meeting Odoo's "You need to supply a Lot/Serial Number" (client 2026-10-13)
        if (len(self) == 1 and self.picking_type_code == 'outgoing' and not self.env.context.get('mt_lot_asked')
                and (self._mt_moves_without_chosen_lot() or self.move_ids._mt_lines_without_lot())):
            action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_lot_choice')
            action['context'] = {'default_picking_id': self.id}
            return action
        return super().button_validate()

    def _mt_missing_lot_error(self):
        """A clear way out when lot-tracked goods would leave without a lot."""
        lines = self.move_ids.filtered('picked')._mt_lines_without_lot() if any(self.move_ids.mapped('picked')) \
            else self.move_ids._mt_lines_without_lot()
        if lines:
            # say which lots are there to choose from: the store does not always know the generated numbers
            found = []
            for move in lines.move_id:
                rows = self.env['stock.quant'].sudo()._read_group(
                    [('product_id', '=', move.product_id.id), ('lot_id', '!=', False), ('quantity', '>', 0),
                     ('location_id', 'child_of', move.location_id.id), ('company_id', '=', move.company_id.id)],
                    ['lot_id'], ['quantity:sum', 'reserved_quantity:sum'])
                lots = ', '.join('%s%s (%s free)' % (lot.name, ' / LC %s' % lot.mt_lc_id.name if lot.mt_lc_id else '',
                                                     _fmt(qty - reserved)) for lot, qty, reserved in rows[:5]
                                 if move.product_id.uom_id.compare(qty - reserved, 0) > 0)
                if lots:
                    found.append(self.env._('%(product)s in %(store)s: %(lots)s', product=move.product_id.display_name,
                                            store=move.location_id.complete_name, lots=lots))
            raise UserError(self.env._(
                "%(products)s: tracked by lot, but the stock taken for it has no lot number.\n"
                "Choose the lot it comes from in Lots / Coils, or type the correct lot or LC number in Or Type the Lot / "
                "LC Number (ask your administrator if you do not know it). That stock then gets the lot and the delivery "
                "can be validated.%(lots)s",
                products=', '.join(lines.product_id.mapped('display_name')),
                lots=('\n\n' + self.env._('Lots there now:') + '\n' + '\n'.join(found)) if found else ''))

    def _mt_moves_without_chosen_lot(self):
        """Lot-tracked moves of a sales order where nobody said yet which lot goes out.

        Only sales deliveries ask: an internal transfer or a receipt has nothing to choose.
        """
        self.ensure_one()
        if not self.sale_id:
            return self.env['stock.move']
        return self.move_ids.filtered(
            lambda m: m.state not in ('done', 'cancel') and m.product_id.tracking != 'none'
            and m.sale_line_id and not m.sale_line_id.mt_lot_ids)

    def _action_done(self):
        res = super()._action_done()
        for picking in self.filtered(lambda p: p.state == 'done' and p.picking_type_code == 'outgoing'):
            done = picking.move_line_ids.filtered(lambda ml: ml.lot_id and ml.state == 'done')
            if done:
                qty, counts = {}, {}
                for ml in done:
                    qty[ml.lot_id.id] = qty.get(ml.lot_id.id, 0.0) + ml.quantity
                    if ml.mt_count_uom_id and ml.mt_count_qty:
                        count, _form = counts.get(ml.lot_id.id, (0.0, ml.mt_count_uom_id))
                        counts[ml.lot_id.id] = (count + ml.mt_count_qty, ml.mt_count_uom_id)
                note = done.lot_id._mt_origin_note(
                    self.env._('Products delivered (%s): lots and where they came from', picking.name), qty, counts)
                picking.message_post(body=note)
                if picking.sale_id:
                    picking.sale_id.message_post(body=note)
        for picking in self.filtered(lambda p: p.state == 'done'):
            if (picking.return_id and picking.picking_type_code == 'incoming' and picking.sale_id
                    and picking.mt_adjust_state == 'none'):
                picking.mt_adjust_state = 'pending'
                picking.sale_id.message_post(body=Markup('%s <a href="#" data-oe-model="stock.picking" data-oe-id="%s">%s</a>. %s') % (
                    self.env._('Customer return received:'), picking.id, picking.name,
                    self.env._('Use "Adjust Returns" to exchange the goods or give credit.')))
            # heavier coils than ordered: the order follows what really left (client 2026-09-21)
            if picking.picking_type_code == 'outgoing' and picking.sale_id and not picking.backorder_ids:
                order = picking.sale_id
                over = order.order_line.filtered(
                    lambda l: l.product_id.type == 'consu' and not l.display_type
                    and l.product_uom_id.compare(l.qty_delivered, l.product_uom_qty) > 0
                    and not l.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')))
                if over:
                    order._mt_sync_to_delivered(over)
            delivery = picking.mt_source_for_picking_id
            if delivery and delivery.state not in ('done', 'cancel'):
                delivery.action_assign()
                delivery.message_post(body=Markup('%s <a href="#" data-oe-model="stock.picking" data-oe-id="%s">%s</a>. %s') % (
                    self.env._('Stock arrived with transfer'), picking.id, picking.name,
                    self.env._('Availability was checked again.')))
        return res

    # ------------------------------------------------------------------ actions

    def action_mt_split_coils(self):
        """One line per coil, each with its own lot and its own weight (client 2026-09-21).

        The store then types the weighed value on every line; nothing forces the nominal weight.
        """
        self.ensure_one()
        Command = self.env['stock.move.line']
        created = 0
        for move in self.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
            form = move.product_id.product_tmpl_id.mt_form_ids.filtered(
                lambda f: f.count_uom_id == move.mt_count_uom_id and f.mt_track_single)
            count = int(round(move.mt_count_qty or 0))
            if not form or count < 1 or move.product_id.tracking == 'none':
                continue
            if len(move.move_line_ids) >= count and all(ml.lot_id or ml.lot_name for ml in move.move_line_ids):
                continue  # already split and named
            base = (move._mt_lc().name if move._mt_lc() else False) or self.name
            names = self.env['stock.lot']._mt_next_lot_names(move.product_id, base, count, self.company_id)
            weight = move.product_uom_qty / count if count else 0.0
            move.move_line_ids.filtered(lambda ml: ml.state not in ('done', 'cancel')).unlink()
            for name in names:
                Command.create({
                    'move_id': move.id, 'picking_id': self.id, 'product_id': move.product_id.id,
                    'product_uom_id': move.product_uom.id, 'quantity': weight,
                    'location_id': move.location_id.id, 'location_dest_id': move.location_dest_id.id,
                    'lot_name': name, 'mt_count_qty': 1, 'mt_count_uom_id': move.mt_count_uom_id.id,
                })
            created += count
        if not created:
            raise UserError(self.env._(
                "Nothing to split. This needs lines whose form is set to \"Own Lot per Item\" on the product "
                "(Mother Coil, Coil) with a coil / piece quantity, and a product tracked by lots."))
        self.message_post(body=self.env._("Split into %s coils, each with its own lot. Type the weighed value on every line.", created))
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': self.env._('Ready to weigh'),
                       'message': self.env._('%s lines created, one per coil. Enter each weight, then validate.', created),
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    def action_mt_source_stock(self):
        self.ensure_one()
        require_feature(self.env, 'group_source_stock', self.env._('Stock from Other Warehouse'))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Get Stock from Another Warehouse'),
            'res_model': 'metal.source.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_picking_id': self.id},
        }

    def action_mt_view_supply(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('stock.action_picking_tree_all')
        action.update({'domain': [('id', 'in', self.mt_supply_picking_ids.ids)], 'context': {'create': False}})
        return action


class StockReturnPickingLine(models.TransientModel):
    _inherit = 'stock.return.picking.line'

    def _prepare_move_default_values(self, new_picking):
        vals = super()._prepare_move_default_values(new_picking)
        move = self.move_id
        if move.mt_count_qty and move.quantity:
            vals['mt_count_qty'] = round_count(move.mt_count_qty * self.quantity / move.quantity, move.mt_count_qty)
        return vals
