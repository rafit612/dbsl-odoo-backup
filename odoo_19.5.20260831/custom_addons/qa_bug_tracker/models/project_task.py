# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class ProjectTask(models.Model):
    _inherit = 'project.task'

    # ── QA Bug Tracking Fields ───────────────────────────────────────────
    bug_ids = fields.One2many('qa.bug.report', 'task_id', string='Bug Reports')
    bug_count = fields.Integer(string='Bug Count', compute='_compute_bug_count')
    open_bug_count = fields.Integer(string='Open Bugs', compute='_compute_bug_count')
    is_qa_task = fields.Boolean(
        string='QA Task',
        help="Mark this task as a QA testing task.",
    )

    # ── Test Case Fields ─────────────────────────────────────────────────
    test_case_ids = fields.One2many('qa.test.case', 'task_id', string='Test Cases')
    test_case_count = fields.Integer(string='Test Cases', compute='_compute_test_case_count')

    @api.depends('bug_ids', 'bug_ids.is_closed')
    def _compute_bug_count(self):
        if not any(self._ids):
            for task in self:
                task.bug_count = len(task.bug_ids)
                task.open_bug_count = len(task.bug_ids.filtered(lambda b: not b.is_closed))
            return
        bug_data = self.env['qa.bug.report']._read_group(
            [('task_id', 'in', self.ids)],
            ['task_id'],
            ['__count'],
        )
        bug_map = {task.id: count for task, count in bug_data}

        open_data = self.env['qa.bug.report']._read_group(
            [('task_id', 'in', self.ids), ('is_closed', '=', False)],
            ['task_id'],
            ['__count'],
        )
        open_map = {task.id: count for task, count in open_data}

        for task in self:
            task.bug_count = bug_map.get(task.id, 0)
            task.open_bug_count = open_map.get(task.id, 0)

    @api.depends('test_case_ids')
    def _compute_test_case_count(self):
        if not any(self._ids):
            for task in self:
                task.test_case_count = len(task.test_case_ids)
            return
        tc_data = self.env['qa.test.case']._read_group(
            [('task_id', 'in', self.ids)],
            ['task_id'],
            ['__count'],
        )
        tc_map = {task.id: count for task, count in tc_data}
        for task in self:
            task.test_case_count = tc_map.get(task.id, 0)

    def action_view_bugs(self):
        """Open bug reports linked to this task."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Bugs — %s', self.name),
            'res_model': 'qa.bug.report',
            'view_mode': 'list,kanban,form',
            'domain': [('task_id', '=', self.id)],
            'context': {
                'default_task_id': self.id,
                'default_project_id': self.project_id.id,
            },
        }

    def action_create_bug(self):
        """Quick-create a bug report from this task."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Report Bug'),
            'res_model': 'qa.bug.report',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_task_id': self.id,
                'default_project_id': self.project_id.id,
                'default_name': _('Bug in: %s', self.name),
            },
        }

    def action_view_test_cases(self):
        """Open test cases linked to this task."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Test Cases — %s', self.name),
            'res_model': 'qa.test.case',
            'view_mode': 'list,kanban,form',
            'domain': [('task_id', '=', self.id)],
            'context': {
                'default_task_id': self.id,
                'default_project_id': self.project_id.id,
            },
        }

    def action_create_test_case(self):
        """Quick-create a test case for this task."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Create Test Case'),
            'res_model': 'qa.test.case',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_task_id': self.id,
                'default_project_id': self.project_id.id,
                'default_name': _('Test: %s', self.name),
            },
        }
