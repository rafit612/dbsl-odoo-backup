# -*- coding: utf-8 -*-
from odoo import api, fields, models, _

EXECUTION_RESULT = [
    ('pass', 'Pass ✅'),
    ('fail', 'Fail ❌'),
    ('blocked', 'Blocked 🚫'),
    ('skipped', 'Skipped ⏭️'),
    ('not_run', 'Not Run'),
]


class QaTestExecution(models.Model):
    _name = 'qa.test.execution'
    _description = 'QA Test Execution'
    _inherit = ['mail.thread']
    _order = 'date_executed desc, id desc'
    _rec_name = 'display_name'

    # ── Identity ─────────────────────────────────────────────────────
    display_name = fields.Char(compute='_compute_display_name', store=True)

    # ── Test Run Link ─────────────────────────────────────────────────
    test_run_id = fields.Many2one(
        'qa.test.run', string='Test Run / Sprint',
        index=True, ondelete='set null',
    )

    # ── Test Case Link ───────────────────────────────────────────────
    test_case_id = fields.Many2one(
        'qa.test.case', string='Test Case', required=True,
        ondelete='cascade', index=True,
    )
    test_case_test_id = fields.Char(
        related='test_case_id.test_id', string='TC ID', store=True,
    )
    project_id = fields.Many2one(
        related='test_case_id.project_id', string='Project',
        store=True, readonly=True,
    )

    # ── Execution Details ────────────────────────────────────────────
    executor_id = fields.Many2one(
        'res.users', string='Executed By',
        default=lambda self: self.env.user,
        required=True, tracking=True,
    )
    date_executed = fields.Datetime(
        string='Execution Date',
        default=fields.Datetime.now,
        required=True, tracking=True,
    )
    result = fields.Selection(
        EXECUTION_RESULT, string='Result',
        required=True, tracking=True,
        help="Outcome of the test execution.",
    )
    duration = fields.Float(
        string='Duration (minutes)',
        help="Time taken to execute this test case.",
    )

    # ── Environment ──────────────────────────────────────────────────
    environment_id = fields.Many2one(
        'qa.environment', string='Environment',
        help="Environment where the test was executed.",
    )
    build_version = fields.Char(
        string='Build / Version',
        help="Software build or version tested.",
    )

    # ── Results Detail ───────────────────────────────────────────────
    actual_result = fields.Text(
        string='Actual Result',
        help="What actually happened during execution.",
    )
    notes = fields.Html(
        string='Execution Notes',
        help="Additional observations, screenshots references, etc.",
    )
    defect_description = fields.Text(
        string='Defect Description',
        help="If the test failed, describe the defect found.",
    )

    # ── Bug Link ─────────────────────────────────────────────────────
    bug_id = fields.Many2one(
        'qa.bug.report', string='Bug Created',
        help="Bug report created from this failed test execution.",
    )

    # ── Attachments ──────────────────────────────────────────────────
    screenshot_ids = fields.Many2many(
        'ir.attachment', 'qa_test_exec_screenshot_rel',
        'execution_id', 'attachment_id',
        string='Screenshots / Evidence',
    )

    # ══════════════════════════════════════════════════════════════════
    #  COMPUTES
    # ══════════════════════════════════════════════════════════════════

    @api.depends('test_case_id', 'date_executed', 'result')
    def _compute_display_name(self):
        for exe in self:
            tc_name = exe.test_case_id.test_id or 'TC'
            date_str = exe.date_executed.strftime('%Y-%m-%d %H:%M') if exe.date_executed else ''
            result_str = dict(EXECUTION_RESULT).get(exe.result, '')
            exe.display_name = f"{tc_name} — {date_str} — {result_str}"

    # ══════════════════════════════════════════════════════════════════
    #  ACTIONS
    # ══════════════════════════════════════════════════════════════════

    def action_create_bug(self):
        """Create a bug report from a failed test execution."""
        self.ensure_one()
        if self.bug_id:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Bug Report'),
                'res_model': 'qa.bug.report',
                'view_mode': 'form',
                'res_id': self.bug_id.id,
            }
        tc = self.test_case_id
        return {
            'type': 'ir.actions.act_window',
            'name': _('Create Bug from Test Failure'),
            'res_model': 'qa.bug.report',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_project_id': tc.project_id.id,
                'default_task_id': tc.task_id.id if tc.task_id else False,
                'default_name': _('Test Failure: %s', tc.name),
                'default_bug_type': 'functional',
                'default_classification': 'new_bug',
                'default_actual_result': self.actual_result or self.defect_description,
                'default_expected_result': tc.expected_result,
                'default_steps_to_reproduce': tc.test_steps,
                'default_environment_id': self.environment_id.id if self.environment_id else False,
                'default_app_version': self.build_version,
            },
        }

    def action_pass(self):
        self.write({'result': 'pass'})

    def action_fail(self):
        self.write({'result': 'fail'})
