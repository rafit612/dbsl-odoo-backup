from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature

CHARGE_PRODUCTS = {
    'labour': 'dotbd_metal_trade.product_charge_labour',
    'transport': 'dotbd_metal_trade.product_charge_transport',
    'other': 'dotbd_metal_trade.product_charge_other',
}
CHARGE_KINDS = [('labour', 'Labour'), ('transport', 'Transport'), ('other', 'Other')]


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _mt_charge_products(self):
        return self.env['product.product'].browse([
            self.env.ref(xmlid).id for xmlid in CHARGE_PRODUCTS.values() if self.env.ref(xmlid, raise_if_not_found=False)])

    def _mt_charge_lines(self):
        """Charges already on the order (loading labour, transport...)."""
        self.ensure_one()
        return self.order_line.filtered(lambda l: l.product_id in self._mt_charge_products())

    def _mt_add_charges(self, rows, picking=None):
        """rows: [{kind, name, amount}] — charged to the customer at delivery, added to the order as service lines
        so the salesperson invoices them with the goods (no invoice is made here). Returns the new lines."""
        self.ensure_one()
        order = self.sudo()
        if order.state != 'sale':
            raise UserError(self.env._('Charges are added to a confirmed order only (%s).', self.name))
        values = []
        for row in rows or []:
            amount = float(row.get('amount') or 0.0)
            kind = row.get('kind') if row.get('kind') in CHARGE_PRODUCTS else 'other'
            if amount <= 0:
                continue
            product = self.env.ref(CHARGE_PRODUCTS[kind])
            typed = str(row.get('name') or '').strip()[:200]
            # "Labour Charge — loading at the gate": the kind of charge first, then what it was for
            name = product.name if not typed or typed == product.name else '%s — %s' % (product.name, typed)
            values.append({'order_id': order.id, 'product_id': product.id, 'name': name,
                           'product_uom_qty': 1.0, 'price_unit': amount})
        if not values:
            return self.env['sale.order.line']
        lines = self.env['sale.order.line'].sudo().create(values)
        for line, vals in zip(lines, values):
            # the price typed at the delivery wins over the product's price list
            line.write({'price_unit': vals['price_unit'], 'name': vals['name']})
        items = Markup('').join(Markup('<li>%s: %s</li>') % (line.name, order.currency_id.format(line.price_subtotal))
                                for line in lines)
        where = self.env._(' at delivery %s', picking.name) if picking else ''
        body = Markup('<p>%s</p><ul>%s</ul>') % (
            self.env._('Charges added%(where)s by %(user)s, to invoice with the order:', where=where,
                       user=self.env.user.name), items)
        order.message_post(body=body)
        if picking:
            picking.message_post(body=body)
        return lines


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def action_mt_add_charges(self):
        """Labour, transport or any other charge for this delivery, added to its sales order."""
        self.ensure_one()
        require_feature(self.env, 'group_delivery_charges', self.env._('Delivery Charges'))
        if not self.sale_id:
            raise UserError(self.env._('This transfer has no sales order to add charges to.'))
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('Charges for %s', self.name),
            'res_model': 'metal.delivery.charge.wizard', 'view_mode': 'form', 'target': 'new',
            'context': {'default_picking_id': self.id},
        }


class MetalDeliveryChargeWizard(models.TransientModel):
    _name = 'metal.delivery.charge.wizard'
    _description = 'Charges at Delivery'

    picking_id = fields.Many2one('stock.picking', required=True, readonly=True)
    sale_order_id = fields.Many2one(related='picking_id.sale_id', string='Sales Order')
    currency_id = fields.Many2one(related='picking_id.company_id.currency_id')
    existing = fields.Html('Already on the Order', compute='_compute_existing')
    line_ids = fields.One2many('metal.delivery.charge.wizard.line', 'wizard_id', 'Charges')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        values['line_ids'] = [(0, 0, {'kind': 'labour', 'name': self.env._('Labour Charge')}),
                              (0, 0, {'kind': 'transport', 'name': self.env._('Transport Charge')})]
        return values

    @api.depends('picking_id')
    def _compute_existing(self):
        for wizard in self:
            order = wizard.picking_id.sudo().sale_id
            lines = order._mt_charge_lines() if order else []
            wizard.existing = Markup('<ul>%s</ul>') % Markup('').join(
                Markup('<li>%s: %s</li>') % (l.name, order.currency_id.format(l.price_subtotal)) for l in lines) \
                if lines else False

    def action_add(self):
        self.ensure_one()
        require_feature(self.env, 'group_delivery_charges', self.env._('Delivery Charges'))
        rows = [{'kind': l.kind, 'name': l.name, 'amount': l.amount} for l in self.line_ids]
        lines = self.picking_id.sale_id._mt_add_charges(rows, self.picking_id)
        if not lines:
            raise UserError(self.env._('Type an amount on at least one charge.'))
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'title': self.env._('Charges added'),
            'message': self.env._('%(count)s charge(s) added to %(order)s, to invoice with it.',
                                  count=len(lines), order=self.picking_id.sale_id.name),
            'next': {'type': 'ir.actions.act_window_close'}}}


class MetalDeliveryChargeWizardLine(models.TransientModel):
    _name = 'metal.delivery.charge.wizard.line'
    _description = 'Charges at Delivery - Line'

    wizard_id = fields.Many2one('metal.delivery.charge.wizard', required=True, ondelete='cascade')
    kind = fields.Selection(CHARGE_KINDS, 'Charge', required=True, default='other')
    name = fields.Char('Description')
    amount = fields.Float('Amount', digits='Product Price')
