# -*- coding: utf-8 -*-

from odoo import fields, models


class HrEmployee(models.Model):
    """A2Z client-specific employee fields (legacy agent register)."""
    _inherit = 'hr.employee'

    legacy_agent_code = fields.Char(
        string='Legacy Agent Code', index=True, copy=False,
        groups="hr.group_hr_user", tracking=True,
        help='Agent code from the legacy A2Z system (e.g. AG-000011). '
             'Used to keep the migrated data traceable and to make the '
             'CSV import idempotent.')
    occupation = fields.Char(
        string='Occupation', groups="hr.group_hr_user",
        help='Occupation as recorded in the legacy agent register '
             '(e.g. Business, Service).')

    _legacy_agent_code_uniq = models.Constraint(
        'unique (legacy_agent_code, company_id)',
        'This Legacy Agent Code is already assigned to another employee.',
    )
