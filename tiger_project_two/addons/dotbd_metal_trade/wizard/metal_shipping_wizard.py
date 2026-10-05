from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from ..models.metal_access import require_feature


class MetalShippingWizard(models.TransientModel):
    """The supplier made some goods ready: choose the order lines and the kg that go in this shipment."""
    _name = 'metal.shipping.wizard'
    _description = 'New Shipping List'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    partner_id = fields.Many2one('res.partner', 'Supplier', readonly=True)
    date = fields.Date(default=fields.Date.context_today, required=True)
    bl_number = fields.Char('B/L No.', help="If the supplier already gave it.")
    line_ids = fields.One2many('metal.shipping.wizard.line', 'wizard_id', 'Goods')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if self.env.context.get('active_model') != 'purchase.order':
            return values
        orders = self.env['purchase.order'].browse(self.env.context.get('active_ids', [])).exists()
        if not orders:
            return values
        if any(order.state not in ('purchase', 'done') for order in orders):
            raise UserError(self.env._("Confirm the purchase orders first; a shipping list is made for confirmed orders."))
        if len(orders.partner_id) > 1 or len(orders.company_id) > 1:
            raise UserError(self.env._("One shipping list holds the goods of one supplier: choose orders of the same supplier."))
        Goods = self.env['metal.packing.list.goods'].sudo()
        lines = []
        for order in orders.sorted('name'):
            for pline in order.order_line.filtered(lambda l: l.product_id and not l.display_type):
                sent = sum(Goods.search([('purchase_line_id', '=', pline.id), ('packing_id.active', '=', True)]).mapped('sent_qty'))
                remaining = pline.product_qty - sent
                if remaining > 0:
                    lines.append(Command.create({
                        'purchase_line_id': pline.id, 'ordered_qty': pline.product_qty, 'sent_qty': sent,
                        'qty': remaining, 'selected': True}))
        if not lines:
            raise UserError(self.env._("Everything on these orders is already on a shipping list."))
        values.update(partner_id=orders.partner_id.id, company_id=orders.company_id.id, line_ids=lines)
        return values

    def action_create(self):
        self.ensure_one()
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        chosen = self.line_ids.filtered(lambda l: l.selected and l.qty > 0)
        if not chosen:
            raise UserError(self.env._("Tick the goods that are sent and type their kg."))
        packing = self.env['metal.packing.list'].create({
            'date': self.date, 'bl_number': self.bl_number, 'company_id': self.company_id.id,
            'goods_ids': [Command.create({'purchase_line_id': line.purchase_line_id.id, 'sent_qty': line.qty,
                                          'sequence': index * 10})
                          for index, line in enumerate(chosen, 1)],
        })
        packing.message_post(body=self.env._(
            "Shipping list made from %s.", ', '.join(packing.goods_ids.purchase_id.mapped('name'))))
        return {
            'type': 'ir.actions.act_window', 'res_model': 'metal.packing.list', 'res_id': packing.id,
            'view_mode': 'form', 'name': packing.name,
        }


class MetalShippingWizardLine(models.TransientModel):
    _name = 'metal.shipping.wizard.line'
    _description = 'New Shipping List Goods'

    wizard_id = fields.Many2one('metal.shipping.wizard', required=True, ondelete='cascade')
    selected = fields.Boolean('Sent', default=True)
    purchase_line_id = fields.Many2one('purchase.order.line', 'Order Line', required=True, readonly=True)
    purchase_id = fields.Many2one(related='purchase_line_id.order_id', string='Purchase Order')
    product_id = fields.Many2one(related='purchase_line_id.product_id', string='Product')
    ordered_qty = fields.Float('Ordered (kg)', digits='Product Unit', readonly=True)
    sent_qty = fields.Float('Already Sent (kg)', digits='Product Unit', readonly=True)
    qty = fields.Float('Sent Now (kg)', digits='Product Unit', help="Whole line or a part of it.")
