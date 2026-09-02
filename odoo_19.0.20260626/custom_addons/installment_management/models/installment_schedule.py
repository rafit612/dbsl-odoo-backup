# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError


class InstallmentSchedule(models.Model):
    _name = 'installment.schedule'
    _description = 'Installment Schedule'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'due_date, installment_number'
    _rec_name = 'display_name'

    _plan_state_idx = models.Index('(plan_id, state)')
    _due_date_state_idx = models.Index('(due_date, state)')

    plan_id = fields.Many2one(
        'installment.plan',
        string='Installment Plan',
        required=True,
        ondelete='cascade',
        index=True
    )
    installment_number = fields.Integer(
        string='Installment #',
        required=True,
        readonly=True
    )
    display_name = fields.Char(
        string='Name',
        compute='_compute_display_name',
        store=True
    )

    # Customer Information
    partner_id = fields.Many2one(
        related='plan_id.partner_id',
        string='Customer',
        readonly=True,
        store=True
    )

    # Schedule Details
    due_date = fields.Date(
        string='Due Date',
        required=True,
        readonly=True,
        index=True
    )
    amount = fields.Monetary(
        string='Installment Amount',
        required=True,
        readonly=True
    )
    principal_amount = fields.Monetary(
        string='Principal Amount',
        readonly=True,
        help='Principal portion of this installment'
    )
    interest_amount = fields.Monetary(
        string='Interest Amount',
        readonly=True,
        help='Interest portion of this installment'
    )

    # Payment Details
    paid_amount = fields.Monetary(
        string='Paid Amount',
        default=0.0,
        readonly=True
    )
    paid_date = fields.Date(
        string='Payment Date',
        readonly=True
    )
    remaining_amount = fields.Monetary(
        string='Remaining Amount',
        compute='_compute_remaining_amount',
        store=True
    )

    # Late Payment
    late_fee = fields.Monetary(
        string='Late Fee',
        default=0.0,
        help='Additional fee for late payment'
    )
    late_fee_forgiven = fields.Boolean(
        string='Penalty Forgiven',
        default=False,
        help='Indicates if penalty was forgiven by manager'
    )
    forgiveness_reason = fields.Text(string='Forgiveness Reason')
    forgiven_by = fields.Many2one('res.users', string='Forgiven By', readonly=True)
    forgiven_date = fields.Date(string='Forgiven Date', readonly=True)
    days_overdue = fields.Integer(
        string='Days Overdue',
        compute='_compute_days_overdue',
        # NOT stored: the value depends on today's date, so a stored compute
        # would freeze at whatever it was when state/due_date last changed
        # (penalties were being calculated on that stale snapshot).
    )

    # Status
    state = fields.Selection(
        [
            ('pending', 'Pending'),
            ('overdue', 'Overdue'),
            ('partial', 'Partially Paid'),
            ('paid', 'Paid')
        ],
        string='Status',
        default='pending',
        required=True,
        readonly=True,
        index=True
    )

    # Payment References
    payment_reference = fields.Char(
        string='Payment Reference',
        help='Payment transaction reference'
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
        string='Payment Method'
    )

    # Notes
    notes = fields.Text(
        string='Notes'
    )

    # Currency and Company
    currency_id = fields.Many2one(
        related='plan_id.currency_id',
        string='Currency',
        readonly=True
    )
    company_id = fields.Many2one(
        related='plan_id.company_id',
        string='Company',
        readonly=True
    )

    # Invoice Link
    invoice_id = fields.Many2one(
        'account.move',
        string='Invoice',
        readonly=True,
        copy=False,
        ondelete='set null',
        help='Invoice generated for this installment'
    )

    # SMS Tracking (one SMS per month only)
    sms_reminder_sent = fields.Boolean(
        string='SMS Reminder Sent',
        default=False,
        help='Track if SMS reminder has been sent this month'
    )
    sms_reminder_date = fields.Date(
        string='SMS Reminder Date',
        readonly=True,
        help='Date when SMS reminder was sent'
    )
    sms_overdue_sent = fields.Boolean(
        string='SMS Overdue Sent',
        default=False,
        help='Track if overdue SMS has been sent this month'
    )
    sms_overdue_date = fields.Date(
        string='SMS Overdue Date',
        readonly=True,
        help='Date when overdue SMS was sent'
    )

    # ==================== COMPUTE METHODS ====================

    @api.depends('plan_id.name', 'installment_number')
    def _compute_display_name(self):
        for record in self:
            if record.plan_id and record.installment_number:
                record.display_name = f"{record.plan_id.name} - Installment #{record.installment_number}"
            else:
                record.display_name = _('New Schedule')

    @api.depends('amount', 'paid_amount')
    def _compute_remaining_amount(self):
        for record in self:
            record.remaining_amount = max(record.amount - record.paid_amount, 0.0)

    @api.depends('due_date', 'state')
    def _compute_days_overdue(self):
        today = fields.Date.today()
        for record in self:
            if record.state in ['pending', 'overdue', 'partial'] and record.due_date:
                if record.due_date < today:
                    record.days_overdue = (today - record.due_date).days
                else:
                    record.days_overdue = 0
            else:
                record.days_overdue = 0

    # ==================== ACTION METHODS ====================

    def action_record_payment(self):
        """Open wizard to record payment"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Record Payment'),
            'res_model': 'installment.payment.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_schedule_id': self.id,
                'default_amount': self.remaining_amount,
                'default_payment_date': fields.Date.today(),
            }
        }

    def action_send_reminder(self):
        """Send payment reminder SMS"""
        self.ensure_one()

        # Send SMS reminder
        try:
            phone_number = self.partner_id.phone if self.partner_id.phone else False

            if phone_number:
                sms_template = self.env.ref('installment_management.sms_template_payment_reminder',
                                            raise_if_not_found=False)
                if sms_template:
                    # Render the template body
                    sms_body = sms_template._render_field('body', [self.id])[self.id]

                    # Send SMS
                    self._message_sms(
                        body=sms_body,
                        partner_ids=self.partner_id.ids,
                    )

                    self.plan_id.message_post(
                        body=_('SMS reminder sent to %s (%s) for Installment #%s') % (
                            self.partner_id.name,
                            phone_number,
                            self.installment_number
                        )
                    )

                    return {
                        'type': 'ir.actions.client',
                        'tag': 'display_notification',
                        'params': {
                            'title': _('SMS Sent'),
                            'message': _('Payment reminder SMS sent successfully!'),
                            'type': 'success',
                        }
                    }
                else:
                    raise UserError(_('SMS template not found. Please check your configuration.'))
            else:
                raise UserError(_('Customer has no phone number configured.'))

        except Exception as e:
            self.plan_id.message_post(
                body=_('Failed to send SMS: %s') % str(e),
                message_type='notification'
            )
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Error'),
                    'message': _('Failed to send SMS: %s') % str(e),
                    'type': 'danger',
                }
            }

    def action_create_invoice(self):
        """Create invoice for this installment"""
        self.ensure_one()

        if self.invoice_id:
            raise UserError(_('Invoice already exists for this installment: %s') % self.invoice_id.name)

        if self.state == 'paid':
            raise UserError(_('Cannot create invoice for already paid installment.'))

        invoice = self._create_invoice()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Installment Invoice'),
            'res_model': 'account.move',
            'res_id': invoice.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_invoice(self):
        """View linked invoice"""
        self.ensure_one()

        if not self.invoice_id:
            raise UserError(_('No invoice linked to this installment.'))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Invoice'),
            'res_model': 'account.move',
            'res_id': self.invoice_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    # ==================== PRIVATE METHODS ====================

    def _create_invoice(self):
        """
        Create invoice for this installment using Odoo core methods (Phase 2 refactored)
        """
        self.ensure_one()

        if self.invoice_id:
            return self.invoice_id

        # Get product using helper method from plan (Phase 2)
        product = self.plan_id._get_or_create_service_product('Installment Payment Service')

        # Prepare invoice line using helper method from plan (Phase 2)
        invoice_line_vals = self.plan_id._prepare_invoice_line_vals(
            description=f'Installment #{self.installment_number} - {self.plan_id.name}',
            product=product,
            amount=self.amount
        )

        # Create invoice using Odoo's standard account.move.create() (Phase 2)
        invoice_vals = {
            'partner_id': self.partner_id.id,
            'move_type': 'out_invoice',
            'company_id': self.company_id.id,
            'invoice_date': fields.Date.today(),
            'invoice_date_due': self.due_date,
            'installment_plan_id': self.plan_id.id,
            'installment_schedule_id': self.id,
            'is_down_payment_invoice': False,
            'ref': f'{self.plan_id.name}/INS-{self.installment_number:02d}',
            'invoice_payment_term_id': False,
            'narration': f'Installment #{self.installment_number} of {self.plan_id.installment_months} '
                        f'for Plan: {self.plan_id.name}\nDue Date: {self.due_date}',
            'invoice_line_ids': [(0, 0, invoice_line_vals)],
        }

        # Set fiscal position if partner has one (Odoo standard)
        if self.partner_id.property_account_position_id:
            invoice_vals['fiscal_position_id'] = self.partner_id.property_account_position_id.id

        # Use Odoo core invoice creation (Phase 2)
        invoice = self.env['account.move'].create(invoice_vals)

        # Link invoice to schedule
        self.write({'invoice_id': invoice.id})

        # Post message to plan
        self.plan_id.message_post(
            body=_('Invoice %s created for Installment #%s') % (invoice.name or 'Draft', self.installment_number),
            subject=_('Invoice Created')
        )

        return invoice

    def _check_plan_completion(self):
        """Check if all installments are paid and update plan status"""
        self.ensure_one()

        unpaid_schedules = self.plan_id.installment_schedule_ids.filtered(
            lambda s: s.state != 'paid'
        )

        if not unpaid_schedules:
            self.plan_id.write({'state': 'completed'})
            self.plan_id.message_post(
                body=_('All installments have been paid. Plan marked as completed.'),
                subject=_('Installment Plan Completed')
            )

    def record_payment(self, amount, payment_date, payment_method, payment_reference, notes=''):
        """Record a payment for this installment"""
        self.ensure_one()

        if amount <= 0:
            raise UserError(_('Payment amount must be greater than zero.'))

        if amount > self.remaining_amount:
            raise UserError(_('Payment amount cannot exceed remaining amount.'))

        # Create invoice if it doesn't exist
        invoice = None
        if not self.invoice_id:
            try:
                invoice = self._create_invoice()
            except Exception as e:
                raise UserError(_('Failed to create invoice: %s') % str(e))

        # Update payment details
        new_paid_amount = self.paid_amount + amount

        vals = {
            'paid_amount': new_paid_amount,
            'paid_date': payment_date,
            'payment_method': payment_method,
            'payment_reference': payment_reference,
            'notes': notes,
        }

        # Update state
        if new_paid_amount >= self.amount:
            vals['state'] = 'paid'
        elif new_paid_amount > 0:
            vals['state'] = 'partial'

        self.write(vals)

        # Post message
        message_body = _('Payment recorded for Installment #%s\nAmount: %s %s\nMethod: %s\nReference: %s') % (
            self.installment_number,
            amount,
            self.currency_id.symbol,
            dict(self._fields['payment_method'].selection).get(payment_method, ''),
            payment_reference or ''
        )

        if invoice:
            message_body += _('\nInvoice %s created') % invoice.name

        self.plan_id.message_post(
            body=message_body,
            subject=_('Payment Recorded')
        )

        # Check plan completion
        if vals.get('state') == 'paid':
            self._check_plan_completion()

    def _auto_approve_commissions(self):
        """
        Auto-approve pending commission records when installment payment is received
        Commission is only approved when actual payment is made
        """
        self.ensure_one()

        # Get commission configuration
        config = self.env['commission.config'].get_active_config()

        # Find pending commission records tied to this paid invoice/schedule.
        # Avoid approving future-installment commissions just because one
        # schedule was collected.
        commission_domain = [
            ('installment_plan_id', '=', self.plan_id.id),
            ('state', '=', 'pending'),
        ]
        if self.invoice_id:
            commission_domain.append(('invoice_id', '=', self.invoice_id.id))
        else:
            commission_domain.append(('installment_schedule_id', '=', self.id))

        pending_commissions = self.env['commission.record'].search(commission_domain)

        if pending_commissions:
            # Auto-approve all pending commissions
            approved_count = 0
            for commission in pending_commissions:
                try:
                    # Link this installment schedule and invoice to the commission
                    commission.write({
                        'installment_schedule_id': self.id,
                        'invoice_id': self.invoice_id.id if self.invoice_id else False,
                    })

                    # Approve the commission
                    commission.action_approve()
                    approved_count += 1

                    # Send SMS notification if enabled
                    if config and config.send_commission_sms:
                        self._send_commission_approval_sms(commission)

                except Exception as e:
                    # Log error but don't stop the process
                    commission.message_post(
                        body=_('Auto-approval failed: %s') % str(e),
                        subject=_('Commission Auto-Approval Error')
                    )

            if approved_count > 0:
                # Post message in installment plan
                self.plan_id.message_post(
                    body=_('Auto-approved %d commission record(s) after payment received for Installment #%s') % (
                        approved_count,
                        self.installment_number
                    ),
                    subject=_('Commissions Auto-Approved')
                )

    def _send_commission_approval_sms(self, commission):
        """Send SMS notification when commission is auto-approved"""
        employee = commission.employee_id
        phone = employee.mobile_phone or employee.work_phone or employee.private_phone

        if not phone:
            return

        message = _(
            'Dear %s, Your commission of %s %s has been approved after payment received for %s. '
            'You can now request withdrawal. Thank you!'
        ) % (
            employee.name,
            commission.commission_amount,
            commission.currency_id.symbol,
            self.plan_id.name
        )

        # Log SMS
        partner_id = False
        if employee.work_contact_id:
            partner_id = employee.work_contact_id.id
        elif employee.user_partner_id:
            partner_id = employee.user_partner_id.id

        self.env['installment.sms.log'].create({
            'partner_id': partner_id,
            'phone_number': phone,
            'message': message,
            'sms_type': 'commission_earned',
            'state': 'sent',
        })

    # ==================== CRON METHODS ====================

    @api.model
    def _cron_update_overdue_status(self):
        """Update status of overdue installments"""
        today = fields.Date.today()

        overdue_schedules = self.search([
            ('state', '=', 'pending'),
            ('due_date', '<', today)
        ])

        overdue_schedules.write({'state': 'overdue'})
    def action_forgive_penalty(self):
        """Forgive late fee penalty"""
        self.ensure_one()

        if self.late_fee <= 0:
            raise UserError(_('No penalty to forgive.'))

        if self.late_fee_forgiven:
            raise UserError(_('Penalty has already been forgiven.'))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Forgive Penalty'),
            'res_model': 'installment.forgive.penalty.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_schedule_id': self.id},
        }

    def apply_penalty(self):
        """Apply penalty based on configuration"""
        self.ensure_one()

        if self.state not in ['overdue', 'partial']:
            return

        if self.late_fee_forgiven:
            return

        # Find applicable penalty config
        penalty_config = self.env['installment.penalty.config'].search([
            ('active', '=', True),
            ('company_id', '=', self.company_id.id),
            '|',
            ('apply_to_duration', '=', 'all'),
            ('apply_to_duration', '=', str(self.plan_id.installment_months))
        ], limit=1, order='sequence')

        if penalty_config:
            penalty = penalty_config.calculate_penalty(self.amount, self.days_overdue)
            self.write({'late_fee': penalty})

    @api.model
    def _cron_calculate_penalties(self):
        """Cron job to calculate and apply penalties"""
        overdue_schedules = self.search([
            ('state', 'in', ['overdue', 'partial']),
            ('late_fee_forgiven', '=', False)
        ])

        for schedule in overdue_schedules:
            schedule.apply_penalty()

    @api.model
    def _cron_send_sms_reminders(self):
        """Cron job to send SMS reminders 7 days before due date (once per month only)"""
        from datetime import timedelta

        reminder_date = fields.Date.today() + timedelta(days=7)
        current_month = fields.Date.today().replace(day=1)

        # Find schedules due in 7 days that haven't received SMS this month
        upcoming_schedules = self.search([
            ('state', '=', 'pending'),
            ('due_date', '=', reminder_date),
            '|',
            ('sms_reminder_sent', '=', False),
            ('sms_reminder_date', '<', current_month)  # Allow resend if last sent was previous month
        ])

        sms_template = self.env.ref('installment_management.sms_template_payment_reminder', raise_if_not_found=False)
        if not sms_template:
            return

        for schedule in upcoming_schedules:
            # Check if customer has mobile number
            if not schedule.partner_id.phone:
                continue

            try:
                # Render and send SMS
                sms_body = sms_template._render_field('body', [schedule.id])[schedule.id]
                schedule._message_sms(body=sms_body, partner_ids=schedule.partner_id.ids)

                # Mark as sent
                schedule.write({
                    'sms_reminder_sent': True,
                    'sms_reminder_date': fields.Date.today()
                })

                # Log in chatter
                schedule.plan_id.message_post(
                    body=_('SMS reminder sent to %s for installment #%s') % (
                        schedule.partner_id.name,
                        schedule.installment_number
                    )
                )
            except Exception as e:
                # Log error but continue
                schedule.plan_id.message_post(
                    body=_('Failed to send SMS to %s: %s') % (schedule.partner_id.name, str(e)),
                    message_type='notification'
                )

    @api.model
    def _cron_send_sms_overdue(self):
        """Cron job to send SMS for overdue payments (once per month only)"""
        current_month = fields.Date.today().replace(day=1)

        # Find overdue schedules that haven't received overdue SMS this month
        # A partly-paid installment that is past due is still overdue, and it
        # never carries state = 'overdue' — `_cron_update_overdue_status` only
        # promotes 'pending' rows, deliberately, so the partial payment stays
        # visible. Filtering on the state alone therefore skipped 1,118 rows
        # owing 53,772,490, and those customers had never been sent an overdue
        # reminder. Someone who paid part and then fell behind is more worth
        # reaching than someone who paid nothing.
        today = fields.Date.today()
        overdue_schedules = self.search([
            '|',
                ('state', '=', 'overdue'),
                '&', ('state', '=', 'partial'), ('due_date', '<', today),
            '|',
                ('sms_overdue_sent', '=', False),
                ('sms_overdue_date', '<', current_month),  # resend if last sent was a previous month
        ])

        sms_template = self.env.ref('installment_management.sms_template_payment_overdue', raise_if_not_found=False)
        multiple_overdue_template = self.env.ref('installment_management.sms_template_multiple_overdue', raise_if_not_found=False)

        if not sms_template:
            return

        # Group by customer to check for multiple overdue
        customers_processed = set()

        for schedule in overdue_schedules:
            # Check if customer has mobile number
            if not schedule.partner_id.phone:
                continue

            # Skip if already processed this customer
            if schedule.partner_id.id in customers_processed:
                continue

            try:
                # Check if customer has multiple overdue installments
                customer_overdue = self.search([
                    ('partner_id', '=', schedule.partner_id.id),
                    ('state', '=', 'overdue')
                ])

                if len(customer_overdue) > 1:
                    # Send multiple overdue SMS (to the plan, not schedule)
                    if multiple_overdue_template:
                        sms_body = multiple_overdue_template._render_field('body', [schedule.plan_id.id])[schedule.plan_id.id]
                        schedule.plan_id._message_sms(body=sms_body, partner_ids=schedule.partner_id.ids)
                        schedule.plan_id.message_post(
                            body=_('Multiple overdue SMS sent to %s for %d overdue installments') % (
                                schedule.partner_id.name,
                                len(customer_overdue)
                            )
                        )
                else:
                    # Send single overdue SMS
                    sms_body = sms_template._render_field('body', [schedule.id])[schedule.id]
                    schedule._message_sms(body=sms_body, partner_ids=schedule.partner_id.ids)
                    schedule.plan_id.message_post(
                        body=_('Overdue SMS sent to %s for installment #%s') % (
                            schedule.partner_id.name,
                            schedule.installment_number
                        )
                    )

                # Mark all this customer's overdue schedules as SMS sent
                customer_overdue.write({
                    'sms_overdue_sent': True,
                    'sms_overdue_date': fields.Date.today()
                })

                customers_processed.add(schedule.partner_id.id)

            except Exception as e:
                # Log error but continue
                schedule.plan_id.message_post(
                    body=_('Failed to send overdue SMS to %s: %s') % (schedule.partner_id.name, str(e)),
                    message_type='notification'
                )

    @api.model
    def cron_sync_invoice_payment_status(self):
        """
        Scheduled action to sync installment schedule status with invoice payment status
        This handles cases where accountants reconcile payments directly in Accounting module

        Runs: Daily (recommended)
        """
        # Find all schedules that have invoices but are not marked as paid
        schedules_to_check = self.search([
            ('invoice_id', '!=', False),
            ('state', 'in', ['pending', 'overdue', 'partial']),
        ])

        synced_count = 0
        for schedule in schedules_to_check:
            try:
                if schedule._sync_with_invoice_payment():
                    synced_count += 1
            except Exception as e:
                # Log error but continue with other schedules
                schedule.plan_id.message_post(
                    body=_('Failed to sync installment #%s with invoice: %s') % (
                        schedule.installment_number, str(e)
                    ),
                    message_type='notification'
                )

        structures_to_check = self.env['installment.payment.structure'].search([
            ('invoice_id', '!=', False),
            ('is_paid', '=', False),
        ])
        for structure in structures_to_check:
            try:
                if structure._sync_with_invoice_payment():
                    synced_count += 1
            except Exception as e:
                structure.plan_id.message_post(
                    body=_('Failed to sync upfront payment %s with invoice: %s') % (
                        structure.payment_type_name, str(e)
                    ),
                    message_type='notification'
                )

        return synced_count

    def _sync_with_invoice_payment(self):
        """
        Sync installment schedule status based on invoice payment_state
        Returns True if status was updated

        This detects when an accountant reconciles the invoice from Accounting module
        """
        self.ensure_one()

        if not self.invoice_id:
            return False

        invoice = self.invoice_id

        currency = invoice.currency_id or self.currency_id
        paid_amount = invoice.amount_total - invoice.amount_residual
        # Issues #7/#8 fix: treat 'in_payment' as fully paid — the
        # installment schedule should not expose intermediate accounting
        # states.  Once the user clicks 'Register Payment' the schedule
        # line flips to Paid immediately.
        is_operationally_paid = invoice.payment_state in ('paid', 'in_payment')

        # Check if invoice is fully paid, including the in-payment/in-reconciliation
        # status Odoo uses after registering payment but before bank matching.
        if is_operationally_paid and self.state != 'paid':
            # Invoice was paid externally (e.g., from Accounting module)
            # Update installment to match

            self.write({
                'paid_amount': paid_amount,
                'paid_date': fields.Date.today(),
                'state': 'paid',
            })

            # Post message to plan
            self.plan_id.message_post(
                body=_(
                    'Installment #%(number)s auto-synced from Accounting module\n'
                    'Invoice %(invoice)s was reconciled externally\n'
                    'Amount: %(amount)s %(currency)s\n'
                    'Status updated to: Paid'
                ) % {
                    'number': self.installment_number,
                    'invoice': invoice.name,
                    'amount': paid_amount,
                    'currency': self.currency_id.symbol,
                },
                subject=_('Auto-Sync: Payment Detected')
            )

            # Trigger post-payment actions
            self._auto_approve_commissions()
            self._check_plan_completion()

            return True

        # Check if invoice is partially paid
        elif invoice.payment_state in ['partial', 'in_payment'] and invoice.amount_residual < invoice.amount_total:
            # Invoice partially paid
            paid_amount = invoice.amount_total - invoice.amount_residual

            if paid_amount != self.paid_amount:
                # Update partial payment
                self.write({
                    'paid_amount': paid_amount,
                    'state': 'partial',
                })

                self.plan_id.message_post(
                    body=_(
                        'Installment #%(number)s auto-synced from Accounting module\n'
                        'Partial payment detected: %(amount)s %(currency)s'
                    ) % {
                        'number': self.installment_number,
                        'amount': paid_amount,
                        'currency': self.currency_id.symbol,
                    },
                    subject=_('Auto-Sync: Partial Payment Detected')
                )

                return True

        return False
