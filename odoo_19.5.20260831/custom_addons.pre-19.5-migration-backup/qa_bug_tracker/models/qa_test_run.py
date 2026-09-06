# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError

TEST_RUN_STATE = [
    ('draft', 'Draft'),
    ('in_progress', 'In Progress'),
    ('completed', 'Completed'),
    ('signed_off', 'Signed Off'),
    ('cancelled', 'Cancelled'),
]

METHODOLOGY = [
    ('agile', 'Agile'),
    ('scrum', 'Scrum'),
    ('kanban', 'Kanban'),
    ('waterfall', 'Waterfall'),
    ('devops', 'DevOps / CI-CD'),
    ('adhoc', 'Ad-hoc'),
]


class QaTestRun(models.Model):
    _name = 'qa.test.run'
    _description = 'QA Test Run'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_start desc, id desc'
    _rec_name = 'display_name'

    # ── Identity ─────────────────────────────────────────────────────
    run_id = fields.Char(
        string='Run ID', readonly=True, copy=False,
        default='New', index=True,
    )
    name = fields.Char(
        string='Test Run Name', required=True, tracking=True,
    )
    display_name = fields.Char(compute='_compute_display_name', store=True)
    active = fields.Boolean(default=True)

    # ── Context ───────────────────────────────────────────────────────
    project_id = fields.Many2one(
        'project.project', string='Project',
        required=True, tracking=True, index=True,
    )
    company_id = fields.Many2one(
        'res.company', related='project_id.company_id',
        store=True, readonly=True,
    )
    sprint_name = fields.Char(
        string='Sprint / Release',
        help="Sprint name or release label e.g. Sprint-5, v1.2.0, Q2-Release",
        tracking=True,
    )
    version = fields.Char(
        string='Build / Version',
        help="Application version or build number being tested in this run.",
        tracking=True,
    )
    methodology = fields.Selection(
        METHODOLOGY, string='Methodology', default='agile',
        tracking=True,
    )
    environment_id = fields.Many2one(
        'qa.environment', string='Test Environment', tracking=True,
    )
    description = fields.Html(string='Scope / Description')

    # ── State ─────────────────────────────────────────────────────────
    state = fields.Selection(
        TEST_RUN_STATE, string='Status', default='draft',
        required=True, tracking=True, index=True,
    )

    # ── People ────────────────────────────────────────────────────────
    test_lead_id = fields.Many2one(
        'res.users', string='Test Lead',
        default=lambda self: self.env.user,
        required=True, tracking=True,
        domain="[('share', '=', False)]",
    )
    tester_ids = fields.Many2many(
        'res.users', 'qa_test_run_tester_rel', 'run_id', 'user_id',
        string='Testers', domain="[('share', '=', False)]",
    )
    signed_off_by_id = fields.Many2one(
        'res.users', string='Signed Off By',
        readonly=True, tracking=True,
    )

    # ── Dates ─────────────────────────────────────────────────────────
    date_start = fields.Date(string='Start Date', tracking=True)
    date_end = fields.Date(string='End Date (Planned)', tracking=True)
    date_completed = fields.Datetime(string='Completed On', readonly=True, copy=False)
    date_signed_off = fields.Datetime(string='Signed Off On', readonly=True, copy=False)

    # ── Test Cases & Executions ───────────────────────────────────────
    execution_ids = fields.One2many(
        'qa.test.execution', 'test_run_id', string='Test Executions',
    )
    bug_ids = fields.One2many(
        'qa.bug.report', 'test_run_id', string='Bug Reports',
    )

    # ── KPI Metrics (computed) ────────────────────────────────────────
    total_executions = fields.Integer(
        string='Total Tests', compute='_compute_kpis', store=True,
    )
    pass_count = fields.Integer(
        string='Passed', compute='_compute_kpis', store=True,
    )
    fail_count = fields.Integer(
        string='Failed', compute='_compute_kpis', store=True,
    )
    blocked_count = fields.Integer(
        string='Blocked', compute='_compute_kpis', store=True,
    )
    skipped_count = fields.Integer(
        string='Skipped', compute='_compute_kpis', store=True,
    )
    pass_rate = fields.Float(
        string='Pass Rate (%)', compute='_compute_kpis', store=True,
        digits=(5, 1),
    )
    bug_count = fields.Integer(
        string='Bugs Found', compute='_compute_bug_kpis', store=True,
    )
    critical_bug_count = fields.Integer(
        string='Critical / Blocker Bugs', compute='_compute_bug_kpis', store=True,
    )
    open_bug_count = fields.Integer(
        string='Open Bugs', compute='_compute_bug_kpis', store=True,
    )

    # ── Notes ─────────────────────────────────────────────────────────
    summary_notes = fields.Html(string='Summary / Observations')
    conclusion = fields.Html(string='Conclusion & Recommendation')
    risks = fields.Text(string='Known Risks / Concerns')

    # ══════════════════════════════════════════════════════════════════
    #  COMPUTES
    # ══════════════════════════════════════════════════════════════════

    @api.depends('run_id', 'name')
    def _compute_display_name(self):
        for run in self:
            if run.run_id and run.run_id != 'New':
                run.display_name = f"[{run.run_id}] {run.name or ''}"
            else:
                run.display_name = run.name or ''

    @api.depends('execution_ids', 'execution_ids.result')
    def _compute_kpis(self):
        for run in self:
            execs = run.execution_ids
            total = len(execs)
            passed = len(execs.filtered(lambda e: e.result == 'pass'))
            failed = len(execs.filtered(lambda e: e.result == 'fail'))
            blocked = len(execs.filtered(lambda e: e.result == 'blocked'))
            skipped = len(execs.filtered(lambda e: e.result == 'skipped'))
            run.total_executions = total
            run.pass_count = passed
            run.fail_count = failed
            run.blocked_count = blocked
            run.skipped_count = skipped
            run.pass_rate = (passed / total * 100.0) if total else 0.0

    @api.depends('bug_ids', 'bug_ids.severity', 'bug_ids.is_closed')
    def _compute_bug_kpis(self):
        for run in self:
            bugs = run.bug_ids
            run.bug_count = len(bugs)
            run.critical_bug_count = len(bugs.filtered(lambda b: b.severity in ('blocker', 'critical')))
            run.open_bug_count = len(bugs.filtered(lambda b: not b.is_closed))

    # ══════════════════════════════════════════════════════════════════
    #  CRUD
    # ══════════════════════════════════════════════════════════════════

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('run_id', 'New') == 'New':
                vals['run_id'] = self.env['ir.sequence'].next_by_code('qa.test.run') or 'New'
        return super().create(vals_list)

    # ══════════════════════════════════════════════════════════════════
    #  ACTIONS
    # ══════════════════════════════════════════════════════════════════

    def action_start(self):
        self.write({'state': 'in_progress'})

    def action_complete(self):
        self.write({'state': 'completed', 'date_completed': fields.Datetime.now()})

    def action_sign_off(self):
        """QA Manager / Lead formally signs off the test run."""
        self.write({
            'state': 'signed_off',
            'signed_off_by_id': self.env.user.id,
            'date_signed_off': fields.Datetime.now(),
        })

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset_to_draft(self):
        self.write({'state': 'draft', 'date_completed': False, 'date_signed_off': False,
                    'signed_off_by_id': False})

    def action_view_executions(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Test Executions — %s', self.name),
            'res_model': 'qa.test.execution',
            'view_mode': 'list,form',
            'domain': [('test_run_id', '=', self.id)],
            'context': {'default_test_run_id': self.id},
        }

    def action_view_bugs(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Bugs — %s', self.name),
            'res_model': 'qa.bug.report',
            'view_mode': 'list,kanban,form',
            'domain': [('test_run_id', '=', self.id)],
            'context': {'default_test_run_id': self.id},
        }

    def action_print_summary(self):
        return self.env.ref('qa_bug_tracker_v18.action_report_qa_test_run').report_action(self)

    def action_print_sprint_report(self):
        return self.env.ref('qa_bug_tracker_v18.action_report_qa_sprint_release').report_action(self)
