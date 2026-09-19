# -*- coding: utf-8 -*-
from odoo import fields, models


class EcommerceLog(models.Model):
    _inherit = 'dotbd.ecommerce.log'

    operation = fields.Selection(selection_add=[
        ('stock_export', 'Stock Push'),
        ('price_export', 'Price Push'),
    ], ondelete={'stock_export': 'cascade', 'price_export': 'cascade'})
