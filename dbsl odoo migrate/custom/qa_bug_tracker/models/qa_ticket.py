# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError

TICKET_PRIORITY = [
    ('0', 'Low'),
    ('1', 'Medium'),
    ('2', 'High'),
    ('3', 'Urgent'),
]

TICKET_STATE = [
    ('new', 'New'),
    ('in_progress', 'In Progress'),
    ('waiting', 'Waiting for Info'),
    ('escalated', 'Escalated to Bug'),
    ('resolved', 'Resolved'),
    ('closed', 'Closed'),
]

TICKET_SOURCE = [
    ('portal', 'Portal'),
    ('email', 'Email'),
    ('internal', 'Internal'),
    ('client', 'Client Report'),
    ('phone', 'Phone'),
]

TICKET_CATEGORY = [
    ('bug', 'Bug / Defect'),
    ('feature', 'Feature Request'),
    ('question', 'Question'),
    ('improvement', 'Improvement'),
    ('support', 'Technical Support'),
    ('access', 'Access / Permission'),
    ('data', 'Data Issue'),
    ('other', 'Other'),
]


class QaTicket(models.Model):
    _name = 'qa.ticket'
    _description = 'QA Support Ticket'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'portal.mixin']
    _order = 'priority desc, create_date desc, id desc'
    _rec_name = 'display_name'

    # ── Identity ─────────────────────────────────────────────────────
    ticket_id = fields.Char(
        string='Ticket ID', readonly=True, copy=False,
        default='New', index=True,
    )
    name = fields.Char(
        string='Subject', required=True, tracking=True, index='trigram',
    )
    display_name = fields.Char(compute='_compute_display_name', store=True)
    active = fields.Boolean(default=True)
    color = fields.Integer(string='Color Index')

    # ── Description ──────────────────────────────────────────────────
    description = fields.Html(
        string='Description', sanitize_attributes=False,
        help="Detailed description of the issue or request.",
    )

    # ── Classification ───────────────────────────────────────────────
    category = fields.Selection(
        TICKET_CATEGORY, string='Category', default='bug',
        required=True, tracking=True,
    )
    priority = fields.Selection(
        TICKET_PRIORITY, string='Priority', default='1', tracking=True,
    )
    state = fields.Selection(
        TICKET_STATE, string='Status', default='new',
        required=True, tracking=True, index=True,
    )
    source = fields.Selection(
        TICKET_SOURCE, string='Source', default='portal',
        tracking=True,
    )

    # ── Submitter ────────────────────────────────────────────────────
    submitter_id = fields.Many2one(
        'res.partner', string='Submitted By',
        required=True, tracking=True, index=True,
    )
    submitter_email = fields.Char(
        string='Contact Email',
        related='submitter_id.email', store=True, readonly=False,
    )
    submitter_phone = fields.Char(
        string='Contact Phone',
        related='submitter_id.phone', store=True, readonly=False,
    )

    # ── Assignment ───────────────────────────────────────────────────
    project_id = fields.Many2one(
        'project.project', string='Project', tracking=True, index=True,
    )
    assigned_to_id = fields.Many2one(
        'res.users', string='Assigned To', tracking=True,
        domain="[('share', '=', False)]",
    )
    team_notes = fields.Html(
        string='Internal Notes',
        help="Internal notes not visible to the submitter.",
    )

    # ── Bug Conversion ───────────────────────────────────────────────
    bug_id = fields.Many2one(
        'qa.bug.report', string='Converted to Bug',
        readonly=True, tracking=True,
    )
    is_escalated = fields.Boolean(
        string='Escalated', compute='_compute_is_escalated', store=True,
    )

    # ── Attachments ──────────────────────────────────────────────────
    attachment_ids = fields.Many2many(
        'ir.attachment', 'qa_ticket_attachment_rel',
        'ticket_id', 'attachment_id',
        string='Attachments',
    )

    # ── Dates ────────────────────────────────────────────────────────
    date_submitted = fields.Datetime(
        string='Date Submitted', default=fields.Datetime.now,
        readonly=True, copy=False,
    )
    date_assigned = fields.Datetime(
        string='Date Assigned', readonly=True, copy=False,
    )
    date_resolved = fields.Datetime(
        string='Date Resolved', readonly=True, copy=False,
    )
    date_closed = fields.Datetime(
        string='Date Closed', readonly=True, copy=False,
    )

    # ── Metrics ──────────────────────────────────────────────────────
    days_open = fields.Integer(
        string='Days Open', compute='_compute_days_open', store=True,
    )

    # ── Resolution ───────────────────────────────────────────────────
    resolution_summary = fields.Html(
        string='Resolution Summary',
        help="How the ticket was resolved.",
    )

    # ── Tags ─────────────────────────────────────────────────────────
    tag_ids = fields.Many2many(
        'project.tags', 'qa_ticket_tag_rel',
        'ticket_id', 'tag_id', string='Tags',
    )

    # ══════════════════════════════════════════════════════════════════
    #  COMPUTES
    # ══════════════════════════════════════════════════════════════════

    @api.depends('ticket_id', 'name')
    def _compute_display_name(self):
        for ticket in self:
            if ticket.ticket_id and ticket.ticket_id != 'New':
                ticket.display_name = f"[{ticket.ticket_id}] {ticket.name or ''}"
            else:
                ticket.display_name = ticket.name or ''

    @api.depends('bug_id')
    def _compute_is_escalated(self):
        for ticket in self:
            ticket.is_escalated = bool(ticket.bug_id)

    @api.depends('date_submitted', 'date_closed', 'state')
    def _compute_days_open(self):
        now = fields.Datetime.now()
        for ticket in self:
            if ticket.date_submitted:
                end = ticket.date_closed or now
                ticket.days_open = (end - ticket.date_submitted).days
            else:
                ticket.days_open = 0

    # ══════════════════════════════════════════════════════════════════
    #  CRUD
    # ══════════════════════════════════════════════════════════════════

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('ticket_id', 'New') == 'New':
                vals['ticket_id'] = self.env['ir.sequence'].next_by_code('qa.ticket') or 'New'
        records = super().create(vals_list)
        # Send auto-reply to submitter
        template = self.env.ref('qa_bug_tracker.mail_template_ticket_received', raise_if_not_found=False)
        if template:
            for record in records:
                template.send_mail(record.id, force_send=False)
        return records

    def write(self, vals):
        if 'assigned_to_id' in vals and vals['assigned_to_id'] and not self.date_assigned:
            vals['date_assigned'] = fields.Datetime.now()
        if 'state' in vals:
            if vals['state'] == 'resolved' and not self.date_resolved:
                vals['date_resolved'] = fields.Datetime.now()
            elif vals['state'] == 'closed':
                vals['date_closed'] = fields.Datetime.now()
        return super().write(vals)

    def copy(self, default=None):
        default = dict(default or {}, ticket_id='New', state='new',
                       date_submitted=fields.Datetime.now(),
                       date_assigned=False, date_resolved=False,
                       date_closed=False, bug_id=False)
        return super().copy(default)

    # ══════════════════════════════════════════════════════════════════
    #  PORTAL ACCESS
    # ══════════════════════════════════════════════════════════════════

    def _compute_access_url(self):
        super()._compute_access_url()
        for ticket in self:
            ticket.access_url = f'/my/tickets/{ticket.id}'

    # ══════════════════════════════════════════════════════════════════
    #  ACTIONS
    # ══════════════════════════════════════════════════════════════════

    def action_assign(self):
        """Assign ticket and move to In Progress."""
        self.write({
            'state': 'in_progress',
            'assigned_to_id': self.env.user.id if not self.assigned_to_id else self.assigned_to_id.id,
        })

    def action_waiting_info(self):
        """Set status to waiting for information from submitter."""
        self.write({'state': 'waiting'})

    def action_resolve(self):
        """Mark ticket as resolved."""
        self.write({'state': 'resolved'})
        # Notify submitter
        template = self.env.ref('qa_bug_tracker.mail_template_ticket_resolved', raise_if_not_found=False)
        if template:
            for record in self:
                template.send_mail(record.id, force_send=False)

    def action_close(self):
        """Close the ticket."""
        self.write({'state': 'closed'})

    def action_reopen(self):
        """Reopen a closed/resolved ticket."""
        self.write({
            'state': 'in_progress',
            'date_resolved': False,
            'date_closed': False,
        })

    def action_escalate_to_bug(self):
        """Convert ticket to a bug report."""
        self.ensure_one()
        if self.bug_id:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Bug Report'),
                'res_model': 'qa.bug.report',
                'view_mode': 'form',
                'res_id': self.bug_id.id,
            }
        return {
            'type': 'ir.actions.act_window',
            'name': _('Create Bug from Ticket'),
            'res_model': 'qa.bug.report',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_project_id': self.project_id.id if self.project_id else False,
                'default_name': self.name,
                'default_description': self.description,
                'default_bug_type': 'functional' if self.category == 'bug' else 'other',
                'default_classification': 'new_bug',
                'default_ticket_source_id': self.id,
            },
        }

    def action_link_bug(self, bug_id):
        """Link an existing bug to this ticket after creation."""
        self.write({
            'bug_id': bug_id,
            'state': 'escalated',
        })
