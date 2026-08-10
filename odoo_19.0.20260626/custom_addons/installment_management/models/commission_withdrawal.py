# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError


class CommissionWithdrawal(models.Model):
    """Commission Withdrawal - Employee commission withdrawal requests"""
    _name = 'commission.withdrawal'
    _description = 'Commission Withdrawal'
    _order = 'date desc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New')
    date = fields.Date(string='Request Date', required=True, default=fields.Date.today, tracking=True)

    # Employee Information
    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True,
        tracking=True,
        help='Employee requesting withdrawal'
    )
    department_id = fields.Many2one(
        related='employee_id.department_id',
        string='Department',
        store=True
    )
    job_id = fields.Many2one(
        related='employee_id.job_id',
        string='Job Position',
        store=True
    )

    # Withdrawal Type
    withdrawal_type = fields.Selection([
        ('partial', 'Partial Withdrawal'),
        ('full', 'Full Withdrawal'),
    ], string='Withdrawal Type', required=True, default='partial', tracking=True)

    # Available Balance
    available_balance = fields.Monetary(
        string='Available Balance',
        compute='_compute_available_balance',
        currency_field='currency_id',
        help='Total available commission balance'
    )
    total_commission_earned = fields.Monetary(
        string='Total Earned',
        compute='_compute_commission_summary',
        currency_field='currency_id'
    )
    total_commission_withdrawn = fields.Monetary(
        string='Total Withdrawn',
        compute='_compute_commission_summary',
        currency_field='currency_id'
    )
    credit_payout_amount = fields.Monetary(
        string='Paid From Balance Credits',
        currency_field='currency_id',
        readonly=True,
        copy=False,
        help='Portion of this withdrawal paid out of confirmed CREDIT balance '
             'adjustments (bonuses/corrections) rather than commission records. '
             'The withdrawal bill carries a matching Employee Balance Clearing line.',
    )
    total_commission_deducted = fields.Monetary(
        string='Total Agency Deduction',
        compute='_compute_commission_summary',
        currency_field='currency_id',
        help='Total retained from this employee\'s unwithdrawn approved commissions.'
    )

    # Withdrawal Amount
    withdrawal_amount = fields.Monetary(
        string='Withdrawal Amount',
        required=True,
        currency_field='currency_id',
        tracking=True,
        help='Amount to withdraw'
    )

    # Commission Records
    commission_record_ids = fields.One2many(
        'commission.record',
        'withdrawal_id',
        string='Commission Records',
        readonly=True
    )
    commission_count = fields.Integer(
        string='Commission Count',
        compute='_compute_commission_count'
    )

    # Status
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('in_payment', 'In Payment'),
        ('paid', 'Paid'),
        ('rejected', 'Rejected'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', required=True, tracking=True)

    # Approval
    approved_by = fields.Many2one('res.users', string='Approved By', readonly=True)
    approved_date = fields.Date(string='Approval Date', readonly=True)

    # Payment
    payment_date = fields.Date(string='Payment Date', tracking=True)
    payment_method = fields.Selection([
        ('bank', 'Bank Transfer'),
        ('cash', 'Cash'),
        ('cheque', 'Cheque'),
        ('mobile', 'Mobile Banking'),
    ], string='Payment Method', tracking=True)
    payment_reference = fields.Char(string='Payment Reference')

    # Invoice & Receipt
    invoice_id = fields.Many2one(
        'account.move',
        string='Invoice',
        readonly=True,
        help='Invoice generated for this withdrawal'
    )
    invoice_state = fields.Selection(
        related='invoice_id.state',
        string='Invoice Status',
        store=True
    )
    invoice_payment_state = fields.Selection(
        related='invoice_id.payment_state',
        string='Invoice Payment Status',
        store=True
    )

    # Bank Details (for payment)
    bank_account_id = fields.Many2one(
        'res.partner.bank',
        string='Bank Account',
        help='Employee bank account for payment'
    )
    bank_name = fields.Char(related='bank_account_id.bank_id.name', string='Bank Name')
    account_number = fields.Char(related='bank_account_id.acc_number', string='Account Number')

    # Notes
    notes = fields.Text(string='Notes')
    rejection_reason = fields.Text(string='Rejection Reason')

    # System Fields
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )
    # Phase A: Project linkage (computed from underlying records)
    project_ids = fields.Many2many(
        'project.project',
        string='Projects',
        compute='_compute_project_ids',
        store=False,
        help='Projects sourced from the commission records included in this withdrawal.',
    )

    # Phase B: Allow withdrawal payee to be a partner directly (for investor royalty payouts)
    payee_type = fields.Selection([
        ('employee', 'Employee'),
        ('investor', 'Investor / Partner'),
    ], string='Payee Type', default='employee', required=True)
    payee_partner_id = fields.Many2one(
        'res.partner',
        string='Payee Partner',
        help='Used when payee_type = investor. Otherwise derived from employee_id.',
    )

    def _compute_project_ids(self):
        for record in self:
            record.project_ids = record.commission_record_ids.mapped('project_id')

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to generate sequence numbers"""
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('commission.withdrawal') or 'New'
        return super(CommissionWithdrawal, self).create(vals_list)

    @api.depends('employee_id')
    def _compute_available_balance(self):
        for record in self:
            if record.employee_id:
                # Get all approved commission records not yet withdrawn.
                # Available balance is NET (after the company deduction) —
                # that is what can actually be requested/paid out.
                approved_commissions = self.env['commission.record'].search([
                    ('employee_id', '=', record.employee_id.id),
                    ('state', '=', 'approved'),
                    ('withdrawal_id', '=', False),
                    ('balance_adjustment_id', '=', False),
                ])
                total_approved = sum(approved_commissions.mapped('net_amount'))

                # Balance adjustments: open credits (bonuses not yet paid out)
                # raise the balance; open debits (unrecovered loans/purchases —
                # the negative-balance portion) lower it.
                Adjustment = self.env['commission.balance.adjustment'].sudo()
                open_credits = sum(Adjustment.search([
                    ('employee_id', '=', record.employee_id.id),
                    ('adjustment_type', '=', 'credit'),
                    ('state', '=', 'confirmed'),
                ]).mapped('open_amount'))
                open_debits = sum(Adjustment.search([
                    ('employee_id', '=', record.employee_id.id),
                    ('adjustment_type', '=', 'debit'),
                    ('state', '=', 'confirmed'),
                ]).mapped('open_amount'))
                total_approved += open_credits - open_debits

                # Subtract pending/submitted withdrawal amounts (not yet approved or paid)
                pending_withdrawals = self.env['commission.withdrawal'].search([
                    ('employee_id', '=', record.employee_id.id),
                    ('state', 'in', ['draft', 'submitted']),
                    ('id', '!=', record.id)  # Exclude current record to avoid recursion
                ])
                pending_amount = sum(pending_withdrawals.mapped('withdrawal_amount'))

                # Available balance = approved commissions (net) - pending withdrawals
                record.available_balance = total_approved - pending_amount
            else:
                record.available_balance = 0.0

    @api.depends('employee_id')
    def _compute_commission_summary(self):
        for record in self:
            if record.employee_id:
                # Total earned (approved + paid) — GROSS, before company deduction.
                total_earned = self.env['commission.record'].search([
                    ('employee_id', '=', record.employee_id.id),
                    ('state', 'in', ['approved', 'paid']),
                ])
                record.total_commission_earned = sum(total_earned.mapped('commission_amount'))
                record.total_commission_deducted = sum(total_earned.mapped('deduction_amount'))

                # Total withdrawn (paid withdrawals) — already NET (what was paid).
                total_withdrawn = self.env['commission.withdrawal'].search([
                    ('employee_id', '=', record.employee_id.id),
                    ('state', '=', 'paid'),
                ])
                record.total_commission_withdrawn = sum(total_withdrawn.mapped('withdrawal_amount'))
            else:
                record.total_commission_earned = 0.0
                record.total_commission_deducted = 0.0
                record.total_commission_withdrawn = 0.0

    def _compute_commission_count(self):
        for record in self:
            record.commission_count = len(record.commission_record_ids)

    @api.onchange('withdrawal_type')
    def _onchange_withdrawal_type(self):
        """Auto-fill withdrawal amount for full withdrawal"""
        if self.withdrawal_type == 'full':
            self.withdrawal_amount = self.available_balance
        else:
            self.withdrawal_amount = 0.0

    @api.onchange('withdrawal_amount')
    def _onchange_withdrawal_amount(self):
        """Validate withdrawal amount on change"""
        if self.withdrawal_amount and self.available_balance:
            if self.withdrawal_amount > self.available_balance:
                return {
                    'warning': {
                        'title': _('Insufficient Balance'),
                        'message': _(
                            'Withdrawal amount (%.2f) cannot exceed available balance (%.2f)!\n\n'
                            'Available balance already accounts for pending withdrawal requests.'
                        ) % (self.withdrawal_amount, self.available_balance)
                    }
                }

    @api.constrains('withdrawal_amount', 'available_balance')
    def _check_withdrawal_amount(self):
        """Validate withdrawal amount"""
        for record in self:
            if record.withdrawal_amount <= 0:
                raise ValidationError(_('Withdrawal amount must be greater than zero!'))

            if record.withdrawal_amount > record.available_balance:
                raise ValidationError(
                    _('Withdrawal amount (%.2f) cannot exceed available balance (%.2f)!\n\n'
                      'Note: Available balance accounts for pending withdrawal requests.') %
                    (record.withdrawal_amount, record.available_balance)
                )

            # Check minimum withdrawal amount from config
            config = self.env['commission.config'].get_active_config()
            if record.withdrawal_amount < config.min_withdrawal_amount:
                if not config.enable_partial_withdrawal:
                    raise ValidationError(
                        _('Partial withdrawal is not allowed! Minimum withdrawal amount is %.2f') %
                        config.min_withdrawal_amount
                    )
                else:
                    raise ValidationError(
                        _('Withdrawal amount must be at least %.2f') %
                        config.min_withdrawal_amount
                    )

    def _sync_state_with_invoice(self):
        """
        Automatically sync withdrawal state with invoice payment state
        Called when invoice state or payment state changes

        Logic:
        - Invoice draft/cancelled → Withdrawal stays 'approved'
        - Invoice posted + not_paid → Withdrawal stays 'approved'
        - Invoice posted + in_payment → Withdrawal becomes 'in_payment'
        - Invoice posted + partial → Withdrawal becomes 'in_payment'
        - Invoice posted + paid → Withdrawal becomes 'paid'
        """
        for record in self:
            if not record.invoice_id:
                continue

            # Only auto-update if currently in approved, in_payment, or paid state
            if record.state not in ['approved', 'in_payment', 'paid']:
                continue

            invoice = record.invoice_id

            # If invoice is draft or cancelled, keep withdrawal in 'approved'
            if invoice.state in ['draft', 'cancel']:
                if record.state != 'approved':
                    record.state = 'approved'
                    record.message_post(body=_('Invoice is in draft/cancelled state. Withdrawal reverted to Approved.'))
                continue

            # Invoice is posted - sync based on payment_state
            if invoice.payment_state == 'not_paid':
                # Invoice posted but not paid yet
                if record.state != 'approved':
                    record.state = 'approved'
                    record.message_post(body=_('Invoice posted but not paid yet. Withdrawal in Approved state.'))

            currency = invoice.currency_id or record.currency_id
            is_operationally_paid = (
                invoice.payment_state == 'paid'
                or (
                    invoice.payment_state == 'in_payment'
                    and currency.compare_amounts(invoice.amount_residual, 0.0) <= 0
                )
            )

            if is_operationally_paid:
                # Invoice fully paid, including the in-payment/in-reconciliation
                # state Odoo uses before bank statement matching.
                if record.state != 'paid':
                    record.state = 'paid'
                    record.payment_date = fields.Date.today()
                    record.commission_record_ids.filtered(lambda c: c.state == 'pending').action_approve()
                    record.commission_record_ids.filtered(lambda c: c.state == 'approved').action_mark_paid()
                    record.message_post(body=_('Payment completed. Status changed to Paid.'))

            elif invoice.payment_state in ['in_payment', 'partial']:
                # Payment initiated or partial payment
                if record.state != 'in_payment':
                    record.state = 'in_payment'
                    record.message_post(body=_('Payment initiated. Status changed to In Payment.'))

    def action_submit(self):
        """Submit withdrawal request for approval"""
        for record in self:
            if record.state != 'draft':
                raise ValidationError(_('Only draft withdrawals can be submitted!'))
            record.state = 'submitted'
            record.message_post(body=_('Withdrawal request submitted for approval'))

    def action_approve(self):
        """Approve withdrawal request"""
        for record in self:
            if record.state != 'submitted':
                raise ValidationError(_('Only submitted withdrawals can be approved!'))

            # Link commission records to this withdrawal
            approved_commissions = self.env['commission.record'].search([
                ('employee_id', '=', record.employee_id.id),
                ('state', '=', 'approved'),
                ('withdrawal_id', '=', False),
                ('balance_adjustment_id', '=', False),
            ], order='date asc')

            # Matching is done on NET amount — withdrawal_amount is what the
            # employee will actually receive, and available_balance (which it
            # was validated against) is net-based too.
            remaining_amount = record.withdrawal_amount
            total_assigned = 0.0
            for commission in approved_commissions:
                if remaining_amount <= 0:
                    break

                compare = record.currency_id.compare_amounts(commission.net_amount, remaining_amount)
                if compare <= 0:
                    commission.withdrawal_id = record.id
                    total_assigned += commission.net_amount
                    remaining_amount -= commission.net_amount
                    continue

                # Split a larger commission so partial withdrawals are backed
                # by real commission rows instead of approving an unmatched amount.
                # Gross/base/deduction all scale by the same ratio; net_amount on
                # the split-off piece is set to EXACTLY the requested remainder so
                # matching stays exact even with rounding on the other fields.
                ratio = remaining_amount / commission.net_amount if commission.net_amount else 0.0
                currency = record.currency_id
                split_gross_amount = currency.round(commission.commission_amount * ratio)
                split_base_amount = currency.round(commission.base_amount * ratio) if commission.base_amount else commission.base_amount
                split_deduction_amount = currency.round(commission.deduction_amount * ratio)
                split_admin_deduction_amount = currency.round(commission.administration_deduction_amount * ratio)
                payout_commission = commission.copy(default={
                    'commission_amount': split_gross_amount,
                    'base_amount': split_base_amount,
                    'deduction_percent': commission.deduction_percent,
                    'deduction_amount': split_deduction_amount,
                    'administration_deduction_percent': commission.administration_deduction_percent,
                    'administration_deduction_amount': split_admin_deduction_amount,
                    'net_amount': remaining_amount,
                    'withdrawal_id': record.id,
                    'state': 'approved',
                    'notes': _('%s\nSplit from %s for withdrawal %s') % (
                        commission.notes or '',
                        commission.name,
                        record.name,
                    ),
                })
                commission.write({
                    'commission_amount': commission.commission_amount - split_gross_amount,
                    'base_amount': commission.base_amount - split_base_amount if commission.base_amount else commission.base_amount,
                    'deduction_amount': commission.deduction_amount - split_deduction_amount,
                    'administration_deduction_amount': commission.administration_deduction_amount - split_admin_deduction_amount,
                    'net_amount': commission.net_amount - remaining_amount,
                })
                total_assigned += payout_commission.net_amount
                remaining_amount = 0.0

            # Anything not covered by commission records is paid out of
            # confirmed CREDIT balance adjustments (bonuses/corrections) —
            # available_balance included them, so the remainder is legitimate.
            if record.currency_id.compare_amounts(remaining_amount, 0.0) > 0:
                Adjustment = self.env['commission.balance.adjustment'].sudo()
                open_credits = Adjustment.search([
                    ('employee_id', '=', record.employee_id.id),
                    ('adjustment_type', '=', 'credit'),
                    ('state', '=', 'confirmed'),
                ], order='date, id')
                leftover = open_credits.register_credit_payout(remaining_amount)
                credit_used = remaining_amount - leftover
                if credit_used:
                    record.credit_payout_amount = credit_used
                    total_assigned += credit_used
                    remaining_amount = leftover

            if record.currency_id.compare_amounts(total_assigned, record.withdrawal_amount) != 0:
                raise ValidationError(_(
                    'Unable to allocate approved commissions for withdrawal %(withdrawal)s. '
                    'Requested: %(requested).2f, allocated: %(allocated).2f.'
                ) % {
                    'withdrawal': record.name,
                    'requested': record.withdrawal_amount,
                    'allocated': total_assigned,
                })

            record.state = 'approved'
            record.approved_by = self.env.user.id
            record.approved_date = fields.Date.today()
            record.message_post(body=_('Withdrawal approved'))

            # Generate invoice if auto-generate is enabled
            config = self.env['commission.config'].get_active_config()
            if config.auto_generate_invoice:
                record.action_create_invoice()

            # Send SMS notification
            if config.send_withdrawal_sms:
                record._send_withdrawal_sms()

    def action_reject(self):
        """Reject withdrawal request"""
        for record in self:
            if record.state != 'submitted':
                raise ValidationError(_('Only submitted withdrawals can be rejected!'))
            record.state = 'rejected'
            record.message_post(body=_('Withdrawal rejected: %s') % (record.rejection_reason or 'No reason provided'))

    def action_mark_paid(self):
        """Mark withdrawal as paid"""
        for record in self:
            if record.state != 'approved':
                raise ValidationError(_('Only approved withdrawals can be marked as paid!'))

            if not record.invoice_id:
                raise UserError(_('Create and pay the withdrawal bill before marking the withdrawal as paid.'))

            currency = record.invoice_id.currency_id or record.currency_id
            is_operationally_paid = (
                record.invoice_id.payment_state == 'paid'
                or (
                    record.invoice_id.payment_state == 'in_payment'
                    and currency.compare_amounts(record.invoice_id.amount_residual, 0.0) <= 0
                )
            )
            if not is_operationally_paid:
                raise UserError(_('The withdrawal bill is not fully paid yet.'))

            if not record.payment_date:
                record.payment_date = fields.Date.today()

            # Approve all linked pending commission records
            record.commission_record_ids.filtered(lambda c: c.state == 'pending').action_approve()
            record.commission_record_ids.filtered(lambda c: c.state == 'approved').action_mark_paid()

            record.state = 'paid'
            record.message_post(body=_('Withdrawal marked as paid'))

    def action_cancel(self):
        """Cancel withdrawal"""
        for record in self:
            if record.state == 'paid':
                raise ValidationError(_('Cannot cancel paid withdrawals!'))

            # Unlink commission records
            record.commission_record_ids.write({'withdrawal_id': False})

            record.state = 'cancelled'
            record.message_post(body=_('Withdrawal cancelled'))

    def action_reset_to_draft(self):
        """Reset to draft"""
        for record in self:
            if record.state not in ['rejected', 'cancelled']:
                raise ValidationError(_('Only rejected or cancelled withdrawals can be reset!'))
            record.state = 'draft'
            record.message_post(body=_('Withdrawal reset to draft'))

    def _get_config_record(self, key, model_name):
        value = self.env['ir.config_parameter'].sudo().get_param(key)
        if not value:
            return self.env[model_name].browse()
        try:
            return self.env[model_name].browse(int(value)).exists()
        except (TypeError, ValueError):
            return self.env[model_name].browse()

    def _get_config_account(self, key):
        return self._get_config_record(key, 'account.account')

    def action_create_invoice(self):
        """Create invoice for withdrawal"""
        self.ensure_one()

        if self.invoice_id:
            raise UserError(_('Invoice already created for this withdrawal!'))

        # Create vendor bill (expense) for commission payment
        # In Odoo 19, use work_contact_id or user_partner_id instead of address_home_id
        employee_partner_id = False
        if self.payee_type == 'investor':
            if not self.payee_partner_id:
                raise UserError(_('Please set a payee partner for investor withdrawal %s.') % self.name)
            employee_partner_id = self.payee_partner_id.id
        elif self.employee_id.work_contact_id:
            employee_partner_id = self.employee_id.work_contact_id.id
        elif self.employee_id.user_partner_id:
            employee_partner_id = self.employee_id.user_partner_id.id
        else:
            raise UserError(_('Please configure a work contact or user partner for employee %s.') % self.employee_id.name)

        ICP = self.env['ir.config_parameter'].sudo()

        # Prefer the account configured in Settings; fall back to searching
        # the chart of accounts for a commission-labeled / any expense account.
        commission_account = self._get_config_account(
            'installment_management.commission_expense_account_id',
        )
        if not commission_account:
            commission_account = self.env['account.account'].search([
                ('account_type', '=', 'expense'),
                ('code', 'ilike', 'commission'),
                ('active', '=', True),
                '|', ('company_ids', '=', False), ('company_ids', 'in', [self.company_id.id]),
            ], limit=1)
        if not commission_account:
            commission_account = self.env['account.account'].search([
                ('account_type', '=', 'expense'),
                ('active', '=', True),
                '|', ('company_ids', '=', False), ('company_ids', 'in', [self.company_id.id]),
            ], limit=1)
        if not commission_account:
            raise UserError(_('No expense account found for company %s. Please configure your chart of accounts.') % self.company_id.name)

        # Get purchase journal for this company (Settings value preferred)
        purchase_journal = self._get_config_record(
            'installment_management.commission_journal_id', 'account.journal',
        )
        if not purchase_journal:
            purchase_journal = self.env['account.journal'].search([
                ('type', '=', 'purchase'),
                ('company_id', '=', self.company_id.id)
            ], limit=1)
        if not purchase_journal:
            raise UserError(_('No purchase journal found for company %s. Please create a purchase journal.') % self.company_id.name)

        pool_records = self.commission_record_ids.filtered(
            lambda rec: rec.funding_source == 'unallocated_incharge'
        )
        normal_records = self.commission_record_ids - pool_records
        normal_gross = sum(normal_records.mapped('commission_amount'))
        pool_gross = sum(pool_records.mapped('commission_amount'))
        gross_total = normal_gross + pool_gross
        deduction_total = sum(self.commission_record_ids.mapped('deduction_amount'))
        admin_deduction_total = sum(self.commission_record_ids.mapped('administration_deduction_amount'))
        if not gross_total and not self.credit_payout_amount:
            # No linked commission records yet (e.g. legacy withdrawal created
            # before commission.record linkage) — fall back to the requested
            # withdrawal amount with no deduction line, same as before.
            normal_gross = self.withdrawal_amount
            gross_total = normal_gross

        invoice_line_ids = []
        if normal_gross:
            invoice_line_ids.append((0, 0, {
                'name': f'Commission Withdrawal - {self.name}',
                'quantity': 1,
                'price_unit': normal_gross,
                'account_id': commission_account.id,
            }))
        if pool_gross:
            pool_payable_account = self._get_config_account(
                'installment_management.employee_commission_payable_account_id',
            )
            if not pool_payable_account:
                raise UserError(_(
                    'Configure the Employee Commission Payable account before paying '
                    'commission allocated from an unassigned in-charge pool.'
                ))
            invoice_line_ids.append((0, 0, {
                'name': _('Reserved In-charge Pool Payout - %s') % self.name,
                'quantity': 1,
                'price_unit': pool_gross,
                'account_id': pool_payable_account.id,
            }))

        # Portion paid out of confirmed CREDIT balance adjustments: debit the
        # Employee Balance Clearing account (its credit was posted when the
        # bonus was granted) so clearing nets to zero per employee and the
        # bill's payable equals what is actually being paid out.
        if self.credit_payout_amount:
            clearing_account = self._get_config_account(
                'installment_management.employee_balance_clearing_account_id',
            )
            if not clearing_account:
                raise UserError(_(
                    'Configure the Employee Balance Clearing account before creating a '
                    'withdrawal invoice that pays out balance credits '
                    '(Settings > Installment Management).'
                ))
            invoice_line_ids.append((0, 0, {
                'name': _('Balance Credit Payout (bonus/correction) - %s') % self.name,
                'quantity': 1,
                'price_unit': self.credit_payout_amount,
                'account_id': clearing_account.id,
            }))

        if deduction_total:
            retention_account = self._get_config_account(
                'installment_management.commission_retention_income_account_id',
            )
            if not retention_account:
                raise UserError(_(
                    'Configure the Agency Retention Income account before creating a withdrawal '
                    'invoice with a company deduction (Settings > Installment Management).'
                ))
            avg_percent = (deduction_total / gross_total * 100.0) if gross_total else 0.0
            invoice_line_ids.append((0, 0, {
                'name': _('Agency Retention (%.2f%%) - %s') % (avg_percent, self.name),
                'quantity': 1,
                'price_unit': -deduction_total,
                'account_id': retention_account.id,
            }))

        if admin_deduction_total:
            admin_retention_account = self._get_config_account(
                'installment_management.administration_retention_income_account_id',
            )
            if not admin_retention_account:
                raise UserError(_(
                    'Configure the Administration Retention Income account before creating a '
                    'withdrawal invoice with an Administration deduction '
                    '(Settings > Installment Management).'
                ))
            admin_avg_percent = (admin_deduction_total / gross_total * 100.0) if gross_total else 0.0
            invoice_line_ids.append((0, 0, {
                'name': _('Administration Retention (%.2f%%) - %s') % (admin_avg_percent, self.name),
                'quantity': 1,
                'price_unit': -admin_deduction_total,
                'account_id': admin_retention_account.id,
            }))

        invoice_vals = {
            # Purchase Receipt (not a Vendor Bill) by default for commission payouts
            'move_type': 'in_receipt',
            'partner_id': employee_partner_id,
            'invoice_date': fields.Date.today(),
            'company_id': self.company_id.id,  # Explicitly set company
            'journal_id': purchase_journal.id,  # Explicitly set journal for this company
            'invoice_line_ids': invoice_line_ids,
        }

        invoice = self.env['account.move'].create(invoice_vals)
        self.invoice_id = invoice.id

        if deduction_total:
            self.message_post(body=_(
                'Invoice created: %(invoice)s. Gross commission %(gross).2f, company retained '
                '%(deduction).2f, net payable %(net).2f.'
            ) % {
                'invoice': invoice.name,
                'gross': gross_total,
                'deduction': deduction_total,
                'net': gross_total - deduction_total,
            })
        else:
            self.message_post(body=_('Invoice created: %s') % invoice.name)

        # Trigger state synchronization immediately
        self._sync_state_with_invoice()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Withdrawal Invoice'),
            'res_model': 'account.move',
            'res_id': invoice.id,
            'view_mode': 'form',
            'target': 'current',
        }

    @api.model
    def action_sync_all_withdrawals(self):
        """
        Manual action to sync all withdrawals with their invoices
        Useful for fixing existing records after implementing auto-sync
        """
        withdrawals_with_invoice = self.search([
            ('invoice_id', '!=', False),
            ('state', 'in', ['approved', 'in_payment', 'paid'])
        ])

        if withdrawals_with_invoice:
            withdrawals_with_invoice._sync_state_with_invoice()
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Success'),
                    'message': _('Synced %d withdrawal(s) with their invoices') % len(withdrawals_with_invoice),
                    'type': 'success',
                    'sticky': False,
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Info'),
                    'message': _('No withdrawals found to sync'),
                    'type': 'info',
                    'sticky': False,
                }
            }

    def action_view_invoice(self):
        """View invoice"""
        self.ensure_one()

        if not self.invoice_id:
            raise UserError(_('No invoice found for this withdrawal!'))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Withdrawal Invoice'),
            'res_model': 'account.move',
            'res_id': self.invoice_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_commission_records(self):
        """View linked commission records"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Commission Records'),
            'res_model': 'commission.record',
            'domain': [('withdrawal_id', '=', self.id)],
            'view_mode': 'list,form',
            'target': 'current',
        }

    def _send_withdrawal_sms(self):
        """Send SMS notification for withdrawal"""
        self.ensure_one()

        config = self.env['commission.config'].get_active_config()
        if not config.send_withdrawal_sms:
            return

        # Get employee phone number
        phone = self.employee_id.mobile_phone or self.employee_id.work_phone
        if not phone:
            return

        message = f"Dear {self.employee_id.name}, Your commission withdrawal of {self.withdrawal_amount} {self.currency_id.symbol} has been approved. Reference: {self.name}"

        # Send SMS via Odoo's mail thread SMS integration
        try:
            self._message_sms(
                body=message,
                sms_numbers=[phone],
            )
        except Exception:
            pass  # SMS sending is best-effort, don't block withdrawal

        # Log SMS
        # In Odoo 19, use work_contact_id or user_partner_id instead of address_home_id
        partner_id = False
        if self.employee_id.work_contact_id:
            partner_id = self.employee_id.work_contact_id.id
        elif self.employee_id.user_partner_id:
            partner_id = self.employee_id.user_partner_id.id

        self.env['installment.sms.log'].create({
            'partner_id': partner_id,
            'phone_number': phone,
            'message': message,
            'sms_type': 'commission_withdrawal',
            'state': 'sent',
        })

    @api.model
    def cron_auto_create_withdrawals(self):
        """
        Auto-create withdrawals for employees with approved unwithdrawn commissions.
        Groups commissions by employee and creates one withdrawal per employee.
        """
        CommissionRecord = self.env['commission.record']

        # Find all approved commissions not yet linked to a withdrawal
        unwithdrawn = CommissionRecord.search([
            ('state', '=', 'approved'),
            ('withdrawal_id', '=', False),
        ])

        if not unwithdrawn:
            return 0

        # Group by employee. Partner/investor royalty records do not have an
        # employee payee yet, so leave them for an explicit payout workflow.
        employee_commissions = {}
        for comm in unwithdrawn:
            if not comm.employee_id:
                continue
            emp_id = comm.employee_id.id
            if emp_id not in employee_commissions:
                employee_commissions[emp_id] = self.env['commission.record']
            employee_commissions[emp_id] |= comm

        created = 0
        for emp_id, commissions in employee_commissions.items():
            # withdrawal_amount is NET (post company-deduction) — the split
            # logic in action_approve matches against net_amount too.
            total = sum(commissions.mapped('net_amount'))
            if total <= 0:
                continue

            # Check minimum withdrawal from config
            config = self.env['commission.config'].get_active_config()
            if total < config.min_withdrawal_amount:
                continue

            withdrawal = self.create({
                'employee_id': emp_id,
                'withdrawal_type': 'full',
                'withdrawal_amount': total,
                'payment_date': fields.Date.today(),
                'notes': _('Auto-created by scheduled action'),
                'state': 'draft',
            })
            withdrawal.state = 'submitted'
            withdrawal.action_approve()
            created += 1

        return created
