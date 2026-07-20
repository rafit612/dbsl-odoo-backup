# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class HrEmployeeHierarchyLevel(models.Model):
    """Per-Employee Hierarchy Commission Levels"""
    _name = 'hr.employee.hierarchy.level'
    _description = 'Employee Hierarchy Commission Level'
    _order = 'employee_id, level'

    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True,
        ondelete='cascade',
        help='Employee who owns this hierarchy level configuration'
    )
    level = fields.Integer(
        string='Level',
        required=True,
        help='Level in hierarchy (1=Direct Seller, 2=Manager, 3=Senior Manager, etc.)'
    )
    level_name = fields.Char(
        string='Level Name',
        required=True,
        help='Name/Description for this level (e.g., "Direct Seller", "Team Manager")'
    )
    commission_rate = fields.Float(
        string='Commission Rate (%)',
        required=True,
        digits='Product Price',
        help='Commission percentage for this hierarchy level'
    )
    active = fields.Boolean(
        string='Active',
        default=True
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        related='employee_id.company_id',
        store=True
    )

    _level_per_employee_unique = models.Constraint(
        'UNIQUE(employee_id, level)',
        'Level must be unique per employee!',
    )
    _commission_rate_positive = models.Constraint(
        'CHECK(commission_rate >= 0)',
        'Commission rate must be positive or zero!',
    )

    @api.constrains('level')
    def _check_level(self):
        """Validate level is positive"""
        for record in self:
            if record.level < 1:
                raise ValidationError(_('Level must be 1 or greater!'))

    @api.constrains('commission_rate')
    def _check_commission_rate(self):
        """Validate commission rate is reasonable"""
        for record in self:
            if record.commission_rate < 0:
                raise ValidationError(_('Commission rate cannot be negative!'))
            if record.commission_rate > 100:
                raise ValidationError(_('Commission rate cannot exceed 100%!'))

    @api.model
    def create_default_levels(self, employee_id):
        """Create default hierarchy levels for an employee"""
        default_levels = [
            {'level': 1, 'level_name': 'Direct Seller (Me)', 'commission_rate': 15.0},
            {'level': 2, 'level_name': 'Immediate Manager', 'commission_rate': 7.0},
            {'level': 3, 'level_name': 'Senior Manager', 'commission_rate': 5.0},
            {'level': 4, 'level_name': 'Division Head', 'commission_rate': 3.0},
            {'level': 5, 'level_name': 'Top Management', 'commission_rate': 2.0},
        ]

        for level_data in default_levels:
            # Check if level already exists
            existing = self.search([
                ('employee_id', '=', employee_id),
                ('level', '=', level_data['level'])
            ], limit=1)

            if not existing:
                self.create({
                    'employee_id': employee_id,
                    'level': level_data['level'],
                    'level_name': level_data['level_name'],
                    'commission_rate': level_data['commission_rate'],
                })

        return True
