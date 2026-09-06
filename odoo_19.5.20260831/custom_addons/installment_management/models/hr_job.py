# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class HrJob(models.Model):
    """Job Position == MLM Designation.

    Commission rates are no longer stored on the job itself; they live on
    `designation.commission.rule` (per designation × project × payment type).
    The job carries only its hierarchy level and an enable flag.
    """
    _inherit = 'hr.job'

    hierarchy_level = fields.Integer(
        string='Hierarchy Level',
        default=0,
        help='Level in organizational hierarchy (lower number = higher position):\n'
             '1 = Senior Management (CEO, Directors, VP)\n'
             '2 = Division Head (Regional Manager, Sales Director)\n'
             '3 = Department Head (General Manager, Area Manager)\n'
             '4 = Team Leader (Sales Manager, Team Lead)\n'
             '5+ = Entry level (Sales Executive, Sales Representative)\n'
             '0 = Not in sales hierarchy (No commission)'
    )

    enable_commission = fields.Boolean(
        string='Enable Commission',
        default=False,
        help='Enable commission tracking for employees with this job position'
    )

    designation_rule_ids = fields.One2many(
        'designation.commission.rule',
        'designation_level_id',
        string='Designation Commission Rules',
        help='Multi-stream commission rules for this designation (configured under MLM Configuration → Designation Rules).',
    )

    @api.constrains('hierarchy_level')
    def _check_hierarchy_level(self):
        for job in self:
            if job.hierarchy_level < 0:
                raise ValidationError(_('Hierarchy level cannot be negative!'))
            if job.hierarchy_level > 50:
                raise ValidationError(_('Hierarchy level cannot exceed 50!'))
