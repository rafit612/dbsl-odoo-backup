from odoo import fields, models


class ProductTemplate(models.Model):
    """Inheriting the product.product model and add a function to it"""
    _inherit = 'product.template'

    disc_pct = fields.Float("Discount %")
