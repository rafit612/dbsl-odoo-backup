# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

BUG_SEVERITY = [
    ('blocker', 'Blocker'), ('critical', 'Critical'), ('major', 'Major'),
    ('minor', 'Minor'), ('trivial', 'Trivial'),
]
BUG_PRIORITY = [('0', 'Low'), ('1', 'Medium'), ('2', 'High'), ('3', 'Urgent')]
BUG_TYPE = [
    ('functional', 'Functional'), ('ui_ux', 'UI/UX'), ('performance', 'Performance'),
    ('security', 'Security'), ('regression', 'Regression'), ('integration', 'Integration'),
    ('data', 'Data / Database'), ('compatibility', 'Compatibility'),
    ('crash', 'Crash / Hang'), ('other', 'Other'),
]
BUG_CLASSIFICATION = [
    ('new_bug', 'New Bug'), ('regression', 'Regression'),
    ('enhancement', 'Enhancement'), ('feature_request', 'Feature Request'),
]
BUG_RESOLUTION = [
    ('fixed', 'Fixed'), ('wont_fix', "Won't Fix"), ('duplicate', 'Duplicate'),
    ('cannot_reproduce', 'Cannot Reproduce'), ('by_design', 'By Design'),
    ('deferred', 'Deferred'), ('invalid', 'Invalid'),
]
REPRODUCIBILITY = [
    ('always', 'Always'), ('sometimes', 'Sometimes'), ('rarely', 'Rarely'),
    ('unable', 'Unable to Reproduce'), ('not_tried', 'Not Tried'),
]
DETECTION_PHASE = [
    ('requirement', 'Requirement Review'),
    ('design', 'Design'),
    ('development', 'Development'),
    ('testing', 'Testing / QA'),
    ('uat', 'UAT'),
    ('production', 'Production / Live'),
]
RETEST_RESULT = [
    ('pending', 'Pending'),
    ('pass', 'Pass'),
    ('fail', 'Fail — Still Broken'),
]
ISSUE_NATURE = [
    ('software', 'Software Defect'),
    ('process', 'Process Issue'),
    ('product', 'Product / Physical Defect'),
    ('service', 'Service Issue'),
    ('ui', 'UI / Design Issue'),
    ('data', 'Data Issue'),
    ('other', 'Other'),
]


