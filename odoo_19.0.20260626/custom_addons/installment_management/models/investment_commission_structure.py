# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class InvestmentCommissionStructure(models.Model):
    """Frozen commission cascade for an investment, captured at confirmation.

    One row per (upline level × payment type): which employee, their
    designation AND the rate that applied when the investor bought. All later
    commission events for the investment (the one-time Investment Sale
    commission and each royalty cycle's staff share) are paid from these rows,
    so promoting or transferring an employee never changes the payout of an
    investment that was already sold ("paid as sold") — same behaviour as
    installment.plan.commission.structure on the installment side.

    A row's ``employee_id`` is empty when ``destination`` isn't 'employee' —
    a stacked (v19.0.2.1.17) or level-gap-bridged (v19.0.2.1.18) designation
    whose money the admin routed to Company/Administration/Agency instead of
    an employee (Settings/project/product "Skipped Designation Destination").
    Those rows are never turned into a commission.record; their amount is
    recorded on the Amount Splits page instead (see
    investment.record._record_skipped_designation_adjustment).
    """
    _name = 'investment.commission.structure'
    _description = 'Investment Commission Structure (frozen at sale)'
    _order = 'record_id, cascade_level, payment_type_id'

    record_id = fields.Many2one(
        'investment.record', string='Investment',
        required=True, ondelete='cascade', index=True,
    )

    # Invoice traceability: every money record that hangs off an investment
    # carries the A2Z voucher, so anything derived from a collection —
    # royalty, commission, journal entry, company/agency/administration split,
    # deduction — can be traced back to the invoice it came from.
    investment_voucher = fields.Char(
        string='A2Z Invoice', related='record_id.maryland_voucher',
        store=True, index=True, readonly=True)
    cascade_level = fields.Integer(
        string='Level', help='0 = salesperson, 1 = their manager, 2 = manager-of-manager, …',
    )
    employee_id = fields.Many2one(
        'hr.employee', string='Employee',
        help='Empty when Destination is not Employee — the money was routed to '
             'Company/Administration/Agency instead.',
    )
    destination = fields.Selection([
        ('employee', 'Employee'),
        ('company', 'Company'),
        ('administration', 'Administration Cost'),
        ('agency', 'Agency'),
    ], string='Destination', default='employee', required=True,
        help='Who/what this row\'s commission is paid to. Only a stacked or '
             'level-gap-bridged row (missing from the actual referral chain) can '
             'be routed to something other than Employee.')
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
    is_extra_commission = fields.Boolean(
        string='Extra Commission',
        default=False,
        help='Frozen from the employee\'s personal "Extra Commission %" (v19.0.2.1.22) '
             'rather than a designation rule — paid IN ADDITION to whatever else this '
             'employee earns on the sale, not carved from the 100%% split.',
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

    @api.constrains('employee_id', 'destination')
    def _check_employee_required_for_employee_destination(self):
        for row in self:
            if row.destination == 'employee' and not row.employee_id:
                raise ValidationError(_(
                    'A commission structure row destined for an Employee must have one set.'))

    def compute_amount(self, base_amount):
        """Frozen commission amount for a given base amount."""
        self.ensure_one()
        if self.rate_type == 'flat':
            return self.flat_amount or 0.0
        return (base_amount or 0.0) * (self.rate or 0.0) / 100.0
