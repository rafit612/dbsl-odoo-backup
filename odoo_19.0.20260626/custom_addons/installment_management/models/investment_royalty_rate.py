# -*- coding: utf-8 -*-

import math

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class InvestmentRoyaltyRate(models.Model):
    _name = 'investment.royalty.rate'
    _description = 'Investment Royalty Rate Preset'
    _order = 'sequence, id'
    _check_company_auto = True

    name = fields.Char(
        string='Name',
        required=True,
        help='Short name shown to users when selecting a royalty rule on an investment.',
    )
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        related='company_id.currency_id',
        readonly=True,
    )

    royalty_interval_value = fields.Integer(
        string='Royalty Interval',
        required=True,
        default=1,
        help='How often royalty becomes due.',
    )
    royalty_interval_unit = fields.Selection([
        ('months', 'Months'),
        ('years', 'Years'),
    ], string='Royalty Interval Unit', required=True, default='years')
    royalty_tenure_value = fields.Integer(
        string='Royalty Tenure',
        required=True,
        default=3,
        help='Total period for which royalty is payable.',
    )
    royalty_tenure_unit = fields.Selection([
        ('months', 'Months'),
        ('years', 'Years'),
    ], string='Royalty Tenure Unit', required=True, default='years')

    royalty_type = fields.Selection([
        ('percent', 'Percentage'),
        ('fixed', 'Fixed Amount'),
    ], string='Royalty Type', required=True, default='percent')
    royalty_percentage = fields.Float(
        string='Annual Royalty Percent',
        digits='Commission Rate',
        default=0.0,
        help='Annual percentage of the investment amount. Each interval is prorated automatically.',
    )
    fixed_royalty_amount = fields.Monetary(
        string='Fixed Royalty Amount per Interval',
        currency_field='currency_id',
        help='Fixed amount payable for every configured royalty interval.',
    )
    payout_count = fields.Integer(
        string='Expected Payments',
        compute='_compute_payout_count',
        help='Number of royalty schedule lines generated from the interval and tenure.',
    )
    description = fields.Text(string='Description')

    @api.depends(
        'royalty_interval_value', 'royalty_interval_unit',
        'royalty_tenure_value', 'royalty_tenure_unit',
    )
    def _compute_payout_count(self):
        for record in self:
            interval_months = record._duration_months(
                record.royalty_interval_value,
                record.royalty_interval_unit,
            )
            tenure_months = record._duration_months(
                record.royalty_tenure_value,
                record.royalty_tenure_unit,
            )
            record.payout_count = (
                int(math.ceil(tenure_months / interval_months))
                if interval_months > 0 and tenure_months > 0
                else 0
            )

    @api.constrains(
        'royalty_interval_value', 'royalty_interval_unit',
        'royalty_tenure_value', 'royalty_tenure_unit',
    )
    def _check_duration(self):
        for record in self:
            if record.royalty_interval_value <= 0:
                raise ValidationError(_('Royalty interval must be greater than zero.'))
            if record.royalty_tenure_value <= 0:
                raise ValidationError(_('Royalty tenure must be greater than zero.'))
            interval_months = record._duration_months(
                record.royalty_interval_value,
                record.royalty_interval_unit,
            )
            tenure_months = record._duration_months(
                record.royalty_tenure_value,
                record.royalty_tenure_unit,
            )
            if tenure_months < interval_months:
                raise ValidationError(_('Royalty tenure cannot be shorter than the royalty interval.'))

    @api.constrains('royalty_type', 'royalty_percentage', 'fixed_royalty_amount')
    def _check_rate(self):
        for record in self:
            if record.royalty_type == 'percent' and record.royalty_percentage <= 0:
                raise ValidationError(_('Annual Royalty Percent must be greater than zero.'))
            if record.royalty_type == 'fixed' and record.fixed_royalty_amount <= 0:
                raise ValidationError(_('Fixed Royalty Amount must be greater than zero.'))

    @staticmethod
    def _duration_months(value, unit):
        value = value or 0
        return value * 12 if unit == 'years' else value
