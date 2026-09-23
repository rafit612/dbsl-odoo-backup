# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class InstallmentScheduleHybridPayment(models.Model):
    """
    Phase 3: Hybrid Payment Recording

    This extends installment.schedule with methods to record payments using Odoo's core
    account.payment model while maintaining custom business logic (commission, SMS, etc.)
    """
    _inherit = 'installment.schedule'

    # Payment tracking fields
    payment_ids = fields.One2many(
        'account.payment',
        'installment_schedule_id',
        string='Payments',
        readonly=True,
        help='Legacy Odoo payments linked to this installment'
    )
    payment_move_ids = fields.One2many(
        'account.move',
        'installment_schedule_id',
        string='Payment Journal Entries',
        readonly=True,
        domain=[('move_type', '=', 'entry')],
        help='Journal entries created by the hybrid payment flow'
    )
    payment_count = fields.Integer(
        string='Payment Count',
        compute='_compute_payment_count'
    )

    @api.depends('payment_ids', 'payment_move_ids')
    def _compute_payment_count(self):
        """Count legacy payments and direct journal-entry payments."""
        for record in self:
            record.payment_count = len(record.payment_ids) + len(record.payment_move_ids)

    def action_view_payments(self):
        """View all payments for this installment"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Payment Journal Entries for Installment #%s') % self.installment_number,
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('installment_schedule_id', '=', self.id)],
            'context': {
                'default_installment_schedule_id': self.id,
                'default_installment_plan_id': self.plan_id.id,
                'default_move_type': 'entry',
            },
        }

    def action_record_payment_hybrid(self, payment_vals):
        """
        Record payment using Odoo core (Phase 3 - Hybrid Payment)
        Uses account.payment.register wizard for proper Odoo 19 workflow

        :param payment_vals: dict with payment details
        :return: account.payment record
        """
        self.ensure_one()

        # Validate payment amount. ``amount`` is the receivable portion for the
        # installment invoice; late fees are posted separately to income.
        amount = payment_vals.get('amount', 0)
        late_fee_amount = payment_vals.get('late_fee_amount', 0.0)
        total_cash_amount = amount + late_fee_amount
        if total_cash_amount <= 0:
            raise UserError(_('Payment amount must be greater than zero.'))

        if amount > self.remaining_amount:
            raise UserError(
                _('Payment amount (%(amount)s) cannot exceed remaining amount (%(remaining)s).')
                % {'amount': amount, 'remaining': self.remaining_amount}
            )

        # Create invoice if it doesn't exist yet
        invoice = self.invoice_id
        if not invoice:
            try:
                invoice = self._create_invoice()
            except Exception as e:
                raise UserError(_('Failed to create invoice: %s') % str(e))

        if invoice.state == 'draft':
            invoice.action_post()

        if invoice.state != 'posted':
            raise UserError(_('Invoice must be posted before recording payment.'))

        # Get payment journal (bank or cash)
        journal = self._get_payment_journal(payment_vals.get('payment_method', 'cash'))

        # Build reference
        ref = f'{self.plan_id.name} - Installment #{self.installment_number}'
        if payment_vals.get('payment_reference'):
            ref += f' - {payment_vals["payment_reference"]}'

        # Get accounts for journal entry (ensure correct company)
        # Try to get from partner first
        if self.partner_id:
            receivable_account = self.partner_id.with_company(self.company_id).property_account_receivable_id

            # If account exists but wrong company, search for correct one
            if receivable_account and hasattr(receivable_account, 'company_id') and receivable_account.company_id.id != self.company_id.id:
                receivable_account = False
        else:
            receivable_account = False

        # If no account found, search by company
        if not receivable_account:
            receivable_account = self.env['account.account'].search([
                ('account_type', '=', 'asset_receivable'),
                '|', ('company_ids', '=', False), ('company_ids', 'in', [self.company_id.id]),
            ], limit=1)

        if not receivable_account:
            raise UserError(_('No receivable account found for company %s.') % self.company_id.name)

        # Get journal's default account (cash/bank account)
        # Odoo 20 moved the outstanding accounts off res.company onto each
        # journal's payment method lines.
        if journal.type == 'cash':
            liquidity_account = (
                journal.default_account_id
                or journal.outbound_payment_method_line_ids.payment_account_id[:1]
            )
        else:  # bank
            liquidity_account = (
                journal.default_account_id
                or journal.inbound_payment_method_line_ids.payment_account_id[:1]
            )

        if not liquidity_account:
            raise UserError(_('Payment journal %s does not have a default account configured.') % journal.name)

        line_ids = [
            # Debit: Bank/Cash (increase asset)
            (0, 0, {
                'name': ref,
                'account_id': liquidity_account.id,
                'debit': total_cash_amount,
                'credit': 0.0,
                'partner_id': self.partner_id.id,
                # Odoo 19: analytic_distribution cannot be NULL/False.
                'analytic_distribution': {},
            }),
        ]

        if amount:
            line_ids.append((0, 0, {
                'name': ref,
                'account_id': receivable_account.id,
                'debit': 0.0,
                'credit': amount,
                'partner_id': self.partner_id.id,
                'analytic_distribution': {},
            }))

        if late_fee_amount:
            late_fee_account = self._get_late_fee_income_account()
            line_ids.append((0, 0, {
                'name': _('%s - Late Fee') % ref,
                'account_id': late_fee_account.id,
                'debit': 0.0,
                'credit': late_fee_amount,
                'partner_id': self.partner_id.id,
                'analytic_distribution': {},
            }))

        # Create payment journal entry directly (Odoo 19 compatible)
        payment_move_vals = {
            'move_type': 'entry',
            'journal_id': journal.id,
            'date': payment_vals.get('payment_date', fields.Date.today()),
            'ref': ref,
            'partner_id': self.partner_id.id,
            'company_id': self.company_id.id,
            'installment_schedule_id': self.id,
            'line_ids': line_ids,
        }

        # Create and post the payment journal entry
        payment_move = self.env['account.move'].create(payment_move_vals)
        payment_move.action_post()

        # Reconcile with invoice. Do not update the schedule if reconciliation
        # fails; otherwise operations and accounting drift apart.
        if amount:
            self._reconcile_move_with_invoice(payment_move, invoice)

        # Update installment schedule state (custom business logic)
        new_paid_amount = self.paid_amount + amount
        invoice.invalidate_recordset(['payment_state', 'amount_residual'])
        currency = invoice.currency_id or self.currency_id
        is_schedule_fully_paid = self.currency_id.compare_amounts(new_paid_amount, self.amount) >= 0
        invoice_operationally_paid = (
            invoice.payment_state == 'paid'
            or (
                invoice.payment_state == 'in_payment'
                and currency.compare_amounts(invoice.amount_residual, 0.0) <= 0
            )
        )
        if amount and is_schedule_fully_paid and not invoice_operationally_paid:
            raise UserError(_('Payment was posted but invoice %s is not fully settled.') % invoice.name)

        update_vals = {
            'paid_amount': new_paid_amount,
            'paid_date': payment_vals.get('payment_date', fields.Date.today()),
        }
        if late_fee_amount:
            update_vals['late_fee'] = self.late_fee + late_fee_amount

        # Update state based on payment
        if new_paid_amount >= self.amount:
            update_vals['state'] = 'paid'
        elif new_paid_amount > 0:
            update_vals['state'] = 'partial'

        self.write(update_vals)

        # Custom business logic integrations
        self._post_payment_actions_move(payment_move, payment_vals)

        return payment_move

    def _get_late_fee_income_account(self):
        """Return an income account for late fee revenue in the schedule company."""
        self.ensure_one()

        accounts = self.env['account.account'].search([
            ('account_type', '=', 'income'),
            ('active', '=', True),
            '|',
                ('company_ids', '=', False),
                ('company_ids', 'in', [self.company_id.id]),
        ])
        account = accounts.filtered(
            lambda acc: 'late' in (acc.name or '').lower() or 'late' in (acc.code or '').lower()
        )[:1]

        if not account:
            account = accounts[:1]

        if not account:
            raise UserError(_('No income account found to record late fees for company %s.') % self.company_id.name)

        return account

    def _get_payment_journal(self, payment_method):
        """
        Get appropriate payment journal based on payment method

        :param payment_method: Payment method code
        :return: account.journal record
        """
        # MFS methods first try their dedicated journal (created by the
        # post-init hook) so bKash/Nagad/Rocket/Upay payments don't all land
        # in the generic bank journal.
        journal_code_map = {
            'bkash': 'BKASH',
            'nagad': 'NAGAD',
            'rocket': 'ROCKT',
            'upay': 'UPAY',
        }
        journal = self.env['account.journal'].browse()
        journal_code = journal_code_map.get(payment_method)
        if journal_code:
            journal = self.env['account.journal'].search([
                ('code', '=', journal_code),
                ('company_id', '=', self.company_id.id),
            ], limit=1)

        # Map payment methods to journal types
        journal_type_map = {
            'cash': 'cash',
            'bank_transfer': 'bank',
            'check': 'bank',
            'credit_card': 'bank',
            'bkash': 'cash',  # MFS journals are created as cash journals
            'nagad': 'cash',
            'rocket': 'cash',
            'upay': 'cash',
            'online': 'bank',
            'other': 'bank',
        }

        journal_type = journal_type_map.get(payment_method, 'bank')

        # Search for appropriate journal
        if not journal:
            journal = self.env['account.journal'].search([
                ('type', '=', journal_type),
                ('company_id', '=', self.company_id.id),
            ], limit=1)

        if not journal:
            # Fallback to any bank or cash journal
            journal = self.env['account.journal'].search([
                ('type', 'in', ['bank', 'cash']),
                ('company_id', '=', self.company_id.id),
            ], limit=1)

        if not journal:
            raise UserError(
                _('No payment journal found for company %s. Please create a bank or cash journal.')
                % self.company_id.name
            )

        return journal

    def _reconcile_payment_with_invoice(self, payment, invoice):
        """
        Auto-reconcile payment with invoice using Odoo core (Phase 3)
        NOTE: In Odoo 19, this is usually done automatically via reconciled_invoice_ids

        :param payment: account.payment record
        :param invoice: account.move record
        """
        # In Odoo 19, reconciliation happens automatically when payment is posted
        # This method is kept for manual reconciliation if needed

        if not payment or not invoice:
            return

        # Make sure both are posted
        if payment.state != 'posted' or invoice.state != 'posted':
            return

        # Get the move created by the payment (Odoo 19 uses move_id)
        if not hasattr(payment, 'move_id') or not payment.move_id:
            return

        # Get receivable lines from invoice
        invoice_receivable_lines = invoice.line_ids.filtered(
            lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled
        )

        # Get payment lines from the payment's journal entry
        payment_lines = payment.move_id.line_ids.filtered(
            lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled
        )

        # Reconcile if lines found
        if invoice_receivable_lines and payment_lines:
            try:
                (invoice_receivable_lines + payment_lines).reconcile()
            except Exception:
                # Reconciliation might fail if already reconciled, ignore
                pass

    def _post_payment_actions(self, payment, payment_vals):
        """
        Execute custom business logic after payment is recorded

        :param payment: account.payment record
        :param payment_vals: Original payment values dict
        """
        self.ensure_one()

        # 1. Auto-approve commissions (custom feature)
        if self.state == 'paid':
            self._auto_approve_commissions()

        # 2. Send SMS notification (custom feature)
        self._send_payment_sms_notification(payment, payment_vals)

        # 3. Check plan completion (custom feature)
        if self.state == 'paid':
            self._check_plan_completion()

        # 4. Post message to plan chatter
        message_body = _(
            'Payment recorded for Installment #%(number)s via Odoo Payment\n'
            'Payment: %(payment_name)s\n'
            'Amount: %(amount)s %(currency)s\n'
            'Method: %(method)s\n'
            'Reference: %(ref)s'
        ) % {
            'number': self.installment_number,
            'payment_name': payment.name,
            'amount': payment.amount,
            'currency': self.currency_id.symbol,
            'method': payment_vals.get('payment_method', 'N/A'),
            'ref': payment_vals.get('payment_reference', 'N/A'),
        }

        self.plan_id.message_post(
            body=message_body,
            subject=_('Payment Recorded (Hybrid)')
        )

    def _send_payment_sms_notification(self, payment, payment_vals):
        """
        Send SMS notification for payment received (custom feature)

        :param payment: account.payment record
        :param payment_vals: Payment values dict
        """
        try:
            phone_number = self.partner_id.phone or getattr(self.partner_id, 'mobile', False)
            if not phone_number:
                return

            # Use SMS template
            sms_template = self.env.ref(
                'installment_management.sms_template_payment_received',
                raise_if_not_found=False
            )

            if sms_template:
                # Render SMS body
                sms_body = sms_template._render_field('body', [self.id])[self.id]

                # Send SMS
                self._message_sms(
                    body=sms_body,
                    partner_ids=self.partner_id.ids
                )

        except Exception as e:
            # Don't fail payment recording if SMS fails
            self.plan_id.message_post(
                body=_('Failed to send payment SMS: %s') % str(e),
                message_type='notification'
            )

    def action_reconcile_invoice(self):
        """Manually reconcile payment with invoice if needed"""
        self.ensure_one()

        if not self.invoice_id:
            raise UserError(_('No invoice found for this installment.'))

        if not self.payment_move_ids and not self.payment_ids:
            raise UserError(_('No payment journal entries found for this installment.'))

        # Prefer the direct journal entries created by the current hybrid flow.
        payment_move = self.payment_move_ids[-1] if self.payment_move_ids else False

        if self.invoice_id.payment_state in ['paid', 'in_payment']:
            raise UserError(_('Invoice is already reconciled.'))

        # Reconcile
        if payment_move:
            self._reconcile_move_with_invoice(payment_move, self.invoice_id)
        else:
            self._reconcile_payment_with_invoice(self.payment_ids[-1], self.invoice_id)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Payment reconciled with invoice.'),
                'type': 'success',
            }
        }


    def _reconcile_move_with_invoice(self, payment_move, invoice):
        """
        Reconcile payment journal entry with invoice (Phase 3 - Direct journal entry approach)

        :param payment_move: account.move record (payment journal entry)
        :param invoice: account.move record (invoice)
        """
        if not payment_move or not invoice:
            return

        # Make sure both are posted
        if payment_move.state != 'posted' or invoice.state != 'posted':
            return

        # Get receivable lines from invoice
        invoice_receivable_lines = invoice.line_ids.filtered(
            lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled
        )

        # Get payment lines from the payment journal entry
        payment_receivable_lines = payment_move.line_ids.filtered(
            lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled
        )

        if not invoice_receivable_lines:
            currency = invoice.currency_id or self.currency_id
            if invoice.payment_state in ['paid', 'in_payment'] and currency.compare_amounts(invoice.amount_residual, 0.0) <= 0:
                return
            raise UserError(_('No open receivable line found on invoice %s.') % invoice.name)

        if not payment_receivable_lines:
            raise UserError(_('No receivable payment line found on journal entry %s.') % payment_move.name)

        try:
            (invoice_receivable_lines + payment_receivable_lines).reconcile()
        except Exception as e:
            raise UserError(_('Failed to reconcile payment with invoice %s: %s') % (invoice.name, str(e)))

    def _post_payment_actions_move(self, payment_move, payment_vals):
        """
        Execute custom business logic after payment journal entry is created

        :param payment_move: account.move record (payment journal entry)
        :param payment_vals: Original payment values dict
        """
        self.ensure_one()

        # 1. Auto-approve commissions (custom feature)
        if self.state == 'paid':
            self._auto_approve_commissions()

        # 2. Send SMS notification (custom feature)
        self._send_payment_sms_notification_move(payment_move, payment_vals)

        # 3. Check plan completion (custom feature)
        if self.state == 'paid':
            self._check_plan_completion()

        # 4. Post message to plan chatter
        message_body = _(
            'Payment recorded for Installment #%(number)s\n'
            'Journal Entry: %(move_name)s\n'
            'Amount: %(amount)s %(currency)s\n'
            'Method: %(method)s\n'
            'Reference: %(ref)s'
        ) % {
            'number': self.installment_number,
            'move_name': payment_move.name,
            'amount': sum(payment_move.line_ids.filtered(lambda l: l.debit > 0).mapped('debit')),
            'currency': self.currency_id.symbol,
            'method': payment_vals.get('payment_method', 'N/A'),
            'ref': payment_vals.get('payment_reference', 'N/A'),
        }

        self.plan_id.message_post(
            body=message_body,
            subject=_('Payment Recorded (Direct Journal Entry)')
        )

    def _send_payment_sms_notification_move(self, payment_move, payment_vals):
        """
        Send SMS notification for payment received (for journal entry payments)

        :param payment_move: account.move record (payment journal entry)
        :param payment_vals: Payment values dict
        """
        try:
            phone_number = self.partner_id.phone or getattr(self.partner_id, 'mobile', False)
            if not phone_number:
                return

            # Use SMS template
            sms_template = self.env.ref(
                'installment_management.sms_template_payment_received',
                raise_if_not_found=False
            )

            if sms_template:
                # Render SMS body
                sms_body = sms_template._render_field('body', [self.id])[self.id]

                # Send SMS
                self._message_sms(
                    body=sms_body,
                    partner_ids=self.partner_id.ids
                )

        except Exception as e:
            # Don't fail payment recording if SMS fails
            self.plan_id.message_post(
                body=_('Failed to send payment SMS: %s') % str(e),
                message_type='notification'
            )


class AccountPayment(models.Model):
    """Extend account.payment to link with installment schedules (Phase 3)"""
    _inherit = 'account.payment'

    installment_schedule_id = fields.Many2one(
        'installment.schedule',
        string='Installment Schedule',
        readonly=True,
        ondelete='restrict',
        help='Link to installment schedule if this payment is for an installment'
    )
    installment_plan_id = fields.Many2one(
        'installment.plan',
        string='Installment Plan',
        readonly=True,
        ondelete='restrict',
        help='Link to installment plan if this payment is for an installment'
    )

    def action_view_installment_schedule(self):
        """View installment schedule from payment"""
        self.ensure_one()

        if not self.installment_schedule_id:
            raise UserError(_('This payment is not linked to an installment schedule.'))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Installment Schedule'),
            'res_model': 'installment.schedule',
            'res_id': self.installment_schedule_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_installment_plan(self):
        """View installment plan from payment"""
        self.ensure_one()

        if not self.installment_plan_id:
            raise UserError(_('This payment is not linked to an installment plan.'))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Installment Plan'),
            'res_model': 'installment.plan',
            'res_id': self.installment_plan_id.id,
            'view_mode': 'form',
            'target': 'current',
        }
