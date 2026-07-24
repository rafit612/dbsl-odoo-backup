# -*- coding: utf-8 -*-

from odoo import fields, models


class InvestmentCommissionStructure(models.Model):
    """Frozen commission cascade for an investment, captured at confirmation.

    One row per (upline level × payment type): which employee, their
    designation AND the rate that applied when the investor bought. All later
    commission events for the investment (the one-time Investment Sale
    commission and each royalty cycle's staff share) are paid from these rows,
    so promoting or transferring an employee never changes the payout of an
    investment that was already sold ("paid as sold") — same behaviour as
    installment.plan.commission.structure on the installment side.
    """
    _name = 'investment.commission.structure'
    _description = 'Investment Commission Structure (frozen at sale)'
    _order = 'record_id, cascade_level, payment_type_id'

    record_id = fields.Many2one(
        'investment.record', string='Investment',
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
    year_number = fields.Integer(
        string='Starts From Year',
        default=0,
        help='For Renewal Commission rows, the investment year this frozen rate starts '
             'from. New contracts use year 2 with Repeat From This Year enabled. Legacy '
             'contracts may still contain exact year-specific rows.',
    )
    repeat_from_year = fields.Boolean(
        string='Repeat From This Year',
        default=False,
        help='When enabled, this frozen renewal rate repeats every year from Year 2 '
             'until the investment matures. Kept separate from legacy exact-year rows '
             'so old confirmed contracts preserve their original paid-as-sold schedule.',
    )

    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id,
    )

    def compute_amount(self, base_amount):
        """Frozen commission amount for a given base amount."""
        self.ensure_one()
        if self.rate_type == 'flat':
            return self.flat_amount or 0.0
        return (base_amount or 0.0) * (self.rate or 0.0) / 100.0
