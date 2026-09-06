# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError


class InstallmentPaymentWizard(models.TransientModel):
    _name = 'installment.payment.wizard'
    _description = 'Installment Payment Wizard'

    schedule_id = fields.Many2one(
        'installment.schedule',
        string='Installment Schedule',
        required=True,
        readonly=True
    )
    partner_id = fields.Many2one(
        related='schedule_id.partner_id',
        string='Customer',
        readonly=True
    )
    plan_id = fields.Many2one(
        related='schedule_id.plan_id',
        string='Installment Plan',
        readonly=True
    )
    installment_number = fields.Integer(
        related='schedule_id.installment_number',
        string='Installment #',
        readonly=True
    )
    due_date = fields.Date(
        related='schedule_id.due_date',
        string='Due Date',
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
        related='schedule_id.amount',
        string='Total Amount',
        readonly=True
    )
    paid_amount = fields.Monetary(
        related='schedule_id.paid_amount',
        string='Already Paid',
        readonly=True
    )
    remaining_amount = fields.Monetary(
        related='schedule_id.remaining_amount',
        string='Remaining Amount',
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

    # Late Fee
    late_fee = fields.Monetary(
        string='Late Fee',
        default=0.0
    )
    days_overdue = fields.Integer(
        related='schedule_id.days_overdue',
        string='Days Overdue',
        readonly=True
    )

    # Notes
    notes = fields.Text(
        string='Notes'
    )

    # Currency
    currency_id = fields.Many2one(
        related='schedule_id.currency_id',
        string='Currency',
        readonly=True
    )

    # Multi-month payment
    apply_to_multiple = fields.Boolean(
        string='Apply to Multiple Installments',
        default=False,
        help='If payment amount is more than current installment, distribute to next installments'
    )
    distribution_preview = fields.Text(
        string='Distribution Preview',
        compute='_compute_distribution_preview',
        readonly=True,
        help='Shows how the payment will be distributed across installments'
    )

    # ==================== COMPUTE METHODS ====================

    @api.depends('amount', 'late_fee', 'apply_to_multiple', 'schedule_id')
    def _compute_distribution_preview(self):
        """Show preview of how payment will be distributed"""
        for wizard in self:
            if not wizard.apply_to_multiple or wizard.amount <= 0:
                wizard.distribution_preview = ''
                continue

            preview_lines = []
            remaining_payment = wizard.amount - wizard.late_fee

            if wizard.late_fee:
                preview_lines.append(
                    f"Late fee: {wizard.late_fee:.2f} {wizard.currency_id.symbol} [FEE]"
                )

            # Get all unpaid schedules starting from current one
            unpaid_schedules = wizard.plan_id.installment_schedule_ids.filtered(
                lambda s: s.state != 'paid' and s.installment_number >= wizard.installment_number
            ).sorted('installment_number')

            for schedule in unpaid_schedules:
                if remaining_payment <= 0:
                    break

                schedule_remaining = schedule.remaining_amount
                payment_for_this = min(remaining_payment, schedule_remaining)
                remaining_payment -= payment_for_this

                status = 'FULL' if payment_for_this >= schedule_remaining else 'PARTIAL'
                preview_lines.append(
                    f"Installment #{schedule.installment_number}: {payment_for_this:.2f} {wizard.currency_id.symbol} [{status}]"
                )

            if remaining_payment > 0:
                preview_lines.append(f"\nExcess: {remaining_payment:.2f} {wizard.currency_id.symbol} (will not be applied)")

            wizard.distribution_preview = '\n'.join(preview_lines) if preview_lines else ''

    @api.onchange('late_fee')
    def _onchange_late_fee(self):
        """Add late fee to payment amount"""
        if self.late_fee > 0:
            self.amount = self.remaining_amount + self.late_fee

    # ==================== CONSTRAINT METHODS ====================

    @api.constrains('amount')
    def _check_amount(self):
        for wizard in self:
            if wizard.amount <= 0:
                raise ValidationError(_('Payment amount must be greater than zero.'))

            if wizard.apply_to_multiple:
                unpaid_schedules = wizard.plan_id.installment_schedule_ids.filtered(
                    lambda s: s.state != 'paid' and s.installment_number >= wizard.installment_number
                )
                max_amount = sum(unpaid_schedules.mapped('remaining_amount')) + wizard.late_fee
            else:
                max_amount = wizard.remaining_amount + wizard.late_fee

            if wizard.amount > max_amount:
                raise ValidationError(_('Payment amount cannot exceed remaining amount plus late fee.'))

    @api.constrains('payment_date')
    def _check_payment_date(self):
        for wizard in self:
            if wizard.payment_date > fields.Date.today():
                raise ValidationError(_('Payment date cannot be in the future.'))

    # ==================== ACTION METHODS ====================

    def action_confirm_payment(self):
        """
        Confirm and record the payment (Phase 3 - Hybrid Payment)
        Uses Odoo's account.payment with custom business logic
        """
        self.ensure_one()

        # If multi-month distribution is enabled
        if self.apply_to_multiple and self.amount > self.remaining_amount:
            return self._distribute_payment_to_installments()

        # Single installment payment
        # Validate
        if self.amount > self.remaining_amount + self.late_fee:
            raise UserError(_('Payment amount exceeds remaining amount.'))

        installment_amount = self.amount - self.late_fee
        if installment_amount < 0:
            raise UserError(_('Late fee cannot be greater than the payment amount.'))

        # Prepare payment values for hybrid method (Phase 3)
        payment_vals = {
            'amount': installment_amount,
            'late_fee_amount': self.late_fee,
            'payment_date': self.payment_date,
            'payment_method': self.payment_method,
            'payment_reference': self.payment_reference or '',
            'notes': self.notes or '',
        }

        # Record payment using hybrid method (Phase 3 - Odoo core + custom)
        try:
            payment_move = self.schedule_id.action_record_payment_hybrid(payment_vals)
        except Exception as e:
            raise UserError(_('Failed to record payment: %s') % str(e))

        # Note: Legacy receipt creation removed in v19.0.1.12.5
        # We now use journal entries directly (account.move) instead of account.payment
        # The journal entry itself is the official payment record

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Payment Recorded'),
                'message': _('Payment recorded! Journal Entry: %s') % payment_move.name,
                'type': 'success',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.act_window_close',
                }
            }
        }

    def _distribute_payment_to_installments(self):
        """
        Distribute payment across multiple installments (Phase 3 - Hybrid Payment)
        """
        self.ensure_one()

        remaining_payment = self.amount - self.late_fee
        late_fee_remaining = self.late_fee
        installments_paid = []

        # Get all unpaid schedules starting from current one
        unpaid_schedules = self.plan_id.installment_schedule_ids.filtered(
            lambda s: s.state != 'paid' and s.installment_number >= self.installment_number
        ).sorted('installment_number')

        for schedule in unpaid_schedules:
            if remaining_payment <= 0:
                break

            schedule_remaining = schedule.remaining_amount
            payment_for_this = min(remaining_payment, schedule_remaining)

            # Prepare payment values for hybrid method (Phase 3)
            payment_vals = {
                'amount': payment_for_this,
                'late_fee_amount': late_fee_remaining,
                'payment_date': self.payment_date,
                'payment_method': self.payment_method,
                'payment_reference': f"{self.payment_reference or ''} (Multi-month payment)",
                'notes': f"{self.notes or ''}\nPart of multi-month payment"
            }

            # Record payment using hybrid method (Phase 3 - Odoo core + custom)
            try:
                payment_move = schedule.action_record_payment_hybrid(payment_vals)

                # Note: Legacy receipt creation removed in v19.0.1.12.5
                # We now use journal entries directly (account.move) instead of account.payment

            except Exception as e:
                raise UserError(
                    _('Failed to record payment for installment #%s: %s') % (schedule.installment_number, str(e))
                )

            remaining_payment -= payment_for_this
            late_fee_remaining = 0.0
            installments_paid.append({
                'number': schedule.installment_number,
                'amount': payment_for_this,
                'status': 'paid' if payment_for_this >= schedule_remaining else 'partial'
            })

        # Create summary message
        summary_lines = [f"Multi-month payment of {self.amount} {self.currency_id.symbol} distributed:"]
        for item in installments_paid:
            status_text = 'PAID' if item['status'] == 'paid' else 'PARTIAL'
            summary_lines.append(f"  • Installment #{item['number']}: {item['amount']:.2f} [{status_text}]")

        if remaining_payment > 0:
            summary_lines.append(f"\n⚠ Excess amount: {remaining_payment:.2f} {self.currency_id.symbol} was not applied.")

        # Post message to plan
        self.plan_id.message_post(
            body='<br/>'.join(summary_lines),
            subject=_('Multi-Month Payment Recorded')
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Multi-Month Payment Recorded'),
                'message': _('%d installments updated with total payment of %s %s') % (
                    len(installments_paid),
                    self.amount,
                    self.currency_id.symbol
                ),
                'type': 'success',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.act_window_close',
                }
            }
        }

    def action_mark_as_paid(self):
        """Quick action to mark as fully paid"""
        self.ensure_one()

        self.amount = self.remaining_amount
        return self.action_confirm_payment()