class QaBugReport(models.Model):
    _name = 'qa.bug.report'
    _description = 'QA Bug / Issue Report'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'portal.mixin']
    _order = 'priority desc, severity_sequence asc, create_date desc, id desc'
    _mail_post_access = 'read'
    _rec_name = 'display_name'

    # ── Identity ─────────────────────────────────────────────────────────
    bug_id = fields.Char(string='Bug ID', readonly=True, copy=False, default='New', index=True)
    name = fields.Char(string='Issue Title', required=True, tracking=True, index='trigram')
    display_name = fields.Char(compute='_compute_display_name', store=True)
    active = fields.Boolean(default=True)
    color = fields.Integer(string='Color Index')
    description = fields.Html(string='Description', sanitize_attributes=False)

    # ── Classification ───────────────────────────────────────────────────
    issue_nature = fields.Selection(
        ISSUE_NATURE, string='Issue Nature', default='software', tracking=True,
        help="Nature of the issue — software, process, product, service, etc.",
    )
    bug_type = fields.Selection(BUG_TYPE, string='Bug Type', default='functional', required=True, tracking=True)
    severity = fields.Selection(BUG_SEVERITY, string='Severity', default='minor', required=True, tracking=True)
    severity_sequence = fields.Integer(compute='_compute_severity_sequence', store=True)
    priority = fields.Selection(BUG_PRIORITY, string='Priority', default='1', tracking=True)
    classification = fields.Selection(BUG_CLASSIFICATION, string='Classification', default='new_bug', tracking=True)

    # ── Navigation / Location ─────────────────────────────────────────────
    navigation_path = fields.Char(
        string='Navigation Path',
        help="Where in the application/process the issue was found.\n"
             "e.g.  Settings → Account → Password\n"
             "      Master Data → Items → Edit\n"
             "      Dashboard → Registration → OTP",
        tracking=True,
    )

    # ── Relationships ────────────────────────────────────────────────────
    project_id = fields.Many2one('project.project', string='Project', required=True, tracking=True, index=True)
    task_id = fields.Many2one('project.task', string='Related Task', tracking=True, domain="[('project_id', '=', project_id)]")
    test_run_id = fields.Many2one('qa.test.run', string='Test Run / Sprint', tracking=True,
                                  domain="[('project_id', '=', project_id)]")
    company_id = fields.Many2one('res.company', related='project_id.company_id', store=True, readonly=True)

    # ── People ───────────────────────────────────────────────────────────
    reporter_id = fields.Many2one('res.users', string='Reported By', default=lambda self: self.env.user, required=True, tracking=True)
    assignee_id = fields.Many2one('res.users', string='Assigned To', tracking=True, domain="[('share', '=', False)]")
    reviewer_id = fields.Many2one('res.users', string='QA Reviewer', tracking=True, domain="[('share', '=', False)]")
    responsible_qa_id = fields.Many2one(
        'res.users', string='Responsible QA',
        tracking=True, domain="[('share', '=', False)]",
        help="The QA engineer responsible for verifying this bug is fixed.",
    )

    # ── Stage & Status ───────────────────────────────────────────────────
    stage_id = fields.Many2one(
        'qa.bug.stage', string='Stage', tracking=True, index=True,
        default=lambda self: self.env['qa.bug.stage']._get_default_stage_id(),
        group_expand='_read_group_stage_ids', copy=False,
    )
    is_closed = fields.Boolean(related='stage_id.is_closed', store=True, readonly=True)
    kanban_state = fields.Selection([
        ('normal', 'In Progress'), ('done', 'Ready'), ('blocked', 'Blocked'),
    ], string='Kanban State', default='normal', tracking=True, copy=False)
    resolution = fields.Selection(BUG_RESOLUTION, string='Resolution', tracking=True)
    resolution_notes = fields.Html(string='Resolution Notes')

    # ── Re-Test ──────────────────────────────────────────────────────────
    retest_required = fields.Boolean(
        string='Re-Test Required', default=False, tracking=True,
        help="Check after a fix is deployed to flag this for re-testing.",
    )
    retest_result = fields.Selection(
        RETEST_RESULT, string='Re-Test Result', tracking=True,
        help="Result of the re-test after the fix was applied.",
    )
    date_retest = fields.Datetime(string='Re-Test Date', readonly=True, copy=False)
    retest_notes = fields.Text(string='Re-Test Notes')

    # ── Version & Sprint Tracking ─────────────────────────────────────────
    sprint_name = fields.Char(
        string='Sprint / Release',
        help="Sprint or release name e.g. Sprint-5, v1.2.0, Q2-Release",
        tracking=True,
    )
    found_in_version = fields.Char(
        string='Found in Version',
        help="Application version where this bug was first detected.",
    )
    fixed_in_version = fields.Char(
        string='Fixed in Version',
        help="Application version where this bug was resolved.",
    )
    detection_phase = fields.Selection(
        DETECTION_PHASE, string='Detection Phase', default='testing',
        tracking=True,
        help="SDLC phase when this issue was detected. Used to calculate defect leakage rate.",
    )

    # ── Environment ──────────────────────────────────────────────────────
    environment_id = fields.Many2one('qa.environment', string='Environment', tracking=True)
    os_info = fields.Char(string='Operating System', placeholder="e.g. Windows 11, Ubuntu 22.04, iOS 17")
    browser_info = fields.Char(string='Browser / App', placeholder="e.g. Chrome 120, Safari 17, Mobile App")
    device_info = fields.Selection([
        ('desktop', 'Desktop'), ('laptop', 'Laptop'), ('tablet', 'Tablet'), ('mobile', 'Mobile'),
    ], string='Device Type', default='desktop')
    device_model = fields.Char(
        string='Device Model',
        help="Specific device model where bug was reproduced.",
    )
    app_version = fields.Char(string='Application Version')
    module_name = fields.Char(string='Module / Area')
    url = fields.Char(string='URL / Screen')

    # ── Reproduction ─────────────────────────────────────────────────────
    steps_to_reproduce = fields.Html(string='Steps to Reproduce')
    expected_result = fields.Text(string='Expected Result')
    actual_result = fields.Text(string='Actual Result')
    is_reproducible = fields.Selection(REPRODUCIBILITY, string='Reproducibility', default='always')
    frequency = fields.Char(string='Frequency', placeholder="e.g. 3 out of 5 tries")

    # ── Visual Proof ─────────────────────────────────────────────────────
    screenshot_ids = fields.Many2many('ir.attachment', 'qa_bug_screenshot_rel', 'bug_id', 'attachment_id', string='Screenshots / Evidence')
    video_url = fields.Char(string='Video Recording URL')

    # ── Dates ────────────────────────────────────────────────────────────
    date_reported = fields.Datetime(string='Date Reported', default=fields.Datetime.now, readonly=True, copy=False)
    date_assigned = fields.Datetime(string='Date Assigned', readonly=True, copy=False)
    date_fixed = fields.Datetime(string='Date Fixed', readonly=True, copy=False)
    date_verified = fields.Datetime(string='Date Verified', readonly=True, copy=False)
    date_closed = fields.Datetime(string='Date Closed', readonly=True, copy=False)

    # ── Computed Metrics ─────────────────────────────────────────────────
    days_open = fields.Integer(compute='_compute_days_open', store=True)
    hours_to_fix = fields.Float(compute='_compute_hours_to_fix', store=True)

    # ── Related Bugs ─────────────────────────────────────────────────────
    duplicate_of_id = fields.Many2one('qa.bug.report', string='Duplicate Of', tracking=True)
    related_bug_ids = fields.Many2many('qa.bug.report', 'qa_bug_related_rel', 'bug_id', 'related_bug_id', string='Related Bugs')
    tag_ids = fields.Many2many('project.tags', 'qa_bug_tag_rel', 'bug_id', 'tag_id', string='Tags')

    # ══════════════════════════════════════════════════════════════════════
    #  COMPUTES
    # ══════════════════════════════════════════════════════════════════════

    @api.depends('bug_id', 'name')
    def _compute_display_name(self):
        for bug in self:
            if bug.bug_id and bug.bug_id != 'New':
                bug.display_name = f"[{bug.bug_id}] {bug.name or ''}"
            else:
                bug.display_name = bug.name or ''

    @api.depends('severity')
    def _compute_severity_sequence(self):
        order = {'blocker': 1, 'critical': 2, 'major': 3, 'minor': 4, 'trivial': 5}
        for bug in self:
            bug.severity_sequence = order.get(bug.severity, 99)

    @api.depends('date_reported', 'date_closed', 'is_closed')
    def _compute_days_open(self):
        now = fields.Datetime.now()
        for bug in self:
            if bug.date_reported:
                bug.days_open = ((bug.date_closed or now) - bug.date_reported).days
            else:
                bug.days_open = 0

    @api.depends('date_assigned', 'date_fixed')
    def _compute_hours_to_fix(self):
        for bug in self:
            if bug.date_assigned and bug.date_fixed:
                bug.hours_to_fix = (bug.date_fixed - bug.date_assigned).total_seconds() / 3600.0
            else:
                bug.hours_to_fix = 0.0

    # ══════════════════════════════════════════════════════════════════════
    #  ONCHANGE & CONSTRAINS
    # ══════════════════════════════════════════════════════════════════════

    @api.onchange('environment_id')
    def _onchange_environment_id(self):
        if self.environment_id:
            env = self.environment_id
            if env.os and not self.os_info:
                self.os_info = env.os
            if env.browser and not self.browser_info:
                self.browser_info = env.browser
            if env.device_type and not self.device_info:
                self.device_info = env.device_type
            if env.odoo_version and not self.app_version:
                self.app_version = env.odoo_version

    @api.onchange('project_id')
    def _onchange_project_id(self):
        if self.task_id and self.task_id.project_id != self.project_id:
            self.task_id = False

    @api.constrains('duplicate_of_id')
    def _check_duplicate_not_self(self):
        for bug in self:
            if bug.duplicate_of_id and bug.duplicate_of_id == bug:
                raise ValidationError(_("A bug cannot be a duplicate of itself."))

    # ══════════════════════════════════════════════════════════════════════
    #  CRUD
    # ══════════════════════════════════════════════════════════════════════

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('bug_id', 'New') == 'New':
                vals['bug_id'] = self.env['ir.sequence'].next_by_code('qa.bug.report') or 'New'
        return super().create(vals_list)

    def write(self, vals):
        if 'assignee_id' in vals and vals['assignee_id'] and not self.date_assigned:
            vals['date_assigned'] = fields.Datetime.now()
        if 'stage_id' in vals:
            new_stage = self.env['qa.bug.stage'].browse(vals['stage_id'])
            if new_stage.is_closed:
                vals['date_closed'] = fields.Datetime.now()
        return super().write(vals)

    def copy(self, default=None):
        default = dict(default or {}, bug_id='New', date_reported=fields.Datetime.now(),
                       date_assigned=False, date_fixed=False, date_verified=False,
                       date_closed=False, resolution=False, resolution_notes=False,
                       retest_required=False, retest_result=False, date_retest=False)
        return super().copy(default)

    @api.model
    def _read_group_stage_ids(self, stages, domain):
        return self.env['qa.bug.stage'].search([], order='sequence, id')

    # ══════════════════════════════════════════════════════════════════════
    #  ACTIONS
    # ══════════════════════════════════════════════════════════════════════

    def action_confirm(self):
        stage = self.env['qa.bug.stage'].search([('name', 'ilike', 'Confirmed')], limit=1)
        if stage:
            self.write({'stage_id': stage.id})

    def action_start_fix(self):
        stage = self.env['qa.bug.stage'].search([('name', 'ilike', 'In Progress')], limit=1)
        if stage:
            self.write({'stage_id': stage.id})

    def action_mark_fixed(self):
        stage = self.env['qa.bug.stage'].search([('name', 'ilike', 'Fixed')], limit=1)
        if stage:
            self.write({'stage_id': stage.id, 'date_fixed': fields.Datetime.now(),
                        'retest_required': True, 'retest_result': 'pending'})

    def action_send_for_retest(self):
        """Mark bug as requiring re-test after a fix."""
        stage = self.env['qa.bug.stage'].search([('name', 'ilike', 'Re-Test')], limit=1)
        if not stage:
            stage = self.env['qa.bug.stage'].search([('name', 'ilike', 'In Review')], limit=1)
        if stage:
            self.write({'stage_id': stage.id, 'retest_required': True, 'retest_result': 'pending'})

    def action_retest_pass(self):
        """QA confirms re-test passed — move to Verified."""
        self.write({'retest_result': 'pass', 'date_retest': fields.Datetime.now()})
        self.action_verify()

    def action_retest_fail(self):
        """QA confirms re-test failed — move back to In Progress."""
        self.write({'retest_result': 'fail', 'date_retest': fields.Datetime.now()})
        self.action_start_fix()

    def action_verify(self):
        stage = self.env['qa.bug.stage'].search([('name', 'ilike', 'Verified')], limit=1)
        if stage:
            self.write({'stage_id': stage.id, 'date_verified': fields.Datetime.now()})

    def action_close(self):
        stage = self.env['qa.bug.stage'].search([('is_closed', '=', True)], limit=1)
        if stage:
            self.write({'stage_id': stage.id, 'date_closed': fields.Datetime.now()})

    def action_reopen(self):
        stage = self.env['qa.bug.stage'].search([('name', 'ilike', 'Reopened')], limit=1)
        if not stage:
            stage = self.env['qa.bug.stage'].search([('name', 'ilike', 'Confirmed')], limit=1)
        if stage:
            self.write({'stage_id': stage.id, 'date_closed': False, 'date_verified': False,
                        'date_fixed': False, 'resolution': False, 'resolution_notes': False,
                        'retest_required': False, 'retest_result': False})

    def action_reject(self):
        stage = self.env['qa.bug.stage'].search([('name', 'ilike', 'Rejected')], limit=1)
        if stage:
            self.write({'stage_id': stage.id})

    def action_view_duplicate(self):
        self.ensure_one()
        if not self.duplicate_of_id:
            return
        return {
            'type': 'ir.actions.act_window',
            'name': _('Duplicate Of'),
            'res_model': 'qa.bug.report',
            'view_mode': 'form',
            'res_id': self.duplicate_of_id.id,
        }

    def action_print_bug_report(self):
        return self.env.ref('qa_bug_tracker_v18.action_report_qa_bug').report_action(self)

    def action_print_bug_list_report(self):
        return self.env.ref('qa_bug_tracker_v18.action_report_qa_bug_list').report_action(self)
