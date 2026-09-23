# -*- coding: utf-8 -*-
###############################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited <https://www.dotbdsolutions.com>
#    Author: Rafiur Rahman Rafit
#    License: OPL-1
#
###############################################################################
from datetime import date, timedelta
from odoo import api, fields, models, _
from odoo.exceptions import UserError, AccessError


class ProductProposal(models.Model):
    """Global Pharmaceutical Product Proposal — manages multi-workflow regulatory submissions."""

    _name = 'pharma.product.proposal'
    _description = 'Pharmaceutical Product Proposal'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'priority desc, proposal_date desc, name desc'

    # ── Identity ──────────────────────────────────────────────────────────
    name = fields.Char(
        string="Reference No", readonly=True, default='New', copy=False,
        tracking=True,
    )

    # ── Regulatory Workflow ───────────────────────────────────────────────
    workflow_id = fields.Many2one(
        'pharma.proposal.workflow', string='Regulatory Pathway',
        required=True, tracking=True, ondelete='restrict',
        domain="[('company_id', 'in', [company_id, False])]",
        help="Select the specific country regulatory pathway",
    )
    stage_id = fields.Many2one(
        'pharma.proposal.stage', string='Current Stage',
        group_expand='_read_group_stage_ids', tracking=True, index=True,
        domain="[('workflow_id', '=', workflow_id)]", copy=False,
    )
    is_approved = fields.Boolean(related='stage_id.is_approved', store=True)
    is_cancelled = fields.Boolean(related='stage_id.is_cancelled', store=True)
    current_ectd_module = fields.Selection(
        related='stage_id.ectd_module', string="Required eCTD Module", store=True,
    )

    # Workflow progress percentage for the visual progress bar
    progress_pct = fields.Float(
        string='Progress (%)', compute='_compute_progress_pct', store=True,
        help="Percentage of workflow stages completed",
    )

    # ── Priority & SLA ────────────────────────────────────────────────────
    priority = fields.Selection([
        ('0', 'Normal'),
        ('1', 'Important'),
        ('2', 'Urgent'),
        ('3', 'Critical'),
    ], string='Priority', default='0', tracking=True, index=True)

    sla_days = fields.Integer(
        string='SLA Days', compute='_compute_sla_info', store=True,
        help="Days remaining until deadline (negative = overdue)",
    )
    sla_status = fields.Selection([
        ('on_track', 'On Track'),
        ('warning', 'Warning'),
        ('critical', 'Critical'),
        ('overdue', 'Overdue'),
        ('completed', 'Completed'),
    ], string='SLA Status', compute='_compute_sla_info', store=True)

    color = fields.Integer(string='Kanban Color', compute='_compute_kanban_color')

    # ── People ────────────────────────────────────────────────────────────
    employee_id = fields.Many2one(
        'hr.employee', string='Proposer', required=True, tracking=True,
    )
    dept_id = fields.Many2one(
        'hr.department', string='Department',
        related='employee_id.department_id', store=True,
    )
    user_id = fields.Many2one(
        'res.users', string='Responsible', required=True, tracking=True,
        default=lambda self: self.env.user,
    )
    approver_id = fields.Many2one(
        'res.users', string='Current Approver',
        compute='_compute_current_approver', store=True,
        help="User responsible for approving the current stage",
    )

    # ── Dates ─────────────────────────────────────────────────────────────
    proposal_date = fields.Date(
        string="Proposal Date", default=fields.Date.context_today, tracking=True,
    )
    proposal_deadline = fields.Date(string="Submission Deadline", tracking=True)
    submission_date = fields.Date(
        string="Actual Submission Date", tracking=True,
        help="Date the dossier was actually submitted to the regulatory authority",
    )
    expected_approval_date = fields.Date(
        string="Expected Approval Date",
        help="Estimated date of regulatory approval based on standard timeline",
    )

    # ── Multi-Company / Multi-Currency ────────────────────────────────────
    company_id = fields.Many2one(
        'res.company', string='Company',
        required=True, default=lambda self: self.env.company,
        tracking=True, index=True,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='company_id.currency_id', readonly=True, store=True,
    )

    # ── Budget / Financial ────────────────────────────────────────────────
    regulatory_fee = fields.Monetary(
        string='Regulatory Fee', currency_field='currency_id',
        help="Fee charged by the regulatory authority for submission",
    )
    development_cost = fields.Monetary(
        string='Development Cost', currency_field='currency_id',
    )
    total_investment = fields.Monetary(
        string='Total Investment', currency_field='currency_id',
        compute='_compute_total_investment', store=True,
    )

    # ── Product Content ───────────────────────────────────────────────────
    proposal_order_ids = fields.One2many(
        'proposal.order', 'proposal_product_id', string='Product Lines', required=True,
    )
    supporting_documents = fields.Many2many(
        'ir.attachment', string='eCTD / Supporting Documents',
        help="Upload eCTD dossier files, clinical study reports, and supporting documents",
    )
    executive_summary = fields.Text(string='Executive Summary')
    proposal_description = fields.Text(string='Product Description')
    market_analysis = fields.Text(string='Market Analysis')
    competitive_landscape = fields.Text(string='Competitive Landscape')
    target_market = fields.Text(string='Target Market')
    marketing_strategy = fields.Text(string='Marketing Strategy')
    pricing_strategy = fields.Text(string='Pricing Strategy')
    budget_projections = fields.Text(string='Financial Projections')

    # ── Approval History ──────────────────────────────────────────────────
    approval_history_ids = fields.One2many(
        'pharma.proposal.approval.history', 'proposal_id',
        string='Approval Log', readonly=True,
    )

    # ── Computed Fields ───────────────────────────────────────────────────

    @api.depends('proposal_deadline', 'is_approved', 'is_cancelled')
    def _compute_sla_info(self):
        today = date.today()
        for rec in self:
            if rec.is_approved:
                rec.sla_status = 'completed'
                rec.sla_days = 0
            elif not rec.proposal_deadline:
                rec.sla_status = 'on_track'
                rec.sla_days = 0
            else:
                delta = (rec.proposal_deadline - today).days
                rec.sla_days = delta
                if delta < 0:
                    rec.sla_status = 'overdue'
                elif delta <= 7:
                    rec.sla_status = 'critical'
                elif delta <= 14:
                    rec.sla_status = 'warning'
                else:
                    rec.sla_status = 'on_track'

    @api.depends('stage_id')
    def _compute_current_approver(self):
        for rec in self:
            rec.approver_id = rec.stage_id.approver_id or False

    @api.depends('regulatory_fee', 'development_cost')
    def _compute_total_investment(self):
        for rec in self:
            rec.total_investment = (rec.regulatory_fee or 0.0) + (rec.development_cost or 0.0)

    @api.depends('priority', 'sla_status')
    def _compute_kanban_color(self):
        """Kanban card color: 0=grey, 1=green, 2=yellow, 3=orange, 4=red"""
        color_map = {
            'overdue': 1,     # red
            'critical': 2,    # orange
            'warning': 3,     # yellow
            'on_track': 0,    # grey/default
            'completed': 10,  # green
        }
        for rec in self:
            rec.color = color_map.get(rec.sla_status, 0)

    @api.depends('stage_id', 'workflow_id')
    def _compute_progress_pct(self):
        """Compute 0–100% progress through the workflow based on stage sequence rank."""
        for rec in self:
            if not rec.workflow_id or not rec.stage_id:
                rec.progress_pct = 0.0
                continue
            if rec.is_approved:
                rec.progress_pct = 100.0
                continue
            all_stages = self.env['pharma.proposal.stage'].search([
                ('workflow_id', '=', rec.workflow_id.id),
            ], order='sequence asc')
            total = len(all_stages)
            if total == 0:
                rec.progress_pct = 0.0
                continue
            stage_ids = all_stages.ids
            current_idx = stage_ids.index(rec.stage_id.id) + 1 if rec.stage_id.id in stage_ids else 0
            rec.progress_pct = round((current_idx / total) * 100, 1)

    # ── ORM Overrides ─────────────────────────────────────────────────────

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # Auto-assign sequence per company
            if vals.get('name', 'New') == 'New':
                company_id = vals.get('company_id', self.env.company.id)
                vals['name'] = self.env['ir.sequence'].with_context(
                    force_company=company_id
                ).next_by_code('pharma.product.proposal') or 'New'
            # Assign first stage automatically
            if vals.get('workflow_id') and not vals.get('stage_id'):
                start_stage = self.env['pharma.proposal.stage'].search([
                    ('workflow_id', '=', vals['workflow_id']),
                ], order='sequence asc', limit=1)
                if start_stage:
                    vals['stage_id'] = start_stage.id
        return super().create(vals_list)

    @api.model
    def _read_group_stage_ids(self, stages, domain):
        """Show all relevant stages in Kanban view (Odoo 18 signature)."""
        search_domain = [('id', 'in', stages.ids)]
        if self.env.context.get('default_workflow_id'):
            search_domain = ['|', ('workflow_id', '=', self.env.context['default_workflow_id'])] + search_domain
        return stages.search(search_domain, order=stages._order)

    def write(self, vals):
        """Enforce per-workflow user access security."""
        if 'stage_id' not in vals and not (
            self.env.user.has_group('dbsl_pharma_product_proposal.group_pharma_admin') or
            self.env.user.has_group('dbsl_pharma_product_proposal.group_pharma_manager')
        ):
            for record in self:
                access = self.env['pharma.workflow.user.access'].search([
                    ('workflow_id', '=', record.workflow_id.id),
                    ('user_id', '=', self.env.user.id),
                ], limit=1)
                if not access or access.access_level == 'view_only':
                    raise AccessError(
                        _("You only have 'View Only' access to the '%s' workflow. Contact an Admin.")
                        % record.workflow_id.name
                    )
        return super().write(vals)

    # ── Stage Transition Actions ──────────────────────────────────────────

    def _check_stage_approver(self):
        """Raise error if current user is not authorized to approve this stage."""
        self.ensure_one()
        if self.env.user.has_group('dbsl_pharma_product_proposal.group_pharma_admin'):
            return  # Admins bypass approval checks
        if self.stage_id.approver_id and self.stage_id.approver_id != self.env.user:
            raise AccessError(
                _("Only %s can approve stage '%s'. Please contact them to proceed.")
                % (self.stage_id.approver_id.name, self.stage_id.name)
            )
        # Also check workflow-level access
        access = self.env['pharma.workflow.user.access'].search([
            ('workflow_id', '=', self.workflow_id.id),
            ('user_id', '=', self.env.user.id),
        ], limit=1)
        if access and access.access_level == 'view_only':
            raise AccessError(
                _("Your access level for this workflow is 'View Only'. You cannot approve stages.")
            )

    def action_next_stage(self):
        """Advance to the next stage in the workflow sequence."""
        self.ensure_one()
        self._check_stage_approver()
        current_seq = self.stage_id.sequence or 0
        next_stage = self.env['pharma.proposal.stage'].search([
            ('workflow_id', '=', self.workflow_id.id),
            ('sequence', '>', current_seq),
        ], order='sequence asc', limit=1)
        if not next_stage:
            raise UserError(_("This proposal is already at the final stage."))

        # Create audit history entry
        self.env['pharma.proposal.approval.history'].create({
            'proposal_id': self.id,
            'from_stage_id': self.stage_id.id,
            'to_stage_id': next_stage.id,
            'action_type': 'advance',
            'note': _("Advanced from '%s' to '%s'") % (self.stage_id.name, next_stage.name),
        })
        self.stage_id = next_stage

        # Send email notification
        template = self.env.ref(
            'dbsl_pharma_product_proposal.mail_template_stage_advanced',
            raise_if_not_found=False,
        )
        if template:
            if next_stage.is_approved:
                # Send the special "Approved" template instead
                approved_tpl = self.env.ref(
                    'dbsl_pharma_product_proposal.mail_template_proposal_approved',
                    raise_if_not_found=False,
                )
                if approved_tpl:
                    approved_tpl.send_mail(self.id, force_send=True)
            else:
                template.send_mail(self.id, force_send=True)

    def action_previous_stage(self):
        """Reject / send back to the previous stage."""
        self.ensure_one()
        self._check_stage_approver()
        current_seq = self.stage_id.sequence or 0
        prev_stage = self.env['pharma.proposal.stage'].search([
            ('workflow_id', '=', self.workflow_id.id),
            ('sequence', '<', current_seq),
        ], order='sequence desc', limit=1)
        if not prev_stage:
            raise UserError(_("This proposal is already at the first stage."))

        # Create audit history entry
        self.env['pharma.proposal.approval.history'].create({
            'proposal_id': self.id,
            'from_stage_id': self.stage_id.id,
            'to_stage_id': prev_stage.id,
            'action_type': 'reject',
            'note': _("Sent back from '%s' to '%s'") % (self.stage_id.name, prev_stage.name),
        })
        self.stage_id = prev_stage

        # Send rejection email
        template = self.env.ref(
            'dbsl_pharma_product_proposal.mail_template_stage_rejected',
            raise_if_not_found=False,
        )
        if template:
            template.send_mail(self.id, force_send=True)

    def action_cancel(self):
        """Cancel the proposal by moving to a cancelled stage (if exists)."""
        self.ensure_one()
        self._check_stage_approver()
        cancelled_stage = self.env['pharma.proposal.stage'].search([
            ('workflow_id', '=', self.workflow_id.id),
            ('is_cancelled', '=', True),
        ], limit=1)
        if cancelled_stage:
            self.env['pharma.proposal.approval.history'].create({
                'proposal_id': self.id,
                'from_stage_id': self.stage_id.id,
                'to_stage_id': cancelled_stage.id,
                'action_type': 'cancel',
            })
            self.stage_id = cancelled_stage
        else:
            raise UserError(_("No cancelled stage found for the '%s' workflow.") % self.workflow_id.name)

    def action_reset_to_start(self):
        """Reset proposal back to the first stage (Admin only)."""
        self.ensure_one()
        if not self.env.user.has_group('dbsl_pharma_product_proposal.group_pharma_admin'):
            raise AccessError(_("Only Administrators can reset a proposal to the start."))
        first_stage = self.env['pharma.proposal.stage'].search([
            ('workflow_id', '=', self.workflow_id.id),
        ], order='sequence asc', limit=1)
        if first_stage and first_stage != self.stage_id:
            self.env['pharma.proposal.approval.history'].create({
                'proposal_id': self.id,
                'from_stage_id': self.stage_id.id,
                'to_stage_id': first_stage.id,
                'action_type': 'reset',
            })
            self.stage_id = first_stage

    def action_print_report(self):
        """Print the regulatory proposal PDF report."""
        return self.env.ref(
            'dbsl_pharma_product_proposal.action_report_purchase_requisition'
        ).report_action(self)

    # ── Scheduled Actions / Cron ──────────────────────────────────────────

    @api.model
    def _cron_check_sla_deadlines(self):
        """Daily cron: send SLA overdue alerts for proposals past their deadline."""
        overdue = self.search([
            ('is_approved', '=', False),
            ('proposal_deadline', '<', date.today().strftime('%Y-%m-%d')),
            ('sla_status', '=', 'overdue'),
        ])
        template = self.env.ref(
            'dbsl_pharma_product_proposal.mail_template_sla_overdue',
            raise_if_not_found=False,
        )
        if template:
            for proposal in overdue:
                try:
                    template.send_mail(proposal.id, force_send=False)
                except Exception:
                    pass  # Don't let one failure block others
