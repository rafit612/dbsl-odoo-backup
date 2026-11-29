# -*- coding: utf-8 -*-
from odoo import fields, models


class EcommerceQueueLine(models.Model):
    _inherit = 'dotbd.ecommerce.queue.line'

    # Odoo credit note waiting to be recorded as a refund on the shop
    # (account_move.py). resource_id holds the account.move id.
    resource = fields.Selection(
        selection_add=[('credit_note', 'Credit Note (export)')],
        ondelete={'credit_note': 'cascade'})
