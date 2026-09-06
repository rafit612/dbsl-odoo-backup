# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class ProjectProject(models.Model):
    _inherit = 'project.project'

    # ── QA Bug Tracking Fields ───────────────────────────────────────────
    enable_qa_tracking = fields.Boolean(
        string='Enable QA Bug Tracking',
        help="Enable bug tracking and QA management features for this project.",
    )
    bug_count = fields.Integer(string='Bug Count', compute='_compute_bug_count')
    open_bug_count = fields.Integer(string='Open Bugs', compute='_compute_bug_count')
    critical_bug_count = fields.Integer(string='Critical Bugs', compute='_compute_bug_count')

    @api.depends('enable_qa_tracking')
    def _compute_bug_count(self):
        bug_data = self.env['qa.bug.report']._read_group(
            [('project_id', 'in', self.ids)],
            ['project_id'],
            ['__count'],
        )
        bug_map = {project.id: count for project, count in bug_data}

        open_bug_data = self.env['qa.bug.report']._read_group(
            [('project_id', 'in', self.ids), ('is_closed', '=', False)],
            ['project_id'],
            ['__count'],
        )
        open_map = {project.id: count for project, count in open_bug_data}

        critical_data = self.env['qa.bug.report']._read_group(
            [('project_id', 'in', self.ids), ('severity', 'in', ['blocker', 'critical']), ('is_closed', '=', False)],
            ['project_id'],
            ['__count'],
        )
        critical_map = {project.id: count for project, count in critical_data}

        for project in self:
            project.bug_count = bug_map.get(project.id, 0)
            project.open_bug_count = open_map.get(project.id, 0)
            project.critical_bug_count = critical_map.get(project.id, 0)

    def action_view_bugs(self):
        """Open bug reports for this project."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Bugs — %s', self.name),
            'res_model': 'qa.bug.report',
            'view_mode': 'kanban,list,form',
            'domain': [('project_id', '=', self.id)],
            'context': {
                'default_project_id': self.id,
                'search_default_open_bugs': 1,
            },
        }

    def action_view_open_bugs(self):
        """Open only open bug reports."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Open Bugs — %s', self.name),
            'res_model': 'qa.bug.report',
            'view_mode': 'kanban,list,form',
            'domain': [('project_id', '=', self.id), ('is_closed', '=', False)],
            'context': {'default_project_id': self.id},
        }

    def action_view_critical_bugs(self):
        """Open critical/blocker bugs."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Critical Bugs — %s', self.name),
            'res_model': 'qa.bug.report',
            'view_mode': 'list,kanban,form',
            'domain': [
                ('project_id', '=', self.id),
                ('severity', 'in', ['blocker', 'critical']),
                ('is_closed', '=', False),
            ],
            'context': {'default_project_id': self.id},
        }

    def action_print_qa_health_report(self):
        """Print the Project QA Health Report PDF."""
        return self.env.ref('qa_bug_tracker_v18.action_report_qa_project_health').report_action(self)
