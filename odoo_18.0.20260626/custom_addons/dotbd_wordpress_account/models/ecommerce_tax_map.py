# -*- coding: utf-8 -*-
"""One row per WooCommerce tax rate, mapped to the Odoo tax that should be
applied to an order line carrying it. Filled by hand today (see
ecommerce_backend.py's _woo_load_tax_rates for the "Load Shop Settings"
helper that pre-fills it from GET taxes) — the user still confirms the
mapping, never auto-applied silently.
"""
from odoo import fields, models


class EcommerceTaxMap(models.Model):
    _name = 'dotbd.ecommerce.tax.map'
    _description = 'E-commerce Tax Mapping'
    _order = 'backend_id, label'

    backend_id = fields.Many2one(
        'dotbd.ecommerce.backend', string='Backend',
        required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='backend_id.company_id', store=True)
    woo_rate_id = fields.Char(
        string='Shop Rate ID', required=True,
        help="WooCommerce tax rate id, from an order line's taxes[].id or "
             "GET /taxes.")
    label = fields.Char(help="e.g. VAT, Tax 15%.")
    rate_percent = fields.Float(string='Rate (%)')
    tax_id = fields.Many2one(
        'account.tax', string='Odoo Tax',
        domain="[('type_tax_use', '=', 'sale'), ('company_id', '=', company_id)]",
        help="Left empty, an order line using this rate imports without "
             "tax rather than failing the whole order — the existing "
             "total-mismatch guard (see Orders) then flags the order, "
             "the same way a missing shipping/fee product does.")

    _sql_constraints = [
        ('woo_rate_uniq', 'unique(backend_id, woo_rate_id)',
         'This WooCommerce tax rate is already mapped for this shop.'),
    ]
