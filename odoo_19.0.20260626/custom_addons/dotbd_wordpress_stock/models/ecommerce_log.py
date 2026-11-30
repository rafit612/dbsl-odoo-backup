# -*- coding: utf-8 -*-
from odoo import fields, models


class EcommerceLog(models.Model):
    _inherit = 'dotbd.ecommerce.log'

    operation = fields.Selection(selection_add=[
        ('stock_export', 'Stock Push'),
        ('price_export', 'Price Push'),
        ('stock_import', 'Stock Import'),
    ], ondelete={'stock_export': 'cascade', 'price_export': 'cascade', 'stock_import': 'cascade'})
