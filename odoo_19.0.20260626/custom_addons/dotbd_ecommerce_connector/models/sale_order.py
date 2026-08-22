# -*- coding: utf-8 -*-
from odoo import api, fields, models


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

    @api.depends('ecommerce_binding_ids')
    def _compute_ecommerce_backend(self):
        for order in self:
            binding = order.ecommerce_binding_ids[:1]
            order.ecommerce_backend_id = binding.backend_id
            order.ecommerce_external_id = binding.external_id
