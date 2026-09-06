# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

TEST_TYPE = [
    ('functional', 'Functional'),
    ('regression', 'Regression'),
    ('smoke', 'Smoke'),
    ('integration', 'Integration'),
    ('uat', 'UAT (User Acceptance)'),
    ('performance', 'Performance'),
    ('security', 'Security'),
    ('usability', 'Usability'),
    ('compatibility', 'Compatibility'),
    ('api', 'API / Backend'),
]

TEST_PRIORITY = [
    ('0', 'Low'),
    ('1', 'Medium'),
    ('2', 'High'),
    ('3', 'Critical'),
]

TEST_STATUS = [
    ('draft', 'Draft'),
    ('active', 'Active'),
    ('review', 'Under Review'),
    ('deprecated', 'Deprecated'),
]


class QaTestCase(models.Model):
    _name = 'qa.test.case'
    _description = 'QA Test Case'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'priority desc, sequence, id desc'
    _rec_name = 'display_name'

    # ── Identity ─────────────────────────────────────────────────────
    test_id = fields.Char(
        string='Test Case ID', readonly=True, copy=False,
        default='New', index=True,
    )
    name = fields.Char(
        string='Test Case Title', required=True, tracking=True, index='trigram',
    )
    display_name = fields.Char(compute='_compute_display_name', store=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(string='Sequence', default=10)
    color = fields.Integer(string='Color Index')

    # ── Classification ───────────────────────────────────────────────
    test_type = fields.Selection(
        TEST_TYPE, string='Test Type', default='functional',
        required=True, tracking=True,
    )
    priority = fields.Selection(
        TEST_PRIORITY, string='Priority', default='1', tracking=True,
    )
    status = fields.Selection(
        TEST_STATUS, string='Status', default='draft',
        required=True, tracking=True,
    )

    # ── Relationships ────────────────────────────────────────────────
    project_id = fields.Many2one(
        'project.project', string='Project', required=True,
        tracking=True, index=True,
    )
    task_id = fields.Many2one(
        'project.task', string='Related Task', tracking=True,
        domain="[('project_id', '=', project_id)]",
    )
    module_name = fields.Char(
        string='Module Under Test',
        help="e.g., sale, purchase, account",
    )
    company_id = fields.Many2one(
        'res.company', related='project_id.company_id',
        store=True, readonly=True,
    )

    # ── People ───────────────────────────────────────────────────────
    author_id = fields.Many2one(
        'res.users', string='Author',
        default=lambda self: self.env.user,
        required=True, tracking=True,
    )
    assigned_tester_ids = fields.Many2many(
        'res.users', 'qa_test_case_tester_rel', 'test_case_id', 'user_id',
        string='Assigned Testers',
        domain="[('share', '=', False)]",
    )

    # ── Test Content ─────────────────────────────────────────────────
    preconditions = fields.Html(
        string='Preconditions',
        help="Setup requirements before running this test case.",
    )
    test_steps = fields.Html(
        string='Test Steps',
        help="Step-by-step instructions for executing the test.",
    )
    test_data = fields.Html(
        string='Test Data',
        help="Sample data needed to run this test.",
    )
    expected_result = fields.Text(
        string='Expected Result',
        help="What the expected outcome should be.",
    )
    postconditions = fields.Text(
        string='Postconditions',
        help="Expected system state after test execution.",
    )

    # ── Attachments ──────────────────────────────────────────────────
    attachment_ids = fields.Many2many(
        'ir.attachment', 'qa_test_case_attachment_rel',
        'test_case_id', 'attachment_id',
        string='Attachments',
    )

    # ── Tags ─────────────────────────────────────────────────────────
    tag_ids = fields.Many2many(
        'project.tags', 'qa_test_case_tag_rel',
        'test_case_id', 'tag_id', string='Tags',
    )

    # ── Execution History ────────────────────────────────────────────
    execution_ids = fields.One2many(
        'qa.test.execution', 'test_case_id',
        string='Execution History',
    )
    execution_count = fields.Integer(
        string='Executions', compute='_compute_execution_stats',
    )
    pass_count = fields.Integer(
        string='Passes', compute='_compute_execution_stats',
    )
    fail_count = fields.Integer(
        string='Failures', compute='_compute_execution_stats',
    )
    last_result = fields.Selection([
        ('pass', 'Pass'), ('fail', 'Fail'), ('blocked', 'Blocked'),
        ('skipped', 'Skipped'), ('not_run', 'Not Run'),
    ], string='Last Result', compute='_compute_last_result', store=True)
    last_execution_date = fields.Datetime(
        string='Last Executed', compute='_compute_last_result', store=True,
    )
    pass_rate = fields.Float(
        string='Pass Rate (%)', compute='_compute_execution_stats',
    )

    # ── Bug Links ────────────────────────────────────────────────────
    bug_ids = fields.Many2many(
        'qa.bug.report', 'qa_test_case_bug_rel',
        'test_case_id', 'bug_id', string='Related Bugs',
    )
    bug_count = fields.Integer(
        string='Bug Count', compute='_compute_bug_count',
    )

    # ── Notes ────────────────────────────────────────────────────────
    notes = fields.Html(string='Additional Notes')

    # ══════════════════════════════════════════════════════════════════
    #  COMPUTES
    # ══════════════════════════════════════════════════════════════════

    @api.depends('test_id', 'name')
    def _compute_display_name(self):
        for tc in self:
            if tc.test_id and tc.test_id != 'New':
                tc.display_name = f"[{tc.test_id}] {tc.name or ''}"
            else:
                tc.display_name = tc.name or ''

    @api.depends('execution_ids', 'execution_ids.result')
    def _compute_execution_stats(self):
        for tc in self:
            executions = tc.execution_ids
            tc.execution_count = len(executions)
            tc.pass_count = len(executions.filtered(lambda e: e.result == 'pass'))
            tc.fail_count = len(executions.filtered(lambda e: e.result == 'fail'))
            tc.pass_rate = (tc.pass_count / tc.execution_count * 100) if tc.execution_count else 0.0

    @api.depends('execution_ids', 'execution_ids.result', 'execution_ids.date_executed')
    def _compute_last_result(self):
        for tc in self:
            last_exec = tc.execution_ids.sorted('date_executed', reverse=True)[:1]
            tc.last_result = last_exec.result if last_exec else 'not_run'
            tc.last_execution_date = last_exec.date_executed if last_exec else False

    @api.depends('bug_ids')
    def _compute_bug_count(self):
        for tc in self:
            tc.bug_count = len(tc.bug_ids)

    # ══════════════════════════════════════════════════════════════════
    #  ONCHANGE
    # ══════════════════════════════════════════════════════════════════

    @api.onchange('project_id')
    def _onchange_project_id(self):
        if self.task_id and self.task_id.project_id != self.project_id:
            self.task_id = False

    # ══════════════════════════════════════════════════════════════════
    #  CRUD
    # ══════════════════════════════════════════════════════════════════

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('test_id', 'New') == 'New':
                vals['test_id'] = self.env['ir.sequence'].next_by_code('qa.test.case') or 'New'
        return super().create(vals_list)

    def copy(self, default=None):
        default = dict(default or {}, test_id='New', status='draft')
        return super().copy(default)

    # ══════════════════════════════════════════════════════════════════
    #  ACTIONS
    # ══════════════════════════════════════════════════════════════════

    def action_activate(self):
        self.write({'status': 'active'})

    def action_deprecate(self):
        self.write({'status': 'deprecated'})

    def action_run_test(self):
        """Open wizard to record a new test execution."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Run Test: %s', self.name),
            'res_model': 'qa.test.execution',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_test_case_id': self.id,
                'default_executor_id': self.env.user.id,
                'default_date_executed': fields.Datetime.now(),
            },
        }

    def action_view_executions(self):
        """Open execution history for this test case."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Executions — %s', self.name),
            'res_model': 'qa.test.execution',
            'view_mode': 'list,form',
            'domain': [('test_case_id', '=', self.id)],
            'context': {'default_test_case_id': self.id},
        }

    def action_view_bugs(self):
        """Open bugs linked to this test case."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Bugs — %s', self.name),
            'res_model': 'qa.bug.report',
            'view_mode': 'list,kanban,form',
            'domain': [('id', 'in', self.bug_ids.ids)],
        }

    def action_create_bug_from_test(self):
        """Quick-create a bug report from a failed test."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Report Bug from Test'),
            'res_model': 'qa.bug.report',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_project_id': self.project_id.id,
                'default_task_id': self.task_id.id if self.task_id else False,
                'default_name': _('Bug from TC: %s', self.name),
                'default_bug_type': 'functional',
                'default_classification': 'new_bug',
            },
        }
