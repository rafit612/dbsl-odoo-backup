# -*- coding: utf-8 -*-
from odoo import fields, models


class EcommerceBinding(models.Model):
    _inherit = 'dotbd.ecommerce.binding'

    last_pushed_qty = fields.Float(
        string='Stock Last Sent', readonly=True,
        help="Quantity last sent to the shop. The scheduled push only sends "
             "quantities that changed since.")
    last_pushed_qty_set = fields.Boolean(readonly=True)
