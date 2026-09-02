# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class InstallmentPaymentTypeShare(models.Model):
    """Fixed institutional share of each payment collected for this payment type.
    e.g. Booking → Company 40%, Director Anwar 10%, Marketing 3%.
    These are deducted BEFORE commission is calculated.
    """
    _name = 'installment.payment.type.share'
    _description = 'Payment Type Distribution Share'
    _order = 'sequence, id'

    payment_type_id = fields.Many2one(
        'installment.payment.type',
        string='Payment Type',
        required=True,
        ondelete='cascade',
        index=True,
    )

    # Multi-company (v19.0.2.1.94): a share follows its payment type.
    company_id = fields.Many2one(
        'res.company', string='Company', related='payment_type_id.company_id',
        store=True, index=True, readonly=True)
    sequence = fields.Integer(default=10)
    beneficiary_type = fields.Selection([
        ('company', 'Company'),
        ('director', 'Director'),
        ('fund', 'Fund / Pool'),
        ('other', 'Other'),
    ], string='Type', required=True, default='company')
    beneficiary_partner_id = fields.Many2one(
        'res.partner',
        string='Beneficiary',
        help='The person, company, or fund that receives this share.',
    )
    account_id = fields.Many2one(
        'account.account',
        string='Credit Account',
        help='Account to credit when posting this distribution (e.g. Director Bonus payable account).',
        domain="[('account_type', 'not in', ['asset_receivable', 'liability_payable'])]",
    )
    percentage = fields.Float(
        string='Percentage %',
        required=True,
        digits='Commission Rate',
        help='Percentage of the payment amount that goes to this beneficiary.',
    )
    notes = fields.Char(string='Notes')

    currency_id = fields.Many2one(
        'res.currency',
        related='payment_type_id.currency_id',
        store=True,
        readonly=True,
    )

    @api.constrains('percentage')
    def _check_percentage(self):
        for rec in self:
            if rec.percentage <= 0 or rec.percentage > 100:
                raise ValidationError(_('Percentage must be between 0 and 100.'))
