# -*- coding: utf-8 -*-

from odoo import fields, models


class InstallmentPlanCommissionStructure(models.Model):
    """Frozen commission cascade for an installment plan, captured at the time
    of sale (plan confirmation).

    One row per (upline level × payment type): which employee, their designation
    AND the rate that applied at sale time. Future commissions for the plan are
    paid from these rows, so a later promotion / transfer of an employee never
    changes the payout of a plan that was already sold ("paid as sold").
    """
    _name = 'installment.plan.commission.structure'
    _description = 'Installment Plan Commission Structure (frozen at sale)'
    _order = 'plan_id, cascade_level, payment_type_id'

    plan_id = fields.Many2one(
        'installment.plan', string='Installment Plan',
        required=True, ondelete='cascade', index=True,
    )
    cascade_level = fields.Integer(
        string='Level', help='0 = salesperson, 1 = their manager, 2 = manager-of-manager, …',
    )
    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)
    designation_id = fields.Many2one('hr.job', string='Designation (at sale)')
    payment_type_id = fields.Many2one(
        'installment.payment.type', string='Payment Type', required=True,
    )
    rate_type = fields.Selection([
        ('percent', 'Percentage (%)'),
        ('flat', 'Flat Amount'),
    ], string='Rate Type', default='percent')
    rate = fields.Float(string='Rate (%)', digits='Commission Rate')
    flat_amount = fields.Monetary(string='Flat Amount', currency_field='currency_id')
    is_extra_commission = fields.Boolean(
        string='Extra Commission',
        default=False,
        help='Frozen from the employee\'s personal "Extra Commission %" (v19.0.2.1.22) '
             'rather than a designation rule — paid IN ADDITION to whatever else this '
             'employee earns on the sale.',
    )
    source_employee_id = fields.Many2one(
        'hr.employee', string='Extra Commission Entitled To',
        help='Extra Commission rows only (v19.0.2.1.29). Whose personal Extra '
             'Commission %% entitlement this row came from — may differ from '
             '``employee_id`` (who was actually paid) when that employee has '
             'Extra Commission Recipients configured. Empty for non-Extra-Commission rows.',
    )

    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id,
    )

    def compute_amount(self, base_amount):
        """Frozen commission amount for a given base payment amount."""
        self.ensure_one()
        if self.rate_type == 'flat':
            return self.flat_amount or 0.0
        return (base_amount or 0.0) * (self.rate or 0.0) / 100.0
