# -- coding: utf-8 --
from odoo import models, fields


class RepairOrder(models.Model):
    _inherit = 'repair.order'

    helpdesk_ticket_id = fields.Many2one(
        'helpdesk.ticket',
        string='Helpdesk Ticket',
        index=True,
        help='Ticket this repair order was created from.',
    )
