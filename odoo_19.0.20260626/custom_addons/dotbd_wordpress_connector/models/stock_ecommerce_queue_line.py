# -*- coding: utf-8 -*-
from odoo import fields, models


class EcommerceQueueLine(models.Model):
    _inherit = 'dotbd.ecommerce.queue.line'

    resource = fields.Selection(
        selection_add=[('stock_push', 'Stock → shop')],
        ondelete={'stock_push': 'cascade'})
