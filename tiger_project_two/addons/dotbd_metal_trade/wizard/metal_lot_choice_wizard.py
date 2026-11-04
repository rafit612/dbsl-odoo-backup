from odoo import Command, api, fields, models

from ..models.product import _fmt


class MetalLotChoiceWizard(models.TransientModel):
    """Asks which LC / lot every line takes: on sale confirmation and again at delivery (client 2026-09-21).

    Always skippable: a user who does not know yet presses Skip and Odoo reserves as usual.
    """
    _name = 'metal.lot.choice'
    _description = 'Which Coil / LC Goes Out'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, readonly=True)
    sale_order_id = fields.Many2one('sale.order', readonly=True)
    picking_id = fields.Many2one('stock.picking', readonly=True)
    line_ids = fields.One2many('metal.lot.choice.line', 'wizard_id', 'Lines')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        order = self.env['sale.order'].browse(self.env.context.get('default_sale_order_id'))
        picking = self.env['stock.picking'].browse(self.env.context.get('default_picking_id'))
        lines = []
        if order:
            values['company_id'] = order.company_id.id
            for line in order.order_line.filtered(
                    lambda l: not l.display_type and l.product_id.tracking != 'none' and l.product_id.is_storable):
                lines.append(Command.create({
                    'sale_line_id': line.id, 'product_id': line.product_id.id,
                    'quantity': line.product_uom_qty, 'count_qty': line.mt_count_qty,
                    'count_uom_id': line.mt_count_uom_id.id, 'lot_ids': [Command.set(line.mt_lot_ids.ids)],
                }))
        elif picking:
            values['company_id'] = picking.company_id.id
            for move in picking.move_ids.filtered(
                    lambda m: m.state not in ('done', 'cancel') and m.product_id.tracking != 'none'):
                lines.append(Command.create({
                    'move_id': move.id, 'product_id': move.product_id.id,
                    'quantity': move.product_uom_qty, 'count_qty': move.mt_count_qty,
                    'count_uom_id': move.mt_count_uom_id.id,
                    'lot_ids': [Command.set(move.move_line_ids.lot_id.ids)],
                    'no_lot_qty': move._mt_unlabelled_stock(),
                }))
        values['line_ids'] = lines
        return values

    def action_apply(self):
        self.ensure_one()
        for line in self.line_ids:
            lots = line.lot_ids
            if line.move_id and not lots and (line.lot_name or '').strip():
                lots = self.env['stock.lot']._mt_find_or_create(line.lot_name, line.product_id, self.company_id)
                line.lot_ids = [Command.set(lots.ids)]
            if not lots:
                continue
            if line.sale_line_id:
                line.sale_line_id.mt_lot_ids = [Command.set(lots.ids)]
            elif line.move_id:
                # what the lots do not hold is taken from stock without a lot, which gets the lot
                line.move_id._mt_supply_lots(lots)
        lots = self.line_ids.lot_ids
        if self.sale_order_id:
            self.sale_order_id._mt_reserve_chosen_coils()
            self.sale_order_id.message_post(body=lots._mt_origin_note(self.env._('Lots chosen for this order'))
                                            if lots else self.env._('Lots chosen for this order: none'))
        if self.picking_id:
            self.picking_id.message_post(body=lots._mt_origin_note(self.env._('Lots going out'))
                                         if lots else self.env._('Lots going out: none'))
            self.picking_id._mt_missing_lot_error()
            return self.picking_id.with_context(mt_lot_asked=True).button_validate()
        return {'type': 'ir.actions.act_window_close'}

    def action_skip(self):
        """The user does not know the lot yet: Odoo reserves as usual and asks again at the delivery."""
        if self.picking_id:
            self.picking_id._mt_missing_lot_error()
            return self.picking_id.with_context(mt_lot_asked=True).button_validate()
        return {'type': 'ir.actions.act_window_close'}


class MetalLotChoiceLine(models.TransientModel):
    _name = 'metal.lot.choice.line'
    _description = 'Which Coil / LC Goes Out - Line'

    wizard_id = fields.Many2one('metal.lot.choice', required=True, ondelete='cascade')
    sale_line_id = fields.Many2one('sale.order.line', readonly=True)
    move_id = fields.Many2one('stock.move', readonly=True)
    product_id = fields.Many2one('product.product', 'Product', readonly=True)
    quantity = fields.Float('Weight', digits='Product Unit', readonly=True)
    count_qty = fields.Float('Coils / Pieces', digits='Product Unit', readonly=True)
    count_uom_id = fields.Many2one('uom.uom', 'Form', readonly=True)
    lot_ids = fields.Many2many('stock.lot', string='Lots / Coils',
                               domain="[('product_id', '=', product_id)]")
    lot_name = fields.Char('Or Type the Lot / LC Number',
                           help="For stock that has no lot: type the correct lot number (new or existing). "
                                "That stock gets this lot and is delivered.")
    no_lot_qty = fields.Float('Stock without a Lot', digits='Product Unit', readonly=True)
    stock_text = fields.Char('Where it is', compute='_compute_stock_text')

    @api.depends('product_id')
    def _compute_stock_text(self):
        for line in self:
            product = line.product_id
            line.stock_text = product._mt_location_hint(line.wizard_id.company_id) if product else False
