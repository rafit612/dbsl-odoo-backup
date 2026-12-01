# -*- coding: utf-8 -*-
from odoo import _, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    shopify_store_id = fields.Many2one('dotbd.shopify.store', string='Shopify Store', readonly=True,
                                       copy=False, index='btree_not_null')
    shopify_financial_status = fields.Char(string='Shopify Payment', readonly=True, copy=False)
    shopify_fulfillment_status = fields.Char(string='Shopify Fulfilment', readonly=True, copy=False)
    shopify_gateway = fields.Char(string='Shopify Gateway', readonly=True, copy=False)
    shopify_source = fields.Char(string='Shopify Channel', readonly=True, copy=False,
                                 help="Where the order was placed: web, pos, shopify_draft_order, …")
    shopify_discount_codes = fields.Char(string='Discount Codes', readonly=True, copy=False)
    shopify_total_mismatch = fields.Boolean(string='Shopify Total Mismatch', readonly=True, copy=False)

    def _action_cancel(self):
        result = super()._action_cancel()
        if not self.env.context.get('shopify_from_store'):
            for order in self.filtered(lambda o: o.shopify_store_id.sync_cancel_to_shopify):
                order.shopify_store_id._enqueue_outbound('order_cancel', order.id, 'orders/cancel')
                order.message_post(body=_('Cancel sent to Shopify.'))
        return result


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    shopify_line_gid = fields.Char(string='Shopify Line', copy=False, index='btree_not_null')
