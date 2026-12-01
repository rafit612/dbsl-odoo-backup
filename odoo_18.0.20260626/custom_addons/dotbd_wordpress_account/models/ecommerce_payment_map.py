# -*- coding: utf-8 -*-
"""One row per WooCommerce payment gateway: which journal money for it lands
in, and how far the automatic workflow should go for an order paid with it.
"""
from odoo import fields, models


class EcommercePaymentMap(models.Model):
    _name = 'dotbd.ecommerce.payment.map'
    _description = 'E-commerce Payment Method Mapping'
    _order = 'backend_id, gateway_title'

    backend_id = fields.Many2one(
        'dotbd.ecommerce.backend', string='Backend',
        required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='backend_id.company_id', store=True)
    woo_gateway_id = fields.Char(
        string='Shop Gateway ID', required=True,
        help="WooCommerce order field `payment_method`, e.g. cod, bacs, "
             "or a custom gateway's own id.")
    gateway_title = fields.Char(help="WooCommerce order field payment_method_title.")
    journal_id = fields.Many2one(
        'account.journal', string='Journal',
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]",
        help="Where a payment registered for this gateway is recorded. "
             "Left empty, no payment is ever registered for it regardless "
             "of policy — e.g. leave empty for Cash on Delivery.")
    policy = fields.Selection([
        ('confirm', 'Confirm only'),
        ('confirm_invoice', 'Confirm + invoice'),
        ('confirm_invoice_paid', 'Confirm + invoice + payment'),
    ], default='confirm_invoice_paid', required=True,
        help="How far the automatic workflow goes for an order using this "
             "gateway, once WooCommerce reports it as paid.")
    payment_term_id = fields.Many2one('account.payment.term', string='Payment Term')

    _sql_constraints = [
        ('gateway_uniq', 'unique(backend_id, woo_gateway_id)',
         'This payment gateway is already mapped for this shop.'),
    ]
