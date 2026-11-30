# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    ecommerce_binding_ids = fields.One2many(
        'dotbd.ecommerce.binding', 'res_id', string='Shop Bindings',
        domain=[('model_name', '=', 'sale.order')])
    ecommerce_backend_id = fields.Many2one(
        'dotbd.ecommerce.backend', string='Shop',
        compute='_compute_ecommerce_backend', store=True,
        help="Shop this order was imported from.")
    ecommerce_external_id = fields.Char(
        string='Shop Order ID', compute='_compute_ecommerce_backend', store=True)
    ecommerce_coupon_codes = fields.Char(
        string='Shop Coupon Codes', copy=False,
        help="Coupon code(s) applied on the shop side. The discount itself is "
             "already reflected in the order line prices.")
    ecommerce_customer_note = fields.Text(string='Customer Note (Shop)', copy=False)
    ecommerce_payment_method = fields.Char(string='Shop Payment Method', copy=False)
    ecommerce_transaction_id = fields.Char(string='Shop Transaction ID', copy=False)
    ecommerce_shop_status = fields.Char(
        string='Shop Order Status', copy=False,
        help="The order's status on the shop: processing, on-hold, completed, cancelled, …")
    ecommerce_total_mismatch = fields.Boolean(
        string='Shop Total Mismatch', copy=False,
        help="The Odoo total does not match the total reported by the shop "
             "for this order. Check the shipping/fee/tax configuration for "
             "the shop this order came from.")

    @api.depends('ecommerce_binding_ids')
    def _compute_ecommerce_backend(self):
        for order in self:
            binding = order.ecommerce_binding_ids[:1]
            order.ecommerce_backend_id = binding.backend_id
            order.ecommerce_external_id = binding.external_id

    def _action_cancel(self):
        result = super()._action_cancel()
        if not self.env.context.get('ecommerce_from_shop'):
            for order in self.filtered(lambda o: o.ecommerce_backend_id.platform == 'woocommerce'
                                       and o.ecommerce_backend_id.sync_cancel_to_shop
                                       and o.ecommerce_shop_status != 'cancelled'):
                order.ecommerce_backend_id._woo_set_order_status(
                    order, 'cancelled', note=_('Cancelled in Odoo (%s).', order.name))
        return result


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    ecommerce_line_id = fields.Char(
        string='Shop Line ID', copy=False, index='btree_not_null',
        help="The shop order item this line came from — lets item changes on "
             "the shop (an upsell, an admin edit) update the right line.")
