# -*- coding: utf-8 -*-
from odoo import fields, models

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    hospital_product_category_id = fields.Many2one(
        'product.category',
        string='Hospital Service Category',
        config_parameter='hospital.hospital_product_category_id',
        help='Select the product category that contains hospital services and packages.'
    )
