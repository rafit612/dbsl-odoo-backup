# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class InstallmentInterestRate(models.Model):
    _name = 'installment.interest.rate'
    _description = 'Installment Interest Rate Configuration'
    _order = 'duration_months, sequence'

    name = fields.Char(
        string='Name',
        required=True,
        help='Name of the interest rate plan'
    )
    sequence = fields.Integer(
        string='Sequence',
        default=10
    )
    duration_months = fields.Integer(
        string='Duration From (Months)',
        required=True,
        help='Lower bound (inclusive) of the plan duration this rate applies to.'
    )
    duration_months_to = fields.Integer(
        string='Duration To (Months)',
        help='Upper bound (inclusive) of the plan duration this rate applies to. '
             'Leave empty to match only the exact "Duration From" value.'
    )
    interest_rate = fields.Float(
        string='Interest Rate (% per annum)',
        required=True,
        default=0.0,
        help='Annual interest rate percentage'
    )
    interest_type = fields.Selection(
        [
            ('flat', 'Flat Rate'),
            ('reducing', 'Reducing Balance (EMI)')
        ],
        string='Interest Type',
        default='reducing',
        required=True
    )
    active = fields.Boolean(
        string='Active',
        default=True
    )
    description = fields.Text(
        string='Description'
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )

    @api.constrains('duration_months')
    def _check_duration_months(self):
        for record in self:
            if record.duration_months <= 0:
                raise ValidationError(_('Duration must be greater than 0.'))

    @api.constrains('duration_months', 'duration_months_to')
    def _check_duration_range(self):
        for record in self:
            if record.duration_months_to and record.duration_months_to < record.duration_months:
                raise ValidationError(_('"Duration To" must be greater than or equal to "Duration From".'))

    @api.constrains('interest_rate')
    def _check_interest_rate(self):
        for record in self:
            if record.interest_rate < 0:
                raise ValidationError(_('Interest rate cannot be negative.'))