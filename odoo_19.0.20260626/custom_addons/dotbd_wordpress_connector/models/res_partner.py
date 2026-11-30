# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    ecommerce_role = fields.Char(
        string='Shop Role', copy=False,
        help="The customer's WordPress role (customer, wholesale_customer, …); "
             "mapped to a pricelist per shop.")

    ecommerce_binding_ids = fields.One2many(
        'dotbd.ecommerce.binding', 'res_id', string='Shop Bindings',
        domain=[('model_name', '=', 'res.partner')])
    ecommerce_binding_count = fields.Integer(
        compute='_compute_ecommerce_binding_count')

    @api.depends('ecommerce_binding_ids')
    def _compute_ecommerce_binding_count(self):
        for partner in self:
            partner.ecommerce_binding_count = len(partner.ecommerce_binding_ids)

    def action_view_ecommerce_bindings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Shop Bindings'),
            'res_model': 'dotbd.ecommerce.binding',
            'view_mode': 'list,form',
            'domain': [('model_name', '=', 'res.partner'), ('res_id', '=', self.id)],
        }
