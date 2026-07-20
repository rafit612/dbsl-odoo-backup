# -- coding: utf-8 --
from odoo import models, fields


class ResUsers(models.Model):
    _inherit = 'res.users'

    helpdesk_target_closed = fields.Integer(
        string='Closed Tickets Target',
        default=1,
        help='Monthly target for the number of tickets closed by this agent.',
    )
    helpdesk_target_rating = fields.Float(
        string='Rating Target',
        default=4.5,
        digits=(4, 2),
        help='Target average customer satisfaction score (out of 5).',
    )
    helpdesk_target_success = fields.Float(
        string='Success Rate Target (%)',
        default=85.0,
        digits=(5, 1),
        help='Target percentage of tickets closed within SLA.',
    )
