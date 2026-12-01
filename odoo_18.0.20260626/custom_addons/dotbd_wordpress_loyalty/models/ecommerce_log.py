# -*- coding: utf-8 -*-
from odoo import fields, models


class EcommerceLog(models.Model):
    _inherit = 'dotbd.ecommerce.log'

    operation = fields.Selection(selection_add=[('coupon', 'Coupons')],
                                 ondelete={'coupon': 'cascade'})
