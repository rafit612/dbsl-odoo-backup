# -- coding: utf-8 --
##############################################################################
#                                                                            #
# Part of WebbyCrown Solutions (Website: www.webbycrown.com).                #
# Copyright © 2025 WebbyCrown Solutions. All Rights Reserved.                #
#                                                                            #
# This module is developed and maintained by WebbyCrown Solutions.           #
# Unauthorized copying of this file, via any medium, is strictly prohibited. #
# Licensed under the terms of the WebbyCrown Solutions License Agreement.    #
#                                                                            #
##############################################################################

from datetime import timedelta
from odoo import models, fields, api, _


class HelpdeskTeam(models.Model):
    _name = 'helpdesk.team'
    _description = 'Helpdesk Team'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'rating.parent.mixin']
    _rating_satisfaction_days = 14

    name = fields.Char(
        string='Team Name',
        required=True,
        tracking=True,
        help='Name of the helpdesk team'
    )
    description = fields.Text(
        string='Description',
        help='Description of the team'
    )
    active = fields.Boolean(
        string='Active',
        default=True,
        help='If unchecked, this team will be hidden'
    )

    # Visibility
    privacy_visibility = fields.Selection(
        [
            ('invited_internal', 'Invited internal users (private)'),
            ('internal', 'All internal users (company)'),
            ('portal', 'Invited portal users and all internal users (public)'),
        ],
        string='Visibility',
        required=True,
        default='portal',
        help='People to whom this team and its tickets will be visible.\n\n'
             '- Invited internal users: only followers, members and assignees.\n'
             '- All internal users: every internal user can see the team and its tickets.\n'
             '- Invited portal users and all internal users: internal users plus '
             'portal customers on their own tickets.',
    )
    
    # Sequence Configuration
    sequence_id = fields.Many2one(
        'ir.sequence',
        string='Ticket Sequence',
        help='Sequence for generating ticket numbers for this team. If not set, default sequence will be used.'
    )
    sequence_code = fields.Char(
        string='Sequence Code',
        help='Code of the sequence to use. If sequence_id is not set, this code will be used to find the sequence.'
    )
    
    # Team Members
    member_ids = fields.Many2many(
        'res.users',
        'helpdesk_team_member_rel',
        'team_id',
        'user_id',
        string='Team Members',
        help='Users who are members of this team'
    )
    team_leader_id = fields.Many2one(
        'res.users',
        string='Team Leader',
        help='Leader of the team'
    )
    
    # Assignment Configuration
    default_assignment_algorithm = fields.Selection(
        [
            ('round_robin', 'Round-Robin'),
            ('workload_based', 'Workload-Based'),
            ('skill_based', 'Skill-Based'),
        ],
        string='Default Assignment Algorithm',
        default='round_robin',
        help='Default algorithm to use for automatic ticket assignment to team members'
    )
    auto_assign_enabled = fields.Boolean(
        string='Enable Auto-Assignment',
        default=False,
        help='If enabled, tickets assigned to this team will be automatically assigned to team members using the selected algorithm'
    )
    
    # Kanban color
    color = fields.Integer(string='Color Index')

    # Ticket Statistics
    ticket_count = fields.Integer(
        string='Ticket Count',
        compute='_compute_ticket_count',
        help='Number of tickets assigned to this team'
    )
    open_ticket_count = fields.Integer(
        string='Open Tickets',
        compute='_compute_ticket_count',
        help='Number of open tickets'
    )
    unassigned_tickets = fields.Integer(
        string='Unassigned Tickets',
        compute='_compute_ticket_count',
        help='Number of open tickets with no assignee'
    )
    urgent_ticket = fields.Integer(
        string='Urgent Tickets',
        compute='_compute_ticket_count',
        help='Number of open urgent tickets'
    )
    sla_failed = fields.Integer(
        string='SLA Failed',
        compute='_compute_ticket_count',
        help='Number of open tickets with a breached SLA'
    )
    ticket_closed = fields.Integer(
        string='Tickets Closed (7 days)',
        compute='_compute_ticket_count',
        help='Number of tickets closed in the past 7 days'
    )
    
    # Track & Bill Time
    use_helpdesk_timesheet = fields.Boolean(
        string='Timesheets',
        default=False,
        help='Track the time spent on tickets.',
    )
    project_id = fields.Many2one(
        'project.project',
        string='Project',
        ondelete='restrict',
        help='Project on which ticket timesheets are recorded.',
    )

    # Live Chat
    use_website_helpdesk_livechat = fields.Boolean(
        string='Live Chat',
        default=False,
        help='Get in touch with your website visitors. Type /ticket in a '
             'conversation to create a ticket, /search_tickets to find tickets.',
    )
    livechat_channel_id = fields.Many2one(
        'im_livechat.channel',
        string='Live Chat Channel',
        ondelete='set null',
    )

    # Help Center
    use_website_helpdesk_form = fields.Boolean(
        string='Website Form',
        default=False,
        help='Get tickets through an online form. Use the website form builder '
             'with the "Create a Ticket" action on any page.',
    )
    website_id = fields.Many2one(
        'website',
        string='Website',
        ondelete='restrict',
        default=lambda self: self.env['website'].search([], limit=1),
        help='Website on which tickets for this team are collected.',
    )

    # After-Sales
    use_product_repairs = fields.Boolean(
        string='Repairs',
        default=False,
        help='Send broken products for repair from tickets of this team.',
    )
    use_coupons = fields.Boolean(
        string='Coupons',
        default=False,
        help='Grant discounts, free products or free shipping with coupons.',
    )
    use_giftcards = fields.Boolean(
        string='Gift Cards',
        default=False,
        help='Reimburse customers with a voucher code for future purchases.',
    )

    # Feature toggles (native parity)
    use_sla = fields.Boolean(
        string='SLA Policies',
        default=True,
        help='Make sure tickets are handled on time by applying SLA policies.',
    )
    use_rating = fields.Boolean(
        string='Customer Ratings',
        default=False,
        help='Track customer satisfaction on tickets. A rating request is sent '
             'by email when a ticket is resolved.',
    )

    # Portal Settings
    allow_portal_ticket_closing = fields.Boolean(
        string='Closure by Customers',
        default=False,
        help='When enabled, customers can close their own tickets from the portal.',
    )

    # Automatic closing of inactive tickets
    auto_close_ticket = fields.Boolean(
        string='Automatic Closing',
        default=False,
        help='Close inactive tickets automatically.',
    )
    auto_close_day = fields.Integer(
        string='Days of Inactivity',
        default=7,
        help='Number of days of inactivity before tickets are closed automatically.',
    )
    to_stage_id = fields.Many2one(
        'helpdesk.stage',
        string='Move to Stage',
        help='Stage to which inactive tickets are moved when closed automatically.',
    )
    from_stage_ids = fields.Many2many(
        'helpdesk.stage',
        'helpdesk_team_autoclose_stage_rel',
        'team_id', 'stage_id',
        string='In Stages',
        help='Only close tickets currently in these stages. Leave empty for all open stages.',
    )

    # SLA policy statistics
    sla_policy_count = fields.Integer(compute='_compute_sla_policy_count')

    # Ticket categories (types) statistics
    ticket_type_count = fields.Integer(compute='_compute_ticket_type_count')

    # Working Hours (used as fallback for SLA calculations when not set on the SLA policy)
    resource_calendar_id = fields.Many2one(
        'resource.calendar',
        string='Working Hours',
        help='Working schedule used for SLA deadline calculation. '
             'If not set, the calendar on the SLA policy itself is used.',
    )

    # Email Configuration
    use_alias = fields.Boolean(
        string='Use Email Alias',
        default=True,
        help='Create tickets by sending an email to an alias.',
    )
    alias_id = fields.Many2one(
        'mail.alias',
        string='Email Alias',
        ondelete='restrict',
        help='Email alias for this team'
    )
    alias_name = fields.Char(
        string='Alias Name',
        related='alias_id.alias_name',
        readonly=False,
        help='Email alias name'
    )
    alias_domain_id = fields.Many2one(
        related='alias_id.alias_domain_id',
        string='Alias Domain',
        readonly=False,
    )
    alias_contact = fields.Selection(
        related='alias_id.alias_contact',
        string='Accept Emails From',
        readonly=False,
    )
    alias_email = fields.Char(
        string='Email Address',
        compute='_compute_alias_email',
    )

    @api.depends('alias_name', 'alias_domain_id.name')
    def _compute_alias_email(self):
        for team in self:
            if team.alias_name and team.alias_domain_id:
                team.alias_email = '%s@%s' % (team.alias_name, team.alias_domain_id.name)
            else:
                team.alias_email = False

    def _compute_sla_policy_count(self):
        for team in self:
            team.sla_policy_count = self.env['helpdesk.sla.policy'].search_count([
                '|', ('team_ids', 'in', team.id), ('team_all', '=', True),
            ])

    def action_go_to_website(self):
        self.ensure_one()
        website = self.website_id or self.env['website'].search([], limit=1)
        return {
            'type': 'ir.actions.act_url',
            'url': website.get_base_url() if website else '/',
            'target': 'self',
        }

    def action_view_sla_policy(self):
        self.ensure_one()
        return {
            'name': _('SLA Policies'),
            'type': 'ir.actions.act_window',
            'res_model': 'helpdesk.sla.policy',
            'view_mode': 'list,form',
            'domain': ['|', ('team_ids', 'in', self.id), ('team_all', '=', True)],
        }

    def _compute_ticket_type_count(self):
        for team in self:
            team.ticket_type_count = self.env['helpdesk.ticket.type'].search_count([
                '|', ('team_id', '=', team.id), ('team_id', '=', False),
            ])

    def action_view_ticket_types(self):
        self.ensure_one()
        return {
            'name': _('Ticket Categories'),
            'type': 'ir.actions.act_window',
            'res_model': 'helpdesk.ticket.type',
            'view_mode': 'list,form',
            'domain': ['|', ('team_id', '=', self.id), ('team_id', '=', False)],
            'context': {'default_team_id': self.id},
        }

    @api.depends('member_ids')
    def _compute_ticket_count(self):
        seven_days_ago = fields.Datetime.now() - timedelta(days=7)
        for team in self:
            tickets = self.env['helpdesk.ticket'].search([('team_id', '=', team.id)])
            open_tickets = tickets.filtered(lambda t: t.state not in ('closed', 'cancelled'))
            team.ticket_count = len(tickets)
            team.open_ticket_count = len(open_tickets)
            team.unassigned_tickets = len(open_tickets.filtered(lambda t: not t.user_id))
            team.urgent_ticket = len(open_tickets.filtered(lambda t: t.priority == '3'))
            team.sla_failed = len(open_tickets.filtered(
                lambda t: t.sla_response_status == 'breached' or t.sla_resolution_status == 'breached'
            ))
            team.ticket_closed = len(tickets.filtered(
                lambda t: t.closed_date and t.closed_date >= seven_days_ago
            ))

    @api.model
    def retrieve_dashboard(self):
        """Data for the My Tickets / My Performance banner on the Overview kanban."""
        HelpdeskTicket = self.env['helpdesk.ticket']
        now = fields.Datetime.now()
        today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        seven_days_ago = today - timedelta(days=6)

        result = {
            'helpdesk_target_closed': self.env.user.helpdesk_target_closed,
            'helpdesk_target_rating': self.env.user.helpdesk_target_rating,
            'helpdesk_target_success': self.env.user.helpdesk_target_success,
            'today': {'sla_ticket_count': 0, 'count': 0, 'rating': 0, 'success': 0},
            '7days': {'sla_ticket_count': 0, 'count': 0, 'rating': 0, 'success': 0},
            'my_all': {'count': 0, 'hours': 0, 'failed': 0},
            'my_high': {'count': 0, 'hours': 0, 'failed': 0},
            'my_urgent': {'count': 0, 'hours': 0, 'failed': 0},
            'rating_enable': True,
            'success_rate_enable': True,
        }

        def add_to(ticket, key):
            result[key]['count'] += 1
            if ticket.create_date:
                result[key]['hours'] += (now - ticket.create_date).total_seconds() / 3600.0
            if ticket.sla_response_status == 'breached' or ticket.sla_resolution_status == 'breached':
                result[key]['failed'] += 1

        open_tickets = HelpdeskTicket.search([
            ('user_id', '=', self.env.uid),
            ('state', 'not in', ('closed', 'cancelled')),
        ])
        for ticket in open_tickets:
            add_to(ticket, 'my_all')
            if ticket.priority == '2':
                add_to(ticket, 'my_high')
            elif ticket.priority == '3':
                add_to(ticket, 'my_urgent')

        closed_tickets = HelpdeskTicket.search([
            ('user_id', '=', self.env.uid),
            ('closed_date', '>=', seven_days_ago),
        ])
        for ticket in closed_tickets:
            failed = (ticket.sla_response_status == 'breached'
                      or ticket.sla_resolution_status == 'breached')
            for key in (['today', '7days'] if ticket.closed_date >= today else ['7days']):
                result[key]['count'] += 1
                if ticket.sla_policy_id:
                    result[key]['sla_ticket_count'] += 1
                    if not failed:
                        result[key]['success'] += 1

        for key in ('today', '7days'):
            result[key]['success'] = round(
                result[key]['success'] * 100.0 / (result[key]['sla_ticket_count'] or 1), 2)
        for key in ('my_all', 'my_high', 'my_urgent'):
            result[key]['hours'] = round(result[key]['hours'] / (result[key]['count'] or 1), 2)

        ratings = self.env['rating.rating'].search([
            ('res_model', '=', 'helpdesk.ticket'),
            ('res_id', 'in', closed_tickets.ids or [-1]),
            ('rating', '>=', 1),
            ('consumed', '=', True),
        ])
        today_stat = {'count': 0.0, 'score': 0.0}
        week_stat = {'count': 0.0, 'score': 0.0}
        for rating in ratings:
            if rating.write_date >= today:
                today_stat['count'] += 1
                today_stat['score'] += rating.rating
            week_stat['count'] += 1
            week_stat['score'] += rating.rating
        result['today']['rating'] = round(
            today_stat['score'] / today_stat['count'], 2) if today_stat['count'] else 0
        result['7days']['rating'] = round(
            week_stat['score'] / week_stat['count'], 2) if week_stat['count'] else 0
        return result

    def action_view_tickets(self):
        """Open tickets for this team"""
        self.ensure_one()
        return {
            'name': _('Team Tickets'),
            'type': 'ir.actions.act_window',
            'res_model': 'helpdesk.ticket',
            'view_mode': 'kanban,list,form',
            'domain': [('team_id', '=', self.id)],
            'context': {'default_team_id': self.id},
        }

    def action_open_rating(self):
        """Open customer ratings for this team"""
        self.ensure_one()
        return {
            'name': _('Customer Ratings'),
            'type': 'ir.actions.act_window',
            'res_model': 'rating.rating',
            'view_mode': 'list,form',
            'domain': [
                ('parent_res_model', '=', 'helpdesk.team'),
                ('parent_res_id', 'in', self.ids),
                ('consumed', '=', True),
            ],
        }

    def _alias_get_creation_values(self):
        """Get values to create email alias for team"""
        # Build alias creation values (no super() call as parent classes don't have this method)
        model = self.env['ir.model']._get_id('helpdesk.ticket')
        values = {
            'alias_model_id': model,
            'alias_force_thread_id': False,
            'alias_parent_model_id': False,
            'alias_parent_thread_id': False,
            # alias_defaults must be a string representation of a dict
            'alias_defaults': str({
                'team_id': self.id,
            })
        }
        return values
    
    @api.model_create_multi
    def create(self, vals_list):
        """Override create to ensure email alias is created"""
        teams = super(HelpdeskTeam, self).create(vals_list)
        
        # Create alias for each team if not provided
        for team in teams:
            if not team.alias_id:
                # Generate alias name from team name
                alias_name = team.name.lower().replace(' ', '-').replace('_', '-')
                # Remove special characters
                alias_name = ''.join(c for c in alias_name if c.isalnum() or c == '-')
                # Ensure uniqueness
                existing_alias = self.env['mail.alias'].search([
                    ('alias_name', '=', alias_name)
                ], limit=1)
                if existing_alias:
                    alias_name = f"{alias_name}-{team.id}"
                
                # Create alias
                alias_vals = team._alias_get_creation_values()
                alias_vals['alias_name'] = alias_name
                alias_vals['alias_force_thread_id'] = False
                alias_vals['alias_parent_model_id'] = False
                alias_vals['alias_parent_thread_id'] = False
                
                alias = self.env['mail.alias'].create(alias_vals)
                team.alias_id = alias.id

        teams._ensure_timesheet_project()
        teams._ensure_livechat_channel()
        return teams
    
    def write(self, vals):
        """Override write to update alias if team name changes"""
        result = super(HelpdeskTeam, self).write(vals)
        
        # Update alias name if team name changed
        if 'name' in vals and self.alias_id:
            alias_name = vals['name'].lower().replace(' ', '-').replace('_', '-')
            alias_name = ''.join(c for c in alias_name if c.isalnum() or c == '-')
            
            # Check if alias name is already taken
            existing_alias = self.env['mail.alias'].search([
                ('alias_name', '=', alias_name),
                ('id', '!=', self.alias_id.id)
            ], limit=1)
            
            if not existing_alias:
                self.alias_id.alias_name = alias_name

        if vals.get('use_helpdesk_timesheet'):
            self._ensure_timesheet_project()

        if vals.get('use_website_helpdesk_livechat'):
            self._ensure_livechat_channel()

        return result

    def _ensure_livechat_channel(self):
        for team in self:
            if team.use_website_helpdesk_livechat and not team.livechat_channel_id:
                channel = self.env['im_livechat.channel'].search(
                    [('name', '=', team.name)], limit=1,
                )
                if not channel:
                    channel = self.env['im_livechat.channel'].create({
                        'name': team.name,
                        'user_ids': [(4, self.env.uid)],
                    })
                team.livechat_channel_id = channel.id

    def _ensure_timesheet_project(self):
        for team in self:
            if team.use_helpdesk_timesheet and not team.project_id:
                team.project_id = self.env['project.project'].create({
                    'name': team.name,
                    'allow_timesheets': True,
                })