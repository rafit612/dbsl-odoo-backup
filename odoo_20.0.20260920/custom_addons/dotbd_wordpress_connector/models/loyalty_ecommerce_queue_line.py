# -*- coding: utf-8 -*-
from odoo import fields, models


class EcommerceQueueLine(models.Model):
    _inherit = 'dotbd.ecommerce.queue.line'

    resource = fields.Selection(
        selection_add=[('coupon', 'Coupon'), ('coupon_export', 'Coupon → shop')],
        ondelete={'coupon': 'cascade', 'coupon_export': 'cascade'})
