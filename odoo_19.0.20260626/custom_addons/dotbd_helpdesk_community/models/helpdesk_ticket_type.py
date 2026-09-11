# -- coding: utf-8 --
from odoo import models, fields


class HelpdeskTicketType(models.Model):
    _name = 'helpdesk.ticket.type'
    _description = 'Helpdesk Ticket Type'
    _order = 'sequence, name'

    name = fields.Char(string='Type Name', required=True, translate=True)
    description = fields.Text(string='Description', translate=True)
    active = fields.Boolean(string='Active', default=True)
    sequence = fields.Integer(string='Sequence', default=10)
    team_id = fields.Many2one(
        'helpdesk.team', string='Team', ondelete='cascade',
        help='Restrict this category to a single team/project. Leave empty to '
             'make it available to every team.',
    )
