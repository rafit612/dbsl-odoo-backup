# -- coding: utf-8 --
from odoo import models, fields


class HelpdeskCannedResponse(models.Model):
    _name = 'helpdesk.canned.response'
    _description = 'Helpdesk Canned Response'
    _order = 'sequence, name'

    name = fields.Char(string='Name', required=True, help='Short descriptive name for this canned response.')
    shortcut = fields.Char(string='Shortcut', help='Type this shortcut in a reply to quickly insert the response.')
    body = fields.Html(string='Response Body', required=True, help='Pre-written response text to insert.')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    team_ids = fields.Many2many(
        'helpdesk.team',
        'helpdesk_canned_response_team_rel',
        'canned_response_id', 'team_id',
        string='Teams',
        help='Restrict this canned response to specific teams. Leave empty for all teams.',
    )
