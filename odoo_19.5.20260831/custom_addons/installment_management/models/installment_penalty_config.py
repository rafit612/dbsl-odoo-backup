# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class InstallmentPenaltyConfig(models.Model):
    _name = 'installment.penalty.config'
    _description = 'Installment Penalty Configuration'
    _order = 'sequence, name'

    name = fields.Char(
        string='Configuration Name',
        required=True
    )
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(string='Active', default=True)

    penalty_type = fields.Selection(
        [
            ('fixed', 'Fixed Amount'),
            ('percentage', 'Percentage of Installment')
        ],
        string='Penalty Type',
        required=True,
        default='fixed'
    )

    fixed_amount = fields.Monetary(
        string='Fixed Penalty Amount',
        help='Fixed amount to charge per day overdue'
    )
    percentage = fields.Float(
        string='Penalty Percentage',
        help='Percentage of installment amount to charge per day'
    )

    grace_period_days = fields.Integer(
        string='Grace Period (Days)',
        default=3,
        help='Number of days after due date before penalty starts'
    )

    max_penalty_amount = fields.Monetary(
        string='Maximum Penalty Amount',
        help='Maximum penalty that can be charged (0 = no limit)'
    )

    apply_to_duration = fields.Selection(
        [
            ('all', 'All Durations'),
            ('3', '3 Months'),
            ('6', '6 Months'),
            ('12', '12 Months'),
            ('24', '24 Months'),
            ('36', '36 Months'),
        ],
        string='Apply To',
        default='all',
        required=True
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id,
        required=True
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True
    )

    @api.constrains('fixed_amount')
    def _check_fixed_amount(self):
        for record in self:
            if record.penalty_type == 'fixed' and record.fixed_amount <= 0:
                raise ValidationError(_('Fixed amount must be greater than zero.'))

    @api.constrains('percentage')
    def _check_percentage(self):
        for record in self:
            if record.penalty_type == 'percentage' and (record.percentage <= 0 or record.percentage > 100):
                raise ValidationError(_('Percentage must be between 0 and 100.'))

    @api.constrains('grace_period_days')
    def _check_grace_period(self):
        for record in self:
            if record.grace_period_days < 0:
                raise ValidationError(_('Grace period cannot be negative.'))

    def calculate_penalty(self, installment_amount, days_overdue):
        """Calculate penalty for given installment"""
        self.ensure_one()

        # Apply grace period
        effective_days = max(0, days_overdue - self.grace_period_days)
        if effective_days <= 0:
            return 0.0

        if self.penalty_type == 'fixed':
            penalty = self.fixed_amount * effective_days
        else:  # percentage
            penalty = (installment_amount * self.percentage / 100) * effective_days

        # Apply maximum cap if set
        if self.max_penalty_amount > 0:
            penalty = min(penalty, self.max_penalty_amount)

        return round(penalty, 2)
