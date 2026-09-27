# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    ecommerce_binding_ids = fields.One2many(
        'dotbd.ecommerce.binding', 'res_id', string='Shop Bindings',
        domain=[('model_name', '=', 'product.template')])
    ecommerce_binding_count = fields.Integer(
        compute='_compute_ecommerce_binding_count')

    @api.depends('ecommerce_binding_ids')
    def _compute_ecommerce_binding_count(self):
        for product in self:
            product.ecommerce_binding_count = len(product.ecommerce_binding_ids)

    def action_view_ecommerce_bindings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Shop Bindings'),
            'res_model': 'dotbd.ecommerce.binding',
            'view_mode': 'list,form',
            'domain': [('model_name', '=', 'product.template'),
                       ('res_id', '=', self.id)],
        }
