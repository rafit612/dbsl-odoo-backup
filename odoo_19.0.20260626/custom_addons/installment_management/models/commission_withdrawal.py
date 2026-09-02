# -*- coding: utf-8 -*-

import logging

from dateutil.relativedelta import relativedelta

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError

from .commission_record import BALANCE_CATEGORY_STREAM_TYPES

_logger = logging.getLogger(__name__)


class CommissionWithdrawal(models.Model):
    """Commission Withdrawal - Employee commission withdrawal requests"""
    _name = 'commission.withdrawal'
    _description = 'Commission Withdrawal'
    _order = 'date desc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # Every balance figure in this module filters withdrawals by employee and
    # state, and the table had NOTHING but its primary key: reading one
    # employee's paid withdrawals meant a sequential scan that discarded
    # 19,270 of 19,434 rows, and an employee list view does that per row.
    # Measured on odoo192: 8.571ms -> 0.980ms.
    #
    # Declared as models.Index rather than created by hand so a rebuild
    # recreates it. Note `index=True` on the fields would give two
    # single-column indexes, which is not what this query wants.
    _employee_state_idx = models.Index("(employee_id, state)")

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

    # v19.0.2.1.33: which of the 4 commission balance categories this
    # withdrawal draws from. Only meaningful when combined balance mode is
    # off (Settings > Installment Management) — kept False/empty for every
    # withdrawal while combined mode is on, so this feature is fully inert
    # (byte-identical to today) until an admin explicitly opts into split
    # mode. See commission_record.BALANCE_CATEGORY_STREAM_TYPES.
    balance_category = fields.Selection([
        ('direct', 'Direct / Normal Commission'),
        ('incharge', 'In-charge'),
        ('special_bonus', 'Special Bonus'),
        ('extra_commission', 'Extra Commission'),
    ], string='Balance Category', tracking=True,
        help='Which commission balance category this withdrawal draws from. '
             'Only used when combined balance mode is off (Settings > '
             'Installment Management) — determines the withdrawal cadence '
             'rule applied and restricts which commission records back '
             'this withdrawal.')
    use_combined_commission_balance = fields.Boolean(
        compute='_compute_use_combined_commission_balance',
        help='Mirrors Settings > Installment Management > Use Combined '
             'Commission Balance — drives whether Balance Category is '
             'shown/required on this form.',
    )

    @api.model
    def _get_use_combined_commission_balance(self):
        value = self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.use_combined_commission_balance', 'True')
        return str(value).lower() in ('true', '1')

    def _compute_use_combined_commission_balance(self):
        combined = self._get_use_combined_commission_balance()
        for record in self:
            record.use_combined_commission_balance = combined

    # 'employee_id' is included so this fires on every create() even when
    # balance_category is omitted entirely from vals — @api.constrains only
    # re-validates fields that were actually part of the create/write, and
    # employee_id is always required/present, unlike balance_category.
    @api.constrains('balance_category', 'employee_id')
    def _check_balance_category_required(self):
        combined = self._get_use_combined_commission_balance()
        for record in self:
            if not combined and not record.balance_category:
                raise ValidationError(_(
                    'Select a Balance Category for this withdrawal — combined '
                    'commission balance is disabled (Settings > Installment '
                    'Management), so every withdrawal must specify which '
                    'balance category it draws from.'
                ))
            if combined and record.balance_category:
                raise ValidationError(_(
                    'Balance Category cannot be set while combined commission '
                    'balance mode is enabled (Settings > Installment '
                    'Management). Clear it, or ask an administrator to switch '
                    'to split balance mode first.'
                ))

    # Available Balance
    # v19.0.2.2.9: is this employee ALREADY overdrawn?
    #
    # An approver saw the available balance and the requested amount, and
    # nothing about the person's history. On the A2Z data 39 salespeople had
    # already drawn 1,161,106 more than they earned — eleven of them having
    # earned nothing at all — and every one of them showed an available
    # balance of 0, which reads the same as somebody who is simply square.
    # Approving another withdrawal for them is the moment that matters, so
    # the fact belongs on this form.
    employee_drawn_state = fields.Selection(
        related='employee_id.commission_drawn_state', readonly=True,
        string='Employee Draw Status')
    employee_overdrawn_amount = fields.Monetary(
        related='employee_id.commission_overdrawn_amount', readonly=True,
        currency_field='currency_id', string='Employee Already Overdrawn By')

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
    # A withdrawal aggregates many commission records, so it has no single
    # investment. Searching by invoice therefore reaches THROUGH the
    # commission lines — the owner needs to trace a payout back to the
    # collection that produced it.
    investment_voucher_search = fields.Char(
        string='A2Z Invoice', store=False, search='_search_investment_voucher',
        help='Search-only: finds withdrawals containing commission from this invoice.')

    @api.model
    def _search_investment_voucher(self, operator, value):
        if operator in ('=', 'ilike', 'like', '=like', '=ilike') and isinstance(value, str):
            value = self.env['res.partner'].normalise_voucher(value) or value
        commissions = self.env['commission.record'].sudo().search(
            [('investment_voucher', operator, value)])
        return [('id', 'in', commissions.mapped('withdrawal_id').ids)]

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

    # ── Which bank / wallet / cash box the money actually goes OUT of ──────
    # Mirrors investment.record.receipt_journal_id on the money-in side, so
    # both ends of the module ask the same questions and both write the
    # answers onto the accounting. Defaults to Cash (owner's request).
    payment_journal_id = fields.Many2one(
        'account.journal',
        string='Pay From (Bank / MFS / Cash)',
        domain="[('type', 'in', ('bank', 'cash'))]",
        default=lambda self: self._default_payment_journal(),
        tracking=True,
        help='Journal the payment is posted from. Used to auto-register the payment '
             'when the withdrawal is marked Paid.',
    )
    payment_journal_is_mfs = fields.Boolean(
        related='payment_journal_id.is_mfs', readonly=True)
    payment_journal_type = fields.Selection(
        related='payment_journal_id.type', readonly=True)
    payment_bank_method = fields.Selection([
        ('npsb', 'NPSB'),
        ('bftn', 'BFTN'),
        ('rtgs', 'RTGS'),
        ('cheque', 'Cheque'),
        ('other', 'Other'),
    ], string='Transfer Method', tracking=True,
        help='Bangladesh interbank transfer method used (optional).')
    payment_account_number = fields.Char(string='Account Number')
    payment_branch_name = fields.Char(string='Branch Name')
    payment_account_holder = fields.Char(string='Account Holder Name')
    payment_mfs_txn_id = fields.Char(string='MFS Transaction ID')
    payment_mfs_receiver_number = fields.Char(string='Receiver Number')

    @api.model
    def _default_payment_journal(self):
        """Cash by default (owner's request) — the most common payout channel
        here, and it guarantees the journal is never blank on a fresh record."""
        company = self.env.company
        # sudo() for the same reason as investment.record._default_receipt_journal:
        # a default must not require accounting read access, or the form cannot
        # even be opened by a non-accounting user.
        return self.env['account.journal'].sudo().search([
            ('type', '=', 'cash'), ('company_id', '=', company.id),
        ], limit=1)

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

    @api.depends('employee_id', 'balance_category')
    def _compute_available_balance(self):
        """v19.0.2.1.33: delegates to commission.record._read_balance_totals(),
        the same shared formula hr.employee._compute_commission_balance uses —
        restricted to this withdrawal's balance_category's stream types when
        set (split mode), unrestricted when not (combined mode, byte-identical
        to the pre-refactor formula)."""
        for record in self:
            if not record.employee_id:
                record.available_balance = 0.0
                continue

            stream_types = BALANCE_CATEGORY_STREAM_TYPES.get(record.balance_category) \
                if record.balance_category else None
            include_adjustments = not record.balance_category or record.balance_category == 'direct'
            totals = self.env['commission.record']._read_balance_totals(
                [record.employee_id.id], stream_types=stream_types,
                include_adjustments=include_adjustments,
            )
            total_approved = totals.get(record.employee_id.id, {}).get('available', 0.0)

            # Subtract pending/submitted withdrawal amounts of the SAME
            # category (they compete for the same pool of commissions).
            pending_withdrawals = self.env['commission.withdrawal'].search([
                ('employee_id', '=', record.employee_id.id),
                ('state', 'in', ['draft', 'submitted']),
                ('id', '!=', record.id),  # Exclude current record to avoid recursion
                ('balance_category', '=', record.balance_category),
            ])
            pending_amount = sum(pending_withdrawals.mapped('withdrawal_amount'))

            record.available_balance = total_approved - pending_amount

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
        """Validate withdrawal amount.

        `skip_balance_check` exists for ONE purpose: loading historical payouts
        during a data migration. This guard protects a live withdrawal REQUEST —
        it stops someone drawing money they have not earned. A payout that
        happened years ago in the previous system is not a request; it is a
        fact, and refusing to record it does not un-pay the money.

        It matters in practice: in the A2Z data 291 of ~720 agents were paid
        more than the agent ledger records as earned, because that ledger is
        not the complete earnings picture. Blocking those would silently drop
        real payment history.

        Never set this flag from UI code or a workflow — only from a migration
        script that is loading the past.
        """
        if self.env.context.get('skip_balance_check'):
            return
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

    def _check_withdrawal_approver_access(self):
        """Raise unless the CURRENT user is a Manager (either axis) or an
        Accountant. v19.0.2.1.37: the approve/reject/invoice/mark-paid
        buttons were already restricted to these groups in the view, but
        the underlying methods themselves had no server-side check — any
        employee with base write access to commission.withdrawal (every
        Installment/Investment "User" role) could call action_approve()/
        action_create_invoice() directly via RPC and self-approve their own
        withdrawal, matching hiding a button is not real access control."""
        user = self.env.user
        if not (user.has_group('installment_management.group_installment_manager')
                or user.has_group('installment_management.group_investment_manager')
                or user.has_group('account.group_account_user')):
            raise UserError(_(
                'Only a Sales Manager or an Accountant may approve, reject, '
                'invoice, or mark a commission withdrawal as paid.'))

    def action_submit(self):
        """Submit withdrawal request for approval"""
        for record in self:
            if record.state != 'draft':
                raise ValidationError(_('Only draft withdrawals can be submitted!'))
            record._check_balance_cadence()
            record.state = 'submitted'
            record.message_post(body=_('Withdrawal request submitted for approval'))

    def _check_balance_cadence(self):
        """v19.0.2.1.33: hard-block a withdrawal if its balance_category is
        still within its admin-configured cooldown window for this employee.
        No-op when combined balance mode is on or balance_category is falsy —
        this check is entirely inert until an admin opts into split mode."""
        self.ensure_one()
        if not self.balance_category:
            return
        ICP = self.env['ir.config_parameter'].sudo()
        cadence = ICP.get_param(
            'installment_management.balance_cadence_%s' % self.balance_category, 'anytime')
        if cadence == 'anytime':
            return

        if cadence == 'custom':
            custom_days = int(ICP.get_param(
                'installment_management.balance_cadence_%s_custom_days' % self.balance_category,
                '1') or 1)
            delta_kwargs = {'days': custom_days}
        else:
            delta_kwargs = {
                'daily': {'days': 1},
                'weekly': {'weeks': 1},
                'monthly': {'months': 1},
            }.get(cadence, {'days': 1})

        last_paid = self.search([
            ('employee_id', '=', self.employee_id.id),
            ('balance_category', '=', self.balance_category),
            ('state', '=', 'paid'),
            ('id', '!=', self.id),
        ], order='payment_date desc, id desc', limit=1)
        if not last_paid or not last_paid.payment_date:
            return  # never withdrawn this category before -> always eligible

        next_eligible_date = last_paid.payment_date + relativedelta(**delta_kwargs)
        today = fields.Date.context_today(self)
        if today < next_eligible_date:
            category_label = dict(self._fields['balance_category'].selection).get(self.balance_category)
            cadence_label = dict(self.env['res.config.settings']._fields['balance_cadence_direct'].selection).get(cadence, cadence)
            raise UserError(_(
                'You cannot withdraw %(category)s commission yet — the last '
                '%(category)s withdrawal was paid on %(last_date)s and the '
                'configured cadence (%(cadence)s) means the next eligible '
                'date is %(next_date)s.'
            ) % {
                'category': category_label,
                'last_date': last_paid.payment_date,
                'cadence': cadence_label,
                'next_date': next_eligible_date,
            })

    def action_approve(self):
        """Approve withdrawal request"""
        self._check_withdrawal_approver_access()
        for record in self:
            if record.state != 'submitted':
                raise ValidationError(_('Only submitted withdrawals can be approved!'))

            # Link commission records to this withdrawal
            commission_domain = [
                ('employee_id', '=', record.employee_id.id),
                ('state', '=', 'approved'),
                ('withdrawal_id', '=', False),
                ('balance_adjustment_id', '=', False),
            ]
            if record.balance_category:
                commission_domain.append(
                    ('stream_type', 'in', list(BALANCE_CATEGORY_STREAM_TYPES[record.balance_category])))
            # v19.0.2.1.94: pay this withdrawal out of ITS OWN company's
            # commission. The record rule filters by the approver's active
            # companies, which is not the same thing — an approver with two
            # companies open would otherwise consume company A's commission
            # into a company B withdrawal. available_balance is already scoped
            # to the employee's company, so without this the two disagree.
            if record.company_id:
                commission_domain.append(
                    ('company_id', 'in', (False, record.company_id.id)))
            approved_commissions = self.env['commission.record'].search(commission_domain, order='date asc')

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
        self._check_withdrawal_approver_access()
        for record in self:
            if record.state != 'submitted':
                raise ValidationError(_('Only submitted withdrawals can be rejected!'))
            record.state = 'rejected'
            record.message_post(body=_('Withdrawal rejected: %s') % (record.rejection_reason or 'No reason provided'))

    def _get_payment_detail_warnings(self):
        """SOFT check on the payout paperwork — same idea as the investment
        funding side. Never blocks: the accounts officer may know the money
        went out and fill the reference in later."""
        self.ensure_one()
        warnings = []
        journal = self.payment_journal_id
        if not journal:
            warnings.append(_(
                'No "Pay From" journal selected — pick the bank, wallet or cash box '
                'the money is actually paid out of, so the payment lands in the right account.'
            ))
            return warnings
        if journal.is_mfs:
            if not self.payment_mfs_txn_id:
                warnings.append(_('%s Transaction ID (TrxID) is empty.') % journal.name)
            if not self.payment_mfs_receiver_number:
                warnings.append(_('Receiver wallet number is empty.'))
        elif journal.type == 'bank':
            if not self.payment_account_number:
                warnings.append(_('Account Number is empty.'))
            if not self.payment_branch_name:
                warnings.append(_('Branch Name is empty.'))
            if not self.payment_account_holder:
                warnings.append(_('Account Holder Name is empty.'))
            # Transfer Method (NPSB/BFTN/RTGS/Cheque) is deliberately NOT
            # warned about — the owner specified it as optional.
        return warnings

    def _get_payment_narration(self):
        """Payout paperwork written onto the bill and the payment entry, so
        the accounts officer can trace it without opening the withdrawal."""
        self.ensure_one()
        rows = [
            _('<b>Commission Withdrawal Payout</b>'),
            _('Withdrawal: %s') % self.name,
            _('Employee: %s') % (self.employee_id.name or ''),
        ]
        journal = self.payment_journal_id
        if journal:
            rows.append(_('Paid From: %s (%s)') % (journal.name, journal.code or journal.type))
        if journal and journal.is_mfs:
            if self.payment_mfs_txn_id:
                rows.append(_('MFS Transaction ID: %s') % self.payment_mfs_txn_id)
            if self.payment_mfs_receiver_number:
                rows.append(_('Receiver Number: %s') % self.payment_mfs_receiver_number)
        else:
            if self.payment_bank_method:
                rows.append(_('Transfer Method: %s') % dict(
                    self._fields['payment_bank_method'].selection).get(self.payment_bank_method))
            if self.payment_account_number:
                rows.append(_('Account Number: %s') % self.payment_account_number)
            if self.payment_branch_name:
                rows.append(_('Branch: %s') % self.payment_branch_name)
            if self.payment_account_holder:
                rows.append(_('Account Holder: %s') % self.payment_account_holder)
        if self.payment_reference:
            rows.append(_('Reference: %s') % self.payment_reference)
        missing = self._get_payment_detail_warnings()
        if missing:
            rows.append(_('<i>Payment details not fully recorded at payout time: %s</i>')
                        % ' '.join(missing))
        return '<br/>'.join(rows)

    def action_mark_paid_ui(self):
        """What the "Mark as Paid" button calls. Runs the SOFT paperwork check
        first and opens a popup with the fields when something is missing —
        the user may fill them in or ignore them and pay anyway. Kept separate
        from action_mark_paid() so crons/tests keep a pure programmatic API."""
        self.ensure_one()
        if self.state == 'approved' and self._get_payment_detail_warnings():
            return {
                'type': 'ir.actions.act_window',
                'name': _('Confirm Payment Details'),
                'res_model': 'commission.withdrawal.payment.wizard',
                'view_mode': 'form',
                'target': 'new',
                'context': {'default_withdrawal_id': self.id},
            }
        return self.action_mark_paid()

    def _register_withdrawal_payment(self):
        """Pay the withdrawal bill automatically from the selected journal.

        Owner's rule: clicking "Mark as Paid" should be the ONLY step — the
        accountant should not have to open the bill and register a payment by
        hand. Uses Odoo's own payment-register wizard so the money moves
        through a real account.payment and the bill reaches In Payment / Paid
        exactly as a manual payment would."""
        self.ensure_one()
        invoice = self.invoice_id
        if not invoice:
            return False
        # The bill is created in DRAFT by action_create_invoice. Post it here
        # so "Mark as Paid" really is the only click the accountant needs —
        # otherwise they would still have to open the bill and confirm it by
        # hand, which is exactly what the owner asked to remove.
        if invoice.state == 'draft':
            invoice.action_post()
        if invoice.state != 'posted':
            return False
        currency = invoice.currency_id or self.currency_id
        if currency.compare_amounts(invoice.amount_residual, 0.0) <= 0:
            return False  # already settled
        journal = self.payment_journal_id or self._default_payment_journal()
        if not journal:
            raise UserError(_(
                'Select the bank / wallet / cash journal to pay %s from before marking it paid.'
            ) % self.name)
        register = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create({
            'journal_id': journal.id,
            'payment_date': self.payment_date or fields.Date.context_today(self),
            'amount': invoice.amount_residual,
            'communication': self.payment_reference or self.name,
        })
        register.action_create_payments()
        invoice.invalidate_recordset(['payment_state', 'amount_residual'])
        if invoice.narration:
            invoice.narration = invoice.narration + '<br/>' + self._get_payment_narration()
        else:
            invoice.narration = self._get_payment_narration()
        return True

    def action_mark_paid(self):
        """Mark withdrawal as paid"""
        self._check_withdrawal_approver_access()
        for record in self:
            if record.state != 'approved':
                raise ValidationError(_('Only approved withdrawals can be marked as paid!'))

            if not record.invoice_id:
                raise UserError(_('Create and pay the withdrawal bill before marking the withdrawal as paid.'))

            if not record.payment_date:
                record.payment_date = fields.Date.context_today(record)
            # Auto-settle the bill instead of demanding a manual payment first.
            record._register_withdrawal_payment()

            currency = record.invoice_id.currency_id or record.currency_id
            is_operationally_paid = (
                record.invoice_id.payment_state == 'paid'
                or (
                    record.invoice_id.payment_state == 'in_payment'
                    and currency.compare_amounts(record.invoice_id.amount_residual, 0.0) <= 0
                )
            )
            if not is_operationally_paid:
                raise UserError(_(
                    'The withdrawal bill %s could not be settled automatically '
                    '(status: %s, still owing %s). Check the "Pay From" journal, then try again.'
                ) % (record.invoice_id.name, record.invoice_id.payment_state,
                     record.invoice_id.amount_residual))

            if not record.payment_date:
                record.payment_date = fields.Date.today()

            # Approve all linked pending commission records
            record.commission_record_ids.filtered(lambda c: c.state == 'pending').action_approve()
            record.commission_record_ids.filtered(lambda c: c.state == 'approved').action_mark_paid()

            record.state = 'paid'
            record.message_post(body=_('Withdrawal marked as paid'))
            # Last, and unable to raise — the payment is already posted.
            record._notify_withdrawal_paid()

    def _notify_withdrawal_paid(self):
        """Tell the employee their withdrawal has been paid (see
        installment.notification.engine — off until enabled in Settings)."""
        self.ensure_one()
        self.env['installment.notification.engine'].notify(
            'withdrawal', self,
            customer=None,
            employees=self.employee_id,
            values={
                'reference': self.name or '',
                'amount': '%.2f' % (self.withdrawal_amount or 0.0),
                'payment_date': str(self.payment_date or ''),
                'payment_method': dict(
                    self._fields['payment_method']._description_selection(self.env)
                ).get(self.payment_method, '') if 'payment_method' in self._fields else '',
                'invoice_number': self.invoice_id.name or '',
                'company_name': self.env.company.name or '',
            },
            log_base={'commission_withdrawal_id': self.id,
                      'company_id': self.company_id.id},
        )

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
        """Resolve an accounting setting for THIS record's company.

        v19.0.2.1.94: delegates to res.company._installment_config_record.
        The three identical copies of this helper (here,
        commission.withdrawal and investment.record) all read a single
        system-wide ir.config_parameter, so in a multi-company database every
        company posted through the first company's journals and accounts. The
        company's own setting now wins; the old global value is still the
        fallback, but only when the record it names belongs to this company.
        """
        # self[:1] so a multi-record set cannot raise a singleton error here;
        # every caller resolves one company's setting at a time.
        company = self.env.company
        if 'company_id' in self._fields and self[:1].company_id:
            company = self[:1].company_id
        return company._installment_config_record(key, model_name)

    def _get_config_account(self, key):
        return self._get_config_record(key, 'account.account')

    def action_create_invoice(self):
        """Create invoice for withdrawal"""
        self.ensure_one()
        self._check_withdrawal_approver_access()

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

        # v19.0.2.1.33: no new accounts — when this withdrawal is tagged with
        # a balance_category (split mode), just label the lines/reference
        # with it for readability. Real account resolution is unchanged.
        category_label = dict(self._fields['balance_category'].selection).get(self.balance_category) \
            if self.balance_category else False
        line_suffix = f' [{category_label}]' if category_label else ''

        invoice_line_ids = []
        if normal_gross:
            invoice_line_ids.append((0, 0, {
                'name': f'Commission Withdrawal - {self.name}{line_suffix}',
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
            'ref': f'{self.name}{line_suffix}',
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

        v19.0.2.1.33: when combined balance mode is on (default), behavior is
        unchanged — one pooled withdrawal per employee. When an admin has
        disabled combined mode, this loops per employee PER CATEGORY instead,
        so each of Direct/In-charge/Special Bonus/Extra Commission gets its
        own withdrawal, independently subject to its own cadence — a category
        still in its cooldown window is simply skipped this run (not an
        error). Calls action_submit() (not a direct state write) so the
        cadence gate is enforced identically for cron and manual withdrawals.
        """
        CommissionRecord = self.env['commission.record']
        combined = self._get_use_combined_commission_balance()

        # Find all approved commissions not yet linked to a withdrawal
        unwithdrawn = CommissionRecord.search([
            ('state', '=', 'approved'),
            ('withdrawal_id', '=', False),
        ])

        if not unwithdrawn:
            return 0

        # Group by employee. Partner/investor royalty records do not have an
        # employee payee yet, so leave them for an explicit payout workflow.
        # v19.0.2.1.94: grouped by employee AND company. One withdrawal can
        # only be a claim on one company — action_approve consumes commission
        # from the withdrawal's own company, so pooling two companies into a
        # single withdrawal would create one whose amount no longer matches
        # the records it can actually settle against.
        employee_commissions = {}
        for comm in unwithdrawn:
            if not comm.employee_id:
                continue
            key = (comm.employee_id.id, comm.company_id.id or False)
            if key not in employee_commissions:
                employee_commissions[key] = self.env['commission.record']
            employee_commissions[key] |= comm

        config = self.env['commission.config'].get_active_config()
        categories = [None] if combined else list(BALANCE_CATEGORY_STREAM_TYPES.keys())
        created = 0

        for (emp_id, company_id), commissions in employee_commissions.items():
            for category in categories:
                if category is None:
                    cat_commissions = commissions
                else:
                    cat_commissions = commissions.filtered(
                        lambda c, cat=category: c.stream_type in BALANCE_CATEGORY_STREAM_TYPES[cat])

                # withdrawal_amount is NET (post company-deduction) — the
                # split logic in action_approve matches against net_amount too.
                total = sum(cat_commissions.mapped('net_amount'))
                if total <= 0 or total < config.min_withdrawal_amount:
                    continue

                try:
                    with self.env.cr.savepoint():
                        vals = {
                            'employee_id': emp_id,
                            'withdrawal_type': 'full',
                            'withdrawal_amount': total,
                            'balance_category': category,
                            'payment_date': fields.Date.today(),
                            'notes': _('Auto-created by scheduled action'),
                            'state': 'draft',
                        }
                        if company_id:
                            vals['company_id'] = company_id
                        withdrawal = self.create(vals)
                        withdrawal.action_submit()
                        withdrawal.action_approve()
                        created += 1
                except UserError as e:
                    _logger.info(
                        'Skipping auto-withdrawal for employee %s category %s: %s',
                        emp_id, category, e)
                except Exception:
                    _logger.exception(
                        'Auto-withdrawal creation failed for employee %s category %s',
                        emp_id, category)

        return created
