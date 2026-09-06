# -*- coding: utf-8 -*-

from odoo import _, api, fields, models


class InstallmentProjectType(models.Model):
    _name = 'installment.project.type'
    _description = 'Installment Project Type (Real Estate / Land / Properties / etc.)'
    _order = 'sequence, name'

    name = fields.Char(string='Name', required=True, translate=True)
    code = fields.Char(string='Code', copy=False, index=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    color = fields.Integer(string='Colour Tag', default=0)
    icon = fields.Char(
        string='Font Awesome Icon', default='fa-building',
        help='Font Awesome class without the leading "fa-" prefix is fine, e.g. "fa-building".',
    )
    description = fields.Html()

    project_count = fields.Integer(compute='_compute_project_count')

    # Odoo 19 ignores _sql_constraints; table objects must be declared this way.
    _code_uniq = models.Constraint('UNIQUE(code)', 'Project type code must be unique.')

    def _compute_project_count(self):
        Project = self.env['project.project']
        for record in self:
            record.project_count = Project.search_count([('project_type_id', '=', record.id)])

    def action_view_projects(self):
        self.ensure_one()
        return {
            'name': _('Projects of type %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'project.project',
            'view_mode': 'kanban,list,form',
            'domain': [('project_type_id', '=', self.id), ('is_real_estate', '=', True)],
            'context': {'default_project_type_id': self.id, 'default_is_real_estate': True},
        }
