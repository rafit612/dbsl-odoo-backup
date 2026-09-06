# -- coding: utf-8 --
from odoo import models, fields


class HelpdeskStage(models.Model):
    _name = 'helpdesk.stage'
    _description = 'Helpdesk Stage'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    fold = fields.Boolean(
        help='Tickets in a folded stage are considered closed in reporting.'
    )
    team_ids = fields.Many2many(
        'helpdesk.team',
        'helpdesk_stage_team_rel',
        'stage_id', 'team_id',
        string='Teams',
        help='Teams that use this stage. Leave empty to share across all teams.',
    )
    legend_blocked = fields.Char(default='Blocked')
    legend_done = fields.Char(default='Ready')
    legend_normal = fields.Char(default='In Progress')
    template_id = fields.Many2one(
        'mail.template',
        string='Email Template',
        domain=[('model', '=', 'helpdesk.ticket')],
        help='Automated email sent to the customer when a ticket reaches this stage.',
    )
    rotting_threshold_days = fields.Integer(
        default=0,
        help='Days without activity before a ticket is considered rotting (0 = disabled).',
    )
    state_type = fields.Selection(
        [
            ('draft', 'Draft'),
            ('new', 'New'),
            ('assigned', 'Assigned'),
            ('in_progress', 'In Progress'),
            ('resolved', 'Resolved'),
            ('closed', 'Closed'),
            ('cancelled', 'Cancelled'),
        ],
        required=True,
        default='new',
        help='Maps this stage to the ticket state for workflow compatibility.',
    )
