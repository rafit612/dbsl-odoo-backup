# -- coding: utf-8 --
from odoo import models, fields, api, _
from odoo.tools import html2plaintext
from datetime import datetime, timedelta, time

import logging
_logger = logging.getLogger(__name__)


class HelpdeskTicket(models.Model):
    _name = 'helpdesk.ticket'
    _description = 'Helpdesk Ticket'
    _inherit = ['rating.mixin', 'mail.thread', 'mail.activity.mixin', 'portal.mixin', 'utm.mixin']
    _order = 'create_date desc'
    _rec_name = 'ticket_number'

    # ── Basic ──────────────────────────────────────────────────────────────
    name = fields.Char(string='Subject', required=True, tracking=True)
    ticket_number = fields.Char(
        string='Ticket Number', readonly=True, copy=False, index=True,
        default=lambda self: _('New'),
    )
    description = fields.Html(string='Description')
    internal_note = fields.Html(
        string='Internal Notes',
        groups='dotbd_helpdesk_community.group_helpdesk_user,'
               'dotbd_helpdesk_community.group_helpdesk_agent,'
               'dotbd_helpdesk_community.group_helpdesk_manager',
    )

    # ── Stage / State ──────────────────────────────────────────────────────
    stage_id = fields.Many2one(
        'helpdesk.stage', string='Stage',
        default=lambda self: self.env['helpdesk.stage'].search([('state_type', '=', 'new')], limit=1),
        tracking=True, group_expand='_read_group_stage_ids',
        ondelete='restrict', index=True, copy=False,
    )
    state = fields.Selection([
        ('new', 'New'), ('assigned', 'Assigned'), ('in_progress', 'In Progress'),
        ('resolved', 'Resolved'), ('closed', 'Closed'), ('cancelled', 'Cancelled'),
    ], string='Status', default='new', required=True, tracking=True, copy=False, index=True)
    fold = fields.Boolean(related='stage_id.fold', string='Folded Stage')
    kanban_state = fields.Selection([
        ('normal', 'In Progress'), ('done', 'Ready for Next Stage'), ('blocked', 'Blocked'),
    ], string='Kanban State', default='normal', tracking=True, copy=False)
    kanban_state_label = fields.Char(compute='_compute_kanban_state_label')
    last_stage_update = fields.Datetime(string='Last Stage Update', readonly=True)

    # ── Priority ───────────────────────────────────────────────────────────
    priority = fields.Selection([
        ('0', 'Low'), ('1', 'Normal'), ('2', 'High'), ('3', 'Urgent'),
    ], string='Priority', default='0', tracking=True, index=True)

    # ── Classification ─────────────────────────────────────────────────────
    ticket_type_id = fields.Many2one('helpdesk.ticket.type', string='Type', tracking=True)
    tag_ids = fields.Many2many(
        'helpdesk.tag', 'helpdesk_ticket_tag_rel', 'ticket_id', 'tag_id', string='Tags',
    )

    # ── Customer ───────────────────────────────────────────────────────────
    partner_id = fields.Many2one('res.partner', string='Customer', tracking=True, index=True)
    partner_name = fields.Char(
        string='Customer Name', compute='_compute_partner_info',
        store=True, readonly=False,
    )
    partner_email = fields.Char(
        string='Customer Email', compute='_compute_partner_info',
        store=True, readonly=False,
    )
    partner_phone = fields.Char(
        string='Customer Phone', compute='_compute_partner_info',
        store=True, readonly=False,
    )

    @api.depends('partner_id')
    def _compute_partner_info(self):
        for ticket in self:
            if ticket.partner_id:
                ticket.partner_name = ticket.partner_id.name
                ticket.partner_email = ticket.partner_id.email
                ticket.partner_phone = ticket.partner_id.phone

    # ── Assignment ─────────────────────────────────────────────────────────
    user_id = fields.Many2one('res.users', string='Assigned To', tracking=True, index=True)
    team_id = fields.Many2one('helpdesk.team', string='Team', tracking=True, index=True)

    # ── Dates ──────────────────────────────────────────────────────────────
    assigned_date = fields.Datetime(string='Assigned Date', readonly=True)
    resolved_date = fields.Datetime(string='Resolved Date', readonly=True)
    closed_date = fields.Datetime(string='Closed Date', readonly=True)

    # ── SLA ────────────────────────────────────────────────────────────────
    sla_policy_id = fields.Many2one('helpdesk.sla.policy', string='SLA Policy')
    sla_response_deadline = fields.Datetime(string='SLA Response Deadline')
    sla_resolution_deadline = fields.Datetime(string='SLA Resolution Deadline')
    sla_response_status = fields.Selection([
        ('met', 'Met'), ('at_risk', 'At Risk'), ('breached', 'Breached'),
    ], string='SLA Response Status', compute='_compute_sla_status', store=True)
    sla_resolution_status = fields.Selection([
        ('met', 'Met'), ('at_risk', 'At Risk'), ('breached', 'Breached'),
    ], string='SLA Resolution Status', compute='_compute_sla_status', store=True)
    sla_paused_since = fields.Datetime(
        string='SLA Paused Since', readonly=True, copy=False,
        help='Set when ticket enters an SLA-excluded stage; cleared on exit.',
    )

    # ── Response-time tracking ─────────────────────────────────────────────
    first_response_hours = fields.Float(
        string='Hours to First Response', digits=(16, 2), readonly=True, copy=False, aggregator='avg',
    )
    avg_response_hours = fields.Float(
        string='Avg. Hours to Respond', digits=(16, 2), readonly=True, copy=False, aggregator='avg',
    )
    oldest_unanswered_customer_message_date = fields.Datetime(
        string='Oldest Unanswered Message', readonly=True, copy=False,
    )

    # ── Rotting / overdue ──────────────────────────────────────────────────
    is_rotting = fields.Boolean(
        string='Is Rotting', compute='_compute_is_rotting', store=True,
    )
    is_overdue = fields.Boolean(
        string='Is Overdue', compute='_compute_is_overdue', store=True,
    )

    # ── Kanban color ───────────────────────────────────────────────────────
    color = fields.Integer(string='Color Index')

    # ── Live chat origin ───────────────────────────────────────────────────
    origin_channel_id = fields.Many2one(
        'discuss.channel', string='Live Chat Conversation', copy=False,
        help='Conversation this ticket was created from.',
    )

    # ── Timesheets ─────────────────────────────────────────────────────────
    use_helpdesk_timesheet = fields.Boolean(
        related='team_id.use_helpdesk_timesheet', string='Use Timesheets',
    )
    project_id = fields.Many2one(related='team_id.project_id', store=True)
    timesheet_ids = fields.One2many(
        'account.analytic.line', 'helpdesk_ticket_id', string='Timesheets',
    )
    total_hours_spent = fields.Float(
        string='Hours Spent', compute='_compute_total_hours_spent',
        store=True, aggregator='avg',
    )

    # ── Repairs ────────────────────────────────────────────────────────────
    use_product_repairs = fields.Boolean(
        related='team_id.use_product_repairs', string='Use Repairs',
    )
    repair_order_ids = fields.One2many(
        'repair.order', 'helpdesk_ticket_id', string='Repair Orders',
    )
    repair_count = fields.Integer(string='Repairs', compute='_compute_repair_count')

    # ── Coupons / Gift Cards ───────────────────────────────────────────────
    use_coupons = fields.Boolean(related='team_id.use_coupons', string='Use Coupons')
    use_giftcards = fields.Boolean(related='team_id.use_giftcards', string='Use Gift Cards')
    coupon_ids = fields.One2many(
        'loyalty.card', 'helpdesk_ticket_id', string='Generated Coupons',
    )
    coupon_count = fields.Integer(string='Coupons', compute='_compute_coupon_count')

    @api.depends('coupon_ids')
    def _compute_coupon_count(self):
        for ticket in self:
            ticket.coupon_count = len(ticket.coupon_ids)

    def action_generate_coupon(self):
        self.ensure_one()
        program_type = self.env.context.get('coupon_program_type', 'coupons')
        return {
            'name': _('Generate a Coupon') if program_type == 'coupons' else _('Generate a Gift Card'),
            'type': 'ir.actions.act_window',
            'res_model': 'helpdesk.coupon.generate',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_ticket_id': self.id,
                'default_program_type': program_type,
            },
        }

    def action_convert_to_lead(self):
        self.ensure_one()
        return {
            'name': _('Convert to Lead'),
            'type': 'ir.actions.act_window',
            'res_model': 'helpdesk.ticket.to.lead',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_ticket_id': self.id},
        }

    def action_open_origin_channel(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'mail.action_discuss',
            'params': {'active_id': self.origin_channel_id.id},
        }

    def action_view_coupons(self):
        self.ensure_one()
        return {
            'name': _('Coupons'),
            'type': 'ir.actions.act_window',
            'res_model': 'loyalty.card',
            'view_mode': 'list,form',
            'domain': [('helpdesk_ticket_id', '=', self.id)],
        }

    @api.depends('timesheet_ids.unit_amount')
    def _compute_total_hours_spent(self):
        for ticket in self:
            ticket.total_hours_spent = sum(ticket.timesheet_ids.mapped('unit_amount'))

    @api.depends('repair_order_ids')
    def _compute_repair_count(self):
        for ticket in self:
            ticket.repair_count = len(ticket.repair_order_ids)

    def action_create_repair(self):
        self.ensure_one()
        return {
            'name': _('Repair Order'),
            'type': 'ir.actions.act_window',
            'res_model': 'repair.order',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_helpdesk_ticket_id': self.id,
                'default_partner_id': self.partner_id.id,
            },
        }

    def action_view_repairs(self):
        self.ensure_one()
        return {
            'name': _('Repair Orders'),
            'type': 'ir.actions.act_window',
            'res_model': 'repair.order',
            'view_mode': 'list,form',
            'domain': [('helpdesk_ticket_id', '=', self.id)],
            'context': {
                'default_helpdesk_ticket_id': self.id,
                'default_partner_id': self.partner_id.id,
            },
        }

    # ── Portal closing ─────────────────────────────────────────────────────
    closed_by_partner = fields.Boolean(string='Closed by Customer', readonly=True, copy=False)

    # ── False positive / spam filtering ─────────────────────────────────────
    active = fields.Boolean(
        default=True, tracking=True,
        help='False positives (bounces, blocked senders, duplicates) are automatically '
             'archived instead of deleted, so they can be reviewed or restored.',
    )
    spam_reason = fields.Char(
        string='Auto-Filter Reason', readonly=True, copy=False,
        help='Why this ticket was automatically flagged as a false positive.',
    )

    # ── Misc computed ──────────────────────────────────────────────────────
    is_assigned = fields.Boolean(compute='_compute_is_assigned', store=True)
    days_since_creation = fields.Integer(compute='_compute_days_since_creation', store=True)
    days_to_resolve = fields.Integer(compute='_compute_days_to_resolve', store=True)
    attachment_count = fields.Integer(string='Attachments', compute='_compute_attachment_count')

    # ── Computed methods ───────────────────────────────────────────────────
    @api.depends('user_id')
    def _compute_is_assigned(self):
        for t in self:
            t.is_assigned = bool(t.user_id)

    @api.depends('stage_id', 'last_stage_update', 'state')
    def _compute_is_rotting(self):
        now = fields.Datetime.now()
        for t in self:
            if t.state in ('closed', 'cancelled', 'resolved'):
                t.is_rotting = False
                continue
            threshold = t.stage_id.rotting_threshold_days if t.stage_id else 0
            if threshold and t.last_stage_update:
                t.is_rotting = (now - t.last_stage_update).days >= threshold
            else:
                t.is_rotting = False

    @api.depends('sla_resolution_deadline', 'state')
    def _compute_is_overdue(self):
        now = fields.Datetime.now()
        for t in self:
            if t.sla_resolution_deadline and t.state not in ('resolved', 'closed', 'cancelled'):
                t.is_overdue = t.sla_resolution_deadline < now
            else:
                t.is_overdue = False

    @api.depends('create_date')
    def _compute_days_since_creation(self):
        for t in self:
            t.days_since_creation = (fields.Datetime.now() - t.create_date).days if t.create_date else 0

    @api.depends('create_date', 'resolved_date')
    def _compute_days_to_resolve(self):
        for t in self:
            t.days_to_resolve = (t.resolved_date - t.create_date).days if (t.resolved_date and t.create_date) else 0

    @api.depends('sla_response_deadline', 'sla_resolution_deadline', 'state', 'assigned_date', 'resolved_date')
    def _compute_sla_status(self):
        now = fields.Datetime.now()
        for t in self:
            # Response
            if t.sla_response_deadline:
                if t.state in ('resolved', 'closed', 'cancelled'):
                    t.sla_response_status = 'met' if (t.assigned_date and t.assigned_date <= t.sla_response_deadline) else 'breached'
                elif t.sla_response_deadline < now:
                    t.sla_response_status = 'breached'
                elif (t.sla_response_deadline - now).total_seconds() < 7200:
                    t.sla_response_status = 'at_risk'
                else:
                    t.sla_response_status = 'met'
            else:
                t.sla_response_status = False

            # Resolution
            if t.sla_resolution_deadline:
                if t.state in ('resolved', 'closed'):
                    t.sla_resolution_status = 'met' if (t.resolved_date and t.resolved_date <= t.sla_resolution_deadline) else 'breached'
                elif t.sla_resolution_deadline < now:
                    t.sla_resolution_status = 'breached'
                elif (t.sla_resolution_deadline - now).total_seconds() < 14400:
                    t.sla_resolution_status = 'at_risk'
                else:
                    t.sla_resolution_status = 'met'
            else:
                t.sla_resolution_status = False

    def _compute_attachment_count(self):
        for t in self:
            t.attachment_count = t.message_attachment_count

    @api.depends('kanban_state', 'stage_id')
    def _compute_kanban_state_label(self):
        for t in self:
            if t.kanban_state == 'blocked':
                t.kanban_state_label = t.stage_id.legend_blocked or 'Blocked'
            elif t.kanban_state == 'done':
                t.kanban_state_label = t.stage_id.legend_done or 'Ready'
            else:
                t.kanban_state_label = t.stage_id.legend_normal or 'In Progress'

    @api.model
    def _read_group_stage_ids(self, stages, domain):
        return stages.search([])

    # ── display_name ───────────────────────────────────────────────────────
    @api.depends('ticket_number', 'name')
    def _compute_display_name(self):
        for t in self:
            if t.name:
                t.display_name = '%s - %s' % (t.ticket_number, t.name)
            else:
                t.display_name = t.ticket_number or _('New Ticket')

    def _get_access_token(self):
        self.ensure_one()
        return self._portal_ensure_token()

    # ── Portal mixin ───────────────────────────────────────────────────────
    def _compute_access_url(self):
        super()._compute_access_url()
        for t in self:
            t.access_url = '/my/tickets/%s' % t.id

    # ── Rating mixin ───────────────────────────────────────────────────────
    def _rating_get_parent_field_name(self):
        return 'team_id'

    def action_send_rating_request(self):
        self.ensure_one()
        if self.partner_id:
            self.rating_send_request(
                self.env.ref('dotbd_helpdesk_community.mail_template_helpdesk_rating', raise_if_not_found=False),
                lang=self.partner_id.lang,
                force_send=True,
            )
        return True

    def action_open_rating(self):
        self.ensure_one()
        return {
            'name': _('Ratings'),
            'type': 'ir.actions.act_window',
            'res_model': 'rating.rating',
            'view_mode': 'list,form',
            'domain': [('res_model', '=', 'helpdesk.ticket'), ('res_id', 'in', self.ids)],
        }

    # ── Portal close ───────────────────────────────────────────────────────
    def action_portal_close(self):
        self.ensure_one()
        if not self.team_id.allow_portal_ticket_closing:
            return False
        if self.state in ('closed', 'cancelled'):
            return False
        self.with_context(skip_state_validation=True).write({
            'state': 'closed',
            'closed_by_partner': True,
        })
        return True

    # ── False positive / spam detection ────────────────────────────────────
    def action_mark_not_spam(self):
        self.write({'active': True, 'spam_reason': False})
        return True

    @api.model
    def _detect_spam(self, vals):
        """Return (is_spam, reason) for a ticket about to be created, based on
        configurable keyword/domain blocklists and duplicate-submission detection."""
        icp = self.env['ir.config_parameter'].sudo()
        if icp.get_param('helpdesk.spam_filter_enabled', 'True') != 'True':
            return False, False

        subject = vals.get('name') or ''
        description = html2plaintext(vals.get('description') or '') if vals.get('description') else ''
        text_blob = ('%s %s' % (subject, description)).lower()

        keywords = [k.strip().lower() for k in (icp.get_param('helpdesk.spam_keywords') or '').split(',') if k.strip()]
        for keyword in keywords:
            if keyword in text_blob:
                return True, _('Matched blocked keyword/phrase: "%s"') % keyword

        partner_email = (vals.get('partner_email') or '').strip().lower()
        if not partner_email and vals.get('partner_id'):
            partner_email = (self.env['res.partner'].browse(vals['partner_id']).email or '').strip().lower()
        domain = partner_email.split('@')[-1] if '@' in partner_email else False
        blocked_domains = [d.strip().lower() for d in (icp.get_param('helpdesk.spam_blocked_domains') or '').split(',') if d.strip()]
        if domain and domain in blocked_domains:
            return True, _('Sender domain "%s" is blocked') % domain

        dedup_minutes = int(icp.get_param('helpdesk.spam_dedup_window_minutes', 0) or 0)
        if dedup_minutes and subject:
            dup_domain = [('create_date', '>=', fields.Datetime.now() - timedelta(minutes=dedup_minutes)),
                          ('name', '=', subject)]
            if vals.get('partner_id'):
                dup_domain.append(('partner_id', '=', vals['partner_id']))
            elif partner_email:
                dup_domain.append(('partner_email', '=', partner_email))
            else:
                dup_domain = None
            if dup_domain and self.search(dup_domain, limit=1):
                return True, _('Duplicate of a ticket submitted within the last %d minute(s)') % dedup_minutes

        return False, False

    # ── CRUD ───────────────────────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            is_spam, reason = self._detect_spam(vals)
            if is_spam:
                vals['active'] = False
                vals['spam_reason'] = reason

            if vals.get('ticket_number', _('New')) == _('New'):
                vals['ticket_number'] = self._generate_ticket_number(vals)

            # Default team for tickets created without one (e.g. website forms)
            if not vals.get('team_id'):
                team = self.env['helpdesk.team'].search(
                    [('use_website_helpdesk_form', '=', True)], limit=1,
                ) or self.env['helpdesk.team'].search([], limit=1)
                if team:
                    vals['team_id'] = team.id

            # Resolve partner from contact details (e.g. website form submissions)
            if not vals.get('partner_id') and vals.get('partner_email'):
                Partner = self.env['res.partner'].sudo()
                partner = Partner.search([('email', '=ilike', vals['partner_email'])], limit=1)
                if not partner:
                    partner = Partner.create({
                        'name': vals.get('partner_name') or vals['partner_email'],
                        'email': vals['partner_email'],
                        'phone': vals.get('partner_phone'),
                    })
                vals['partner_id'] = partner.id

            # Sync stage_id ↔ state
            if not vals.get('stage_id'):
                state = vals.get('state', 'new')
                stage = self.env['helpdesk.stage'].search([('state_type', '=', state)], limit=1)
                if not stage:
                    stage = self.env['helpdesk.stage'].search([], order='sequence', limit=1)
                if stage:
                    vals['stage_id'] = stage.id
            elif 'state' not in vals and vals.get('stage_id'):
                stage = self.env['helpdesk.stage'].browse(vals['stage_id'])
                if stage.exists() and stage.state_type:
                    vals['state'] = stage.state_type

            vals['last_stage_update'] = fields.Datetime.now()

        tickets = super().create(vals_list)

        for ticket in tickets:
            if not ticket.active:
                ticket.message_post(
                    body=_('Automatically filtered as a false positive: %s') % (ticket.spam_reason or ''),
                    message_type='notification',
                )
                continue
            if not ticket.sla_policy_id:
                ticket._assign_sla_policy()
            if not ticket.sla_resolution_deadline:
                ticket._calculate_sla_deadlines()

        return tickets

    def write(self, vals):
        # Sync stage_id ↔ state
        if 'stage_id' in vals and 'state' not in vals:
            stage = self.env['helpdesk.stage'].browse(vals['stage_id'])
            if stage.exists() and stage.state_type:
                vals['state'] = stage.state_type
        elif 'state' in vals and 'stage_id' not in vals:
            stage = self.env['helpdesk.stage'].search([('state_type', '=', vals['state'])], limit=1)
            if stage:
                vals['stage_id'] = stage.id

        # SLA pause/resume when stage changes
        sla_resume_updates = {}
        if 'stage_id' in vals:
            new_stage = self.env['helpdesk.stage'].browse(vals['stage_id'])
            now = fields.Datetime.now()
            for ticket in self:
                if not ticket.sla_policy_id:
                    continue
                excluded = ticket.sla_policy_id.exclude_stage_ids
                entering_excluded = new_stage in excluded
                leaving_excluded = ticket.stage_id in excluded and new_stage not in excluded

                if entering_excluded and not ticket.sla_paused_since:
                    vals.setdefault('sla_paused_since', now)
                elif leaving_excluded and ticket.sla_paused_since:
                    paused_hours = (now - ticket.sla_paused_since).total_seconds() / 3600.0
                    updates = {'sla_paused_since': False}
                    if ticket.sla_response_deadline:
                        updates['sla_response_deadline'] = (
                            ticket.sla_response_deadline + timedelta(hours=paused_hours)
                        )
                    if ticket.sla_resolution_deadline:
                        updates['sla_resolution_deadline'] = (
                            ticket.sla_resolution_deadline + timedelta(hours=paused_hours)
                        )
                    sla_resume_updates[ticket.id] = updates

        # Update dates on state change
        if 'state' in vals:
            for ticket in self:
                new_state = vals['state']
                if new_state == 'assigned' and ticket.state != 'assigned':
                    vals.setdefault('assigned_date', fields.Datetime.now())
                elif new_state == 'resolved' and ticket.state != 'resolved':
                    vals.setdefault('resolved_date', fields.Datetime.now())
                elif new_state == 'closed' and ticket.state != 'closed':
                    vals.setdefault('closed_date', fields.Datetime.now())
                vals['last_stage_update'] = fields.Datetime.now()

        # Auto-assign date when user set
        if 'user_id' in vals and vals['user_id']:
            for ticket in self:
                if not ticket.assigned_date:
                    vals.setdefault('assigned_date', fields.Datetime.now())

        # Re-match SLA when relevant fields change
        if any(f in vals for f in ('priority', 'ticket_type_id', 'team_id')):
            for ticket in self:
                if not ticket.sla_policy_id or (
                    ticket.sla_policy_id and not ticket.sla_policy_id._matches_ticket(ticket)
                ):
                    ticket._assign_sla_policy()

        result = super().write(vals)

        # Apply per-ticket SLA resume (must be after super to avoid re-entrancy)
        for ticket_id, updates in sla_resume_updates.items():
            self.browse(ticket_id).write(updates)

        # Send stage email template
        if 'stage_id' in vals:
            new_stage = self.env['helpdesk.stage'].browse(vals['stage_id'])
            if new_stage.exists() and new_stage.template_id:
                for ticket in self:
                    if ticket.active and ticket.partner_id and ticket.partner_id.email:
                        try:
                            new_stage.template_id.send_mail(ticket.id, force_send=False)
                        except Exception as e:
                            _logger.warning('Stage email template failed for ticket %s: %s', ticket.id, e)

        # Send rating request when resolved (team feature toggle)
        if vals.get('state') == 'resolved':
            for ticket in self:
                if ticket.active and ticket.team_id.use_rating and ticket.partner_id and ticket.partner_id.email:
                    try:
                        ticket.action_send_rating_request()
                    except Exception as e:
                        _logger.warning('Rating request failed for ticket %s: %s', ticket.id, e)

        # Notify customer and assignee/team lead when a ticket is closed
        if vals.get('state') == 'closed':
            icp = self.env['ir.config_parameter'].sudo()
            if icp.get_param('helpdesk.notify_on_close', 'True') == 'True':
                customer_tmpl = self.env.ref(
                    'dotbd_helpdesk_community.email_template_ticket_closed_customer', raise_if_not_found=False)
                internal_tmpl = self.env.ref(
                    'dotbd_helpdesk_community.email_template_ticket_closed_internal', raise_if_not_found=False)
                for ticket in self:
                    if not ticket.active:
                        continue
                    if customer_tmpl and ticket.partner_id and ticket.partner_id.email:
                        try:
                            customer_tmpl.sudo().send_mail(ticket.id, force_send=False)
                        except Exception as e:
                            _logger.warning('Ticket closed customer email failed for ticket %s: %s', ticket.id, e)
                    recipient = ticket.user_id or ticket.team_id.team_leader_id
                    if internal_tmpl and recipient and recipient.email:
                        try:
                            internal_tmpl.sudo().send_mail(
                                ticket.id, force_send=False,
                                email_values={'email_to': recipient.email, 'recipient_ids': []},
                            )
                        except Exception as e:
                            _logger.warning(
                                'Ticket closed internal email failed for ticket %s: %s', ticket.id, e)

        return result

    # ── Email integration ──────────────────────────────────────────────────
    @api.model
    def message_new(self, msg_dict, custom_values=None):
        custom_values = custom_values or {}
        email_from = msg_dict.get('email_from', '')
        partner_ids = msg_dict.get('partner_ids', [])
        email_to = msg_dict.get('to', '')

        # Find or create partner
        partner = None
        if partner_ids:
            partner = self.env['res.partner'].browse(partner_ids[0])
        elif email_from:
            email_address = email_from
            name = email_from
            if '<' in email_from and '>' in email_from:
                name = email_from.split('<')[0].strip().strip('"\'')
                email_address = email_from.split('<')[1].split('>')[0].strip()
            partner = self.env['res.partner'].search([('email', '=', email_address)], limit=1)
            if not partner:
                partner = self.env['res.partner'].create({'name': name or email_address, 'email': email_address})

        # Find team from alias
        team = None
        if email_to and '@' in email_to:
            alias_name = email_to.split('@')[0].strip()
            alias = self.env['mail.alias'].search([('alias_name', '=', alias_name)], limit=1)
            if alias and alias.alias_model_id.model == 'helpdesk.ticket':
                team = self.env['helpdesk.team'].search([('alias_id', '=', alias.id)], limit=1)
                if not team and alias.alias_defaults:
                    import ast
                    try:
                        defaults = ast.literal_eval(alias.alias_defaults)
                        if 'team_id' in defaults:
                            team = self.env['helpdesk.team'].browse(defaults['team_id'])
                    except Exception:
                        pass

        ticket_vals = {
            'name': msg_dict.get('subject') or _('New Ticket from Email'),
            'description': msg_dict.get('body_html') or msg_dict.get('body') or '',
            'partner_id': partner.id if partner else False,
        }
        if team:
            ticket_vals['team_id'] = team.id

        ticket_vals.update(custom_values)
        # Drop stale alias defaults that no longer match a ticket field
        ticket_vals = {k: v for k, v in ticket_vals.items() if k in self._fields}
        return super().message_new(msg_dict, custom_values=ticket_vals)

    # ── Action buttons ─────────────────────────────────────────────────────
    def action_assign(self):
        self.write({'user_id': self.env.user.id, 'state': 'assigned'})
        return True

    def action_start_progress(self):
        self.write({'state': 'in_progress'})
        return True

    def action_resolve(self):
        self.write({'state': 'resolved'})
        return True

    def action_close(self):
        self.write({'state': 'closed'})
        return True

    def action_cancel(self):
        self.write({'state': 'cancelled'})
        return True

    def action_reopen(self):
        self.with_context(skip_state_validation=True).write({
            'state': 'in_progress', 'resolved_date': False, 'closed_date': False,
        })
        return True

    # ── Ticket number ──────────────────────────────────────────────────────
    @api.model
    def _generate_ticket_number(self, vals):
        team = False
        if vals.get('team_id'):
            team = self.env['helpdesk.team'].browse(vals['team_id'])
        seq = None
        if team and team.sequence_id:
            seq = team.sequence_id
        if not seq:
            seq = self.env['ir.sequence'].search(
                [('code', '=', 'helpdesk.ticket'), ('company_id', 'in', [False, self.env.company.id])],
                limit=1,
            )
        if seq:
            return seq.next_by_id()
        return self.env['ir.sequence'].next_by_code('helpdesk.ticket') or '#%s' % fields.Datetime.now()

    # ── SLA helpers ────────────────────────────────────────────────────────
    def _assign_sla_policy(self):
        for ticket in self:
            if ticket.sla_policy_id:
                continue
            if ticket.team_id and not ticket.team_id.use_sla:
                continue
            policy = self.env['helpdesk.sla.policy']._find_matching_policy(ticket)
            if policy:
                ticket.sla_policy_id = policy.id
                ticket._calculate_sla_deadlines()

    def _calculate_sla_deadlines(self):
        if not self.sla_policy_id:
            return
        policy = self.sla_policy_id
        now = fields.Datetime.now()
        working_calendar = policy.working_hours_id
        if not working_calendar and self.team_id and self.team_id.resource_calendar_id:
            working_calendar = self.team_id.resource_calendar_id
        use_working_hours = bool(working_calendar)

        if policy.response_time:
            self.sla_response_deadline = (
                self._calculate_working_hours_deadline(now, policy.response_time, working_calendar, policy.timezone or 'UTC')
                if use_working_hours else now + timedelta(hours=policy.response_time)
            )
        if policy.resolution_time:
            self.sla_resolution_deadline = (
                self._calculate_working_hours_deadline(now, policy.resolution_time, working_calendar, policy.timezone or 'UTC')
                if use_working_hours else now + timedelta(hours=policy.resolution_time)
            )

    def _calculate_working_hours_deadline(self, start_time, hours, calendar, tz_name='UTC'):
        if not calendar:
            return start_time + timedelta(hours=hours)
        try:
            cal = self.env['resource.calendar'].browse(calendar.id)
            if hasattr(cal, 'plan_hours'):
                return cal.plan_hours(hours, start_time, compute_leaves=True)
        except Exception as e:
            _logger.warning('Working hours deadline calculation failed: %s', e)
        return start_time + timedelta(hours=hours)

    @api.model
    def _check_sla_status(self):
        open_tickets = self.search([
            ('state', 'not in', ('resolved', 'closed', 'cancelled')),
            ('sla_policy_id', '!=', False),
        ])
        open_tickets._compute_sla_status()
        return True

    @api.model
    def _auto_close_resolved_tickets(self):
        icp = self.env['ir.config_parameter'].sudo()
        if icp.get_param('helpdesk.auto_close_resolved', False):
            days = int(icp.get_param('helpdesk.auto_close_days', 7))
            cutoff = fields.Datetime.now() - timedelta(days=days)
            resolved = self.search([('state', '=', 'resolved'), ('resolved_date', '<=', cutoff)])
            for ticket in resolved:
                ticket.with_context(skip_state_validation=True).write({'state': 'closed'})
                ticket.message_post(
                    body=_('Ticket automatically closed after %d days in resolved state.') % days,
                    message_type='notification',
                )

        # Per-team automatic closing of inactive tickets
        teams = self.env['helpdesk.team'].search([
            ('auto_close_ticket', '=', True), ('to_stage_id', '!=', False),
        ])
        for team in teams:
            cutoff = fields.Datetime.now() - timedelta(days=team.auto_close_day or 7)
            domain = [
                ('team_id', '=', team.id),
                ('state', 'not in', ('closed', 'cancelled')),
                ('write_date', '<=', cutoff),
            ]
            if team.from_stage_ids:
                domain.append(('stage_id', 'in', team.from_stage_ids.ids))
            for ticket in self.search(domain):
                ticket.with_context(skip_state_validation=True).write({
                    'stage_id': team.to_stage_id.id,
                })
                ticket.message_post(
                    body=_('Ticket automatically closed after %d days of inactivity.')
                         % (team.auto_close_day or 7),
                    message_type='notification',
                )

    # ── Search override ────────────────────────────────────────────────────
    @api.model
    def search(self, args, offset=0, limit=None, order=None):
        if self.env.context.get('search_default_today'):
            today = fields.Date.context_today(self)
            args = [
                ('create_date', '>=', fields.Datetime.to_string(datetime.combine(today, time.min))),
                ('create_date', '<=', fields.Datetime.to_string(datetime.combine(today, time.max))),
            ] + args
        return super().search(args, offset=offset, limit=limit, order=order)
