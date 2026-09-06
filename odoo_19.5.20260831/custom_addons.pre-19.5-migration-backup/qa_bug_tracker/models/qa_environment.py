# -*- coding: utf-8 -*-
# Part of DBSL. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _


class QaEnvironment(models.Model):
    _name = 'qa.environment'
    _description = 'QA Test Environment'
    _order = 'name'
    _inherit = ['mail.thread']

    name = fields.Char(
        string='Environment Name',
        required=True,
        tracking=True,
        help="e.g., 'Staging v19.0', 'Production', 'UAT Server'",
    )
    env_type = fields.Selection([
        ('development', 'Development'),
        ('staging', 'Staging'),
        ('uat', 'UAT (User Acceptance Testing)'),
        ('production', 'Production'),
        ('local', 'Local'),
    ], string='Environment Type', default='staging', required=True, tracking=True)

    # System Information
    os = fields.Char(string='Operating System', help="e.g., Ubuntu 22.04, Windows 11, macOS Sonoma")
    browser = fields.Char(string='Browser', help="e.g., Chrome 120, Firefox 121, Safari 17")
    device_type = fields.Selection([
        ('desktop', 'Desktop'),
        ('laptop', 'Laptop'),
        ('tablet', 'Tablet'),
        ('mobile', 'Mobile'),
    ], string='Device Type', default='desktop')

    # Server Information
    server_url = fields.Char(string='Server URL', help="Base URL of the environment")
    server_info = fields.Text(string='Server Details', help="Server specs, hosting details")
    database_info = fields.Char(string='Database', help="e.g., PostgreSQL 15, MySQL 8.0")

    # Odoo Specific
    odoo_version = fields.Char(string='Odoo Version', help="e.g., 19.0, 18.0")
    python_version = fields.Char(string='Python Version', help="e.g., 3.12, 3.11")

    # Status
    active = fields.Boolean(default=True)
    notes = fields.Html(string='Notes')
    color = fields.Integer(string='Color Index')

    # Related bugs count
    bug_count = fields.Integer(string='Bug Count', compute='_compute_bug_count')

    @api.depends()
    def _compute_bug_count(self):
        bug_data = self.env['qa.bug.report']._read_group(
            [('environment_id', 'in', self.ids)],
            ['environment_id'],
            ['__count'],
        )
        bug_count_map = {env.id: count for env, count in bug_data}
        for env in self:
            env.bug_count = bug_count_map.get(env.id, 0)

    def action_view_bugs(self):
        """Open bugs linked to this environment."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Bugs in %s', self.name),
            'res_model': 'qa.bug.report',
            'view_mode': 'list,kanban,form',
            'domain': [('environment_id', '=', self.id)],
            'context': {'default_environment_id': self.id},
        }
