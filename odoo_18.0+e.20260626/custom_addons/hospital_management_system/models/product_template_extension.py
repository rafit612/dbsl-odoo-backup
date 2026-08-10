# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import ValidationError

class ProductTemplate(models.Model):
    _inherit = 'product.template'
    
    # Commission Fields
    is_product_commission = fields.Boolean(
        string="Commission Product", 
        default=False,
        help="Enable this if this product generates commission"
    )
    commission_rate = fields.Float(
        string="Commission Rate (%)", 
        digits=(16, 2),
        help="Commission rate percentage for this product"
    )
    
    @api.constrains('commission_rate')
    def _check_commission_rate(self):
        for product in self:
            if product.is_product_commission and product.commission_rate < 0:
                raise ValidationError("Commission rate cannot be negative!")
            if product.is_product_commission and product.commission_rate > 100:
                raise ValidationError("Commission rate cannot exceed 100%!")


class ProductProduct(models.Model):
    _inherit = 'product.product'
    
    # Inherit commission fields from template (make them editable)
    is_product_commission = fields.Boolean(related='product_tmpl_id.is_product_commission', store=True, readonly=False)
    commission_rate = fields.Float(related='product_tmpl_id.commission_rate', store=True, readonly=False)