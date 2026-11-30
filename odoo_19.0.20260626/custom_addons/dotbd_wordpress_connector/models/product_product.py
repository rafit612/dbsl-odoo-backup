# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class ProductProduct(models.Model):
    _inherit = 'product.product'

    ecommerce_binding_ids = fields.One2many(
        'dotbd.ecommerce.binding', 'res_id', string='Shop Bindings',
        domain=[('model_name', '=', 'product.product')],
        help="WooCommerce variation this specific variant is bound to. A "
             "variant with no binding here is not tied to any shop variation "
             "yet, even if its parent product is.")
    ecommerce_binding_count = fields.Integer(
        compute='_compute_ecommerce_binding_count')

    def write(self, vals):
        result = super().write(vals)
        if {'default_code', 'active', 'lst_price'} & set(vals) \
                and not self.env.context.get('ecommerce_from_shop'):
            self.product_tmpl_id._ecommerce_queue_changed()
        return result

    @api.depends('ecommerce_binding_ids')
    def _compute_ecommerce_binding_count(self):
        for variant in self:
            variant.ecommerce_binding_count = len(variant.ecommerce_binding_ids)

    def action_view_ecommerce_bindings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Shop Bindings'),
            'res_model': 'dotbd.ecommerce.binding',
            'view_mode': 'list,form',
            'domain': [('model_name', '=', 'product.product'), ('res_id', '=', self.id)],
        }


class ProductTemplateAttributeValue(models.Model):
    _inherit = 'product.template.attribute.value'

    def write(self, vals):
        result = super().write(vals)
        if 'price_extra' in vals and not self.env.context.get('ecommerce_from_shop'):
            self.product_tmpl_id._ecommerce_queue_changed()
        return result
