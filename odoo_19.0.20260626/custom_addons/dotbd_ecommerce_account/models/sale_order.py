# -*- coding: utf-8 -*-
from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    ecommerce_refunded_amount = fields.Monetary(
        string='Refunded on Shop', copy=False, default=0.0,
        help="Total refunded for this order via WooCommerce, whether or "
             "not a credit note could be created for it.")
    ecommerce_processed_refund_ids = fields.Char(
        copy=False,
        help="Comma-separated WooCommerce refund ids already accounted for "
             "on this order — only used when the order has no posted "
             "invoice to attach a credit note to, so a re-import can't "
             "double-count the same refund.")
