# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError


class PaymentStructurePaymentWizard(models.TransientModel):
    _name = 'payment.structure.payment.wizard'
    _description = 'Payment Structure Payment Wizard (Upfront Payment Recording)'

    payment_structure_id = fields.Many2one(
        'installment.payment.structure',
        string='Payment Structure',
        required=True,
        readonly=True
    )
    partner_id = fields.Many2one(
        related='payment_structure_id.plan_id.partner_id',
        string='Customer',
        readonly=True
    )
    plan_id = fields.Many2one(
        related='payment_structure_id.plan_id',
        string='Installment Plan',
        readonly=True
    )
    payment_type_name = fields.Char(
        related='payment_structure_id.payment_type_name',
        string='Payment Type',
        readonly=True
    )

    # Payment Details
    payment_date = fields.Date(
        string='Payment Date',
        required=True,
        default=fields.Date.context_today
    )
    amount = fields.Monetary(
        string='Payment Amount',
        required=True
    )
    total_amount = fields.Monetary(
        related='payment_structure_id.amount',
        string='Total Amount',
        readonly=True
    )

    payment_method = fields.Selection(
        [
            ('cash', 'Cash'),
            ('bank_transfer', 'Bank Transfer'),
            ('check', 'Check'),
            ('credit_card', 'Credit Card'),
            ('bkash', 'bKash'),
            ('nagad', 'Nagad'),
            ('rocket', 'Rocket'),
            ('upay', 'Upay'),
            ('online', 'Online Payment'),
            ('other', 'Other')
        ],
        string='Payment Method',
        required=True,
        default='cash'
    )
    payment_reference = fields.Char(
        string='Payment Reference',
        help='Transaction ID, Check number, etc.'
    )
    journal_id = fields.Many2one(
        'account.journal',
        string='Payment Journal',
        required=True,
        domain="[('type', 'in', ['bank', 'cash'])]"
    )

    # Notes
    notes = fields.Text(
        string='Notes'
    )

    # Related fields
    currency_id = fields.Many2one(
        related='payment_structure_id.currency_id',
        readonly=True
    )
    company_id = fields.Many2one(
        related='payment_structure_id.company_id',
        readonly=True
    )

    @api.onchange('payment_method')
    def _onchange_payment_method(self):
        """Auto-select appropriate journal based on payment method"""
        if self.payment_method:
            # Map payment methods to journal types
            journal_type_map = {
                'cash': 'cash',
                'bank_transfer': 'bank',
                'check': 'bank',
                'credit_card': 'bank',
                'bkash': 'bank',
                'nagad': 'bank',
                'rocket': 'bank',
                'upay': 'bank',
                'online': 'bank',
                'other': 'cash',
            }

            journal_type = journal_type_map.get(self.payment_method, 'cash')

            # Find appropriate journal
            journal = self.env['account.journal'].search([
                ('type', '=', journal_type),
                ('company_id', '=', self.company_id.id),
            ], limit=1)

            if journal:
                self.journal_id = journal.id

    @api.onchange('amount')
    def _onchange_amount(self):
        """Validate payment amount"""
        if self.amount and self.total_amount:
            if self.amount > self.total_amount:
                return {
                    'warning': {
                        'title': _('Warning'),
                        'message': _('Payment amount (%.2f) exceeds total amount (%.2f).') % (
                            self.amount,
                            self.total_amount
                        )
                    }
                }
            if self.currency_id and self.currency_id.compare_amounts(self.amount, self.total_amount) != 0:
                return {
                    'warning': {
                        'title': _('Full Payment Required'),
                        'message': _('Upfront payment structures currently require the full outstanding amount.')
                    }
                }

    def action_confirm_payment(self):
        """
        Confirm and record the payment (Phase 3 - Hybrid Payment)
        Creates journal entry directly and reconciles with invoice
        """
        self.ensure_one()

        # Validate
        if self.amount <= 0:
            raise ValidationError(_('Payment amount must be greater than zero.'))

        if self.amount > self.total_amount:
            raise ValidationError(
                _('Payment amount (%.2f) cannot exceed total amount (%.2f).') % (
                    self.amount,
                    self.total_amount
                )
            )

        if self.currency_id.compare_amounts(self.amount, self.total_amount) != 0:
            raise ValidationError(_('Upfront payment structures currently require the full outstanding amount.'))

        # Prepare payment values for hybrid method (Phase 3)
        payment_vals = {
            'payment_date': self.payment_date,
            'amount': self.amount,
            'journal_id': self.journal_id.id,
            'payment_method': self.payment_method,
            'payment_reference': self.payment_reference or '',
            'notes': self.notes or '',
        }

        # Record payment using hybrid method (Phase 3 - creates journal entry directly)
        try:
            payment_move = self.payment_structure_id.action_record_payment_hybrid(payment_vals)
        except Exception as e:
            raise UserError(_('Failed to record payment: %s') % str(e))

        # Success notification and reload
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Payment Recorded'),
                'message': _('Payment recorded for %s! Journal Entry: %s') % (
                    self.payment_type_name,
                    payment_move.name
                ),
                'type': 'success',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.act_window_close',
                }
            }
        }
