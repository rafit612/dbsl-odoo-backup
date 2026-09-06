# -- coding: utf-8 --
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class HelpdeskSLAPolicy(models.Model):
    _name = 'helpdesk.sla.policy'
    _description = 'Helpdesk SLA Policy'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'sequence, name'

    name = fields.Char(string='Policy Name', required=True, tracking=True)
    description = fields.Text(string='Description', tracking=True)
    active = fields.Boolean(string='Active', default=True, tracking=True)
    sequence = fields.Integer(string='Sequence', default=10)

    # Matching rules
    priority_selection = fields.Selection([
        ('0', 'Low'), ('1', 'Normal'), ('2', 'High'), ('3', 'Urgent'),
    ], string='Priority',
        help='Priority this SLA applies to (leave empty for all priorities)')
    priority_all = fields.Boolean(
        string='All Priorities', default=True,
        compute='_compute_priority_all', inverse='_inverse_priority_all',
    )
    ticket_type_ids = fields.Many2many(
        'helpdesk.ticket.type', 'helpdesk_sla_policy_ticket_type_rel',
        'sla_policy_id', 'ticket_type_id', string='Ticket Types',
        help='Leave empty to apply to all types',
    )
    ticket_type_all = fields.Boolean(string='All Ticket Types', default=True)
    team_ids = fields.Many2many(
        'helpdesk.team', 'helpdesk_sla_policy_team_rel',
        'sla_policy_id', 'team_id', string='Teams',
        help='Leave empty to apply to all teams',
    )
    team_all = fields.Boolean(string='All Teams', default=True)

    # Time configuration
    response_time = fields.Float(
        string='Response Time (h)', required=True, default=24.0, tracking=True,
    )
    resolution_time = fields.Float(
        string='Resolution Time (h)', required=True, default=72.0, tracking=True,
    )

    # SLA pause stages
    exclude_stage_ids = fields.Many2many(
        'helpdesk.stage', 'helpdesk_sla_policy_exclude_stage_rel',
        'sla_policy_id', 'stage_id', string='Excluded Stages',
        help='SLA timer paused while ticket is in these stages.',
    )

    # Working hours
    working_hours_id = fields.Many2one(
        'resource.calendar', string='Working Hours Calendar',
    )
    timezone = fields.Selection(
        '_get_timezone_selection', string='Timezone', default='UTC',
    )

    # Statistics
    ticket_count = fields.Integer(compute='_compute_ticket_statistics')
    met_count = fields.Integer(compute='_compute_ticket_statistics')
    breached_count = fields.Integer(compute='_compute_ticket_statistics')

    @api.depends('priority_selection')
    def _compute_priority_all(self):
        for r in self:
            r.priority_all = not bool(r.priority_selection)

    def _inverse_priority_all(self):
        for r in self:
            if r.priority_all:
                r.priority_selection = False

    @api.onchange('ticket_type_ids')
    def _onchange_ticket_type_ids(self):
        self.ticket_type_all = not bool(self.ticket_type_ids)

    @api.onchange('ticket_type_all')
    def _onchange_ticket_type_all(self):
        if self.ticket_type_all:
            self.ticket_type_ids = False

    @api.onchange('team_ids')
    def _onchange_team_ids(self):
        self.team_all = not bool(self.team_ids)

    @api.onchange('team_all')
    def _onchange_team_all(self):
        if self.team_all:
            self.team_ids = False

    @api.model
    def _get_timezone_selection(self):
        return [
            ('UTC', 'UTC'),
            ('America/New_York', 'Eastern Time (US)'),
            ('America/Chicago', 'Central Time (US)'),
            ('America/Denver', 'Mountain Time (US)'),
            ('America/Los_Angeles', 'Pacific Time (US)'),
            ('Europe/London', 'London'),
            ('Europe/Paris', 'Paris'),
            ('Asia/Tokyo', 'Tokyo'),
            ('Asia/Shanghai', 'Shanghai'),
            ('Asia/Kolkata', 'India'),
        ]

    @api.depends('name')
    def _compute_ticket_statistics(self):
        for policy in self:
            tickets = self.env['helpdesk.ticket'].search([('sla_policy_id', '=', policy.id)])
            policy.ticket_count = len(tickets)
            policy.met_count = len(tickets.filtered(
                lambda t: t.sla_response_status == 'met' and t.sla_resolution_status == 'met'
            ))
            policy.breached_count = len(tickets.filtered(
                lambda t: t.sla_response_status == 'breached' or t.sla_resolution_status == 'breached'
            ))

    def action_view_tickets(self):
        self.ensure_one()
        return {
            'name': _('Tickets – %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'helpdesk.ticket',
            'view_mode': 'list,form,kanban',
            'domain': [('sla_policy_id', '=', self.id)],
        }

    @api.model
    def _find_matching_policy(self, ticket):
        domain = [('active', '=', True)]
        if ticket.priority:
            domain += ['|', ('priority_selection', '=', False), ('priority_selection', '=', ticket.priority)]
        for policy in self.search(domain, order='sequence'):
            if policy._matches_ticket(ticket):
                return policy
        return False

    def _matches_ticket(self, ticket):
        self.ensure_one()
        if not self.priority_all:
            if not ticket.priority or ticket.priority != self.priority_selection:
                return False
        if not self.ticket_type_all:
            if not ticket.ticket_type_id or ticket.ticket_type_id not in self.ticket_type_ids:
                return False
        if not self.team_all:
            if not ticket.team_id or ticket.team_id not in self.team_ids:
                return False
        return True

    @api.constrains('response_time', 'resolution_time')
    def _check_sla_times(self):
        for r in self:
            if r.response_time <= 0:
                raise ValidationError(_('Response time must be greater than 0.'))
            if r.resolution_time <= 0:
                raise ValidationError(_('Resolution time must be greater than 0.'))
            if r.resolution_time < r.response_time:
                raise ValidationError(_('Resolution time must be >= response time.'))
