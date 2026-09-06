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
    rate = fields.Float(string='Rate (%)', digits=(5, 2))
    flat_amount = fields.Monetary(string='Flat Amount', currency_field='currency_id')
    year_number = fields.Integer(
        string='Year',
        default=0,
        help='For Renewal Commission (INVEST_TRAIL) rows: the investment year this '
             'frozen rate applies to. 0 for streams that are not year-specific.',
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
