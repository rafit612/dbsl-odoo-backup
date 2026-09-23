# -- coding: utf-8 --
from odoo import models, fields


class LoyaltyCard(models.Model):
    _inherit = 'loyalty.card'

    helpdesk_ticket_id = fields.Many2one(
        'helpdesk.ticket',
        string='Helpdesk Ticket',
        index=True,
        help='Ticket this coupon was generated from.',
    )
