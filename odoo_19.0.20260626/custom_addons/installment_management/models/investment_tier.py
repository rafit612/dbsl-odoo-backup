# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class InvestmentTier(models.Model):
    _name = 'investment.tier'
    _description = 'Investment Tier (Director, Executive Director, etc.)'
    _order = 'sequence, min_amount desc'

    name = fields.Char(string='Tier Name', required=True, translate=True)
    code = fields.Char(string='Code', required=True, copy=False, index=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    min_amount = fields.Monetary(string='Minimum Amount', required=True, currency_field='currency_id')
    max_amount = fields.Monetary(string='Maximum Amount', required=True, currency_field='currency_id')
    min_duration_years = fields.Integer(string='Minimum Duration (Years)', default=3)
    default_royalty_percent = fields.Float(
        string='Default Yearly Royalty %',
        digits='Commission Rate',
        help='Default per-year royalty percentage paid out to investors at this tier.',
    )

    designation_level_id = fields.Many2one(
        'hr.job',
        string='Equivalent Designation',
        help='Designation (Job Position) granted to this investor (used for upline cascading).',
    )

    note = fields.Html(string='Notes')

    currency_id = fields.Many2one(
        'res.currency',
        default=lambda self: self.env.company.currency_id,
        required=True,
    )

    # Multi-company (v19.0.2.1.94): tiers are per company. Rows that
    # predate this stay blank and remain shared by every company.
    company_id = fields.Many2one(
        'res.company', string='Company', index=True,
        default=lambda self: self.env.company)

    investment_count = fields.Integer(compute='_compute_investment_count')

    # Odoo 19 ignores _sql_constraints; table objects must be declared this way.
    _code_uniq = models.Constraint('UNIQUE(code)', 'Tier code must be unique.')

    @api.constrains('min_amount', 'max_amount')
    def _check_range(self):
        for tier in self:
            if tier.min_amount <= 0:
                raise ValidationError(_('Minimum amount must be greater than zero on tier %s.') % tier.name)
            if tier.max_amount <= 0:
                raise ValidationError(_('Maximum amount must be greater than zero on tier %s.') % tier.name)
            if tier.max_amount and tier.min_amount > tier.max_amount:
                raise ValidationError(_('Minimum amount cannot exceed maximum amount on tier %s.') % tier.name)

    @api.constrains('min_duration_years', 'default_royalty_percent')
    def _check_terms(self):
        for tier in self:
            if tier.min_duration_years <= 0:
                raise ValidationError(_('Minimum duration must be greater than zero on tier %s.') % tier.name)
            if tier.default_royalty_percent < 0:
                raise ValidationError(_('Default royalty percentage cannot be negative on tier %s.') % tier.name)
            if tier.default_royalty_percent > 100:
                raise ValidationError(_('Default royalty percentage cannot exceed 100%% on tier %s.') % tier.name)

    def _compute_investment_count(self):
        Investment = self.env['investment.record']
        for tier in self:
            tier.investment_count = Investment.search_count([('tier_id', '=', tier.id)])

    def action_view_investments(self):
        self.ensure_one()
        return {
            'name': _('Investments'),
            'type': 'ir.actions.act_window',
            'res_model': 'investment.record',
            'view_mode': 'list,form',
            'domain': [('tier_id', '=', self.id)],
            'context': {'default_tier_id': self.id},
        }
