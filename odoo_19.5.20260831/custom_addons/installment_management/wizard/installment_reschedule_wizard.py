# -*- coding: utf-8 -*-

import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from dateutil.relativedelta import relativedelta

_logger = logging.getLogger(__name__)


def _is_effectively_paid(schedule):
    """A schedule is considered paid if its state is 'paid' OR its linked
    invoice is fully paid — handles cases where the payment sync didn't
    update the schedule state yet."""
    if schedule.state == 'paid':
        return True
    inv = schedule.invoice_id
    if inv and inv.state == 'posted' and inv.payment_state in ('paid', 'in_payment'):
        return inv.amount_residual == 0
    return False


class InstallmentRescheduleWizard(models.TransientModel):
    _name = 'installment.reschedule.wizard'
    _description = 'Reschedule Installment Plan Wizard'

    plan_id = fields.Many2one(
        'installment.plan',
        string='Installment Plan',
        required=True,
        readonly=True
    )
    partner_id = fields.Many2one(
        related='plan_id.partner_id',
        string='Customer',
        readonly=True
    )

    # Current Plan Information (readonly)
    current_total_installments = fields.Integer(
        string='Current Total Installments',
        compute='_compute_current_info',
        readonly=True
    )
    current_paid_installments = fields.Integer(
        string='Paid Installments',
        compute='_compute_current_info',
        readonly=True
    )
    current_unpaid_installments = fields.Integer(
        string='Unpaid Installments',
        compute='_compute_current_info',
        readonly=True
    )
    current_monthly_amount = fields.Monetary(
        string='Current Monthly Amount',
        related='plan_id.monthly_installment',
        readonly=True
    )
    remaining_amount = fields.Monetary(
        string='Remaining Amount',
        compute='_compute_remaining_amount',
        store=True,
        readonly=True,
        help='Total unpaid amount (excluding penalties)'
    )
    total_penalties = fields.Monetary(
        string='Total Penalties',
        compute='_compute_remaining_amount',
        store=True,
        readonly=True,
        help='Sum of all late fees on unpaid installments'
    )

    # Rescheduling Options
    reschedule_type = fields.Selection([
        ('extend', 'Extend Duration (Lower Monthly Payment)'),
        ('shorten', 'Shorten Duration (Higher Monthly Payment)'),
    ], string='Reschedule Type', required=True, default='extend')

    new_duration_months = fields.Integer(
        string='New Duration (Months)',
        required=True,
        help='Number of months for unpaid installments'
    )

    # Optional Rescheduling Fee
    apply_rescheduling_fee = fields.Boolean(
        string='Apply Rescheduling Fee',
        default=False,
        help='Add a fee for rescheduling the installment plan'
    )
    rescheduling_fee = fields.Monetary(
        string='Rescheduling Fee',
        default=0.0,
        help='One-time fee charged for rescheduling'
    )

    # Interest Rate Options
    apply_new_interest = fields.Boolean(
        string='Apply New Interest Rate',
        default=False,
        help='Apply a new interest rate to the remaining amount'
    )
    new_interest_rate = fields.Float(
        string='New Interest Rate (%)',
        default=0.0,
        help='Annual interest rate percentage for remaining amount'
    )
    interest_type = fields.Selection(
        related='plan_id.interest_type',
        string='Interest Type',
        readonly=True
    )

    # Penalty Options
    penalty_handling = fields.Selection([
        ('add_to_remaining', 'Add Penalties to Remaining Amount'),
        ('separate_payment', 'Keep Penalties Separate (Pay with next installment)'),
        ('forgive', 'Forgive All Penalties'),
    ], string='Penalty Handling', default='add_to_remaining', required=True)

    # Calculated New Values
    new_total_amount = fields.Monetary(
        string='New Total Amount',
        compute='_compute_new_schedule',
        store=True,
        readonly=True,
        help='Remaining + Fee + Interest - Forgiven Penalties'
    )
    new_monthly_installment = fields.Monetary(
        string='New Monthly Installment',
        compute='_compute_new_schedule',
        store=True,
        readonly=True
    )
    new_total_interest = fields.Monetary(
        string='New Interest Amount',
        compute='_compute_new_schedule',
        store=True,
        readonly=True
    )

    # ── Payment status breakdown ─────────────────────────────────
    total_overpayment = fields.Monetary(
        string='Total Overpayment (Credit)',
        compute='_compute_payment_status',
        readonly=True,
        help='Sum of extra money paid beyond invoice amounts — will reduce remaining balance',
    )
    has_partial_payments = fields.Boolean(
        compute='_compute_payment_status',
    )
    has_overpayments = fields.Boolean(
        compute='_compute_payment_status',
    )
    payment_status_details = fields.Text(
        string='Payment Details',
        compute='_compute_payment_status',
        readonly=True,
        help='Per-invoice breakdown of overpayments and partial payments',
    )

    # Preview
    schedule_preview = fields.Text(
        string='Schedule Preview',
        compute='_compute_schedule_preview',
        readonly=True
    )

    # Notes
    reason = fields.Text(
        string='Reason for Rescheduling',
        required=True,
        help='Explain why the plan is being rescheduled'
    )
    notes = fields.Text(string='Additional Notes')

    # SMS Notification
    send_sms_notification = fields.Boolean(
        string='Send SMS Notification',
        default=True,
        help='Send SMS to customer about the rescheduling'
    )

    # Currency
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

    # ==================== COMPUTE METHODS ====================

    @api.depends('plan_id', 'plan_id.installment_schedule_ids',
                 'plan_id.installment_schedule_ids.state',
                 'plan_id.installment_schedule_ids.invoice_id')
    def _compute_current_info(self):
        for wizard in self:
            if wizard.plan_id:
                schedules = wizard.plan_id.installment_schedule_ids
                wizard.current_total_installments = len(schedules)
                paid = schedules.filtered(lambda s: _is_effectively_paid(s))
                wizard.current_paid_installments = len(paid)
                wizard.current_unpaid_installments = len(schedules) - len(paid)
            else:
                wizard.current_total_installments = 0
                wizard.current_paid_installments = 0
                wizard.current_unpaid_installments = 0

    @api.depends('plan_id', 'plan_id.installment_schedule_ids',
                 'plan_id.installment_schedule_ids.state',
                 'plan_id.installment_schedule_ids.invoice_id')
    def _compute_payment_status(self):
        for wizard in self:
            if not wizard.plan_id:
                wizard.total_overpayment = 0.0
                wizard.has_partial_payments = False
                wizard.has_overpayments = False
                wizard.payment_status_details = ''
                continue

            unpaid_schedules = wizard.plan_id.installment_schedule_ids.filtered(
                lambda s: not _is_effectively_paid(s)
            )
            sym = wizard.currency_id.symbol or ''

            # ── 1. Partial payments on unpaid-schedule invoices ──────────
            partials = []
            for schedule in unpaid_schedules.sorted('installment_number'):
                inv = schedule.invoice_id
                if not inv or inv.state != 'posted':
                    continue
                if 0 < inv.amount_residual < inv.amount_total:
                    paid_so_far = inv.amount_total - inv.amount_residual
                    partials.append((schedule.installment_number, inv.name,
                                     paid_so_far, inv.amount_residual))

            # ── 2. Outstanding credits from THIS plan's invoices only ────
            # Find payments that reconciled with plan invoices and still
            # have unreconciled credit remaining (client paid too much).
            plan_invoices = self.env['account.move'].search([
                ('installment_plan_id', '=', wizard.plan_id.id),
                ('state', '=', 'posted'),
                ('move_type', '=', 'out_invoice'),
            ])

            credit_line_ids = set()
            for invoice in plan_invoices:
                for line in invoice.line_ids.filtered(
                    lambda l: l.account_id.account_type == 'asset_receivable'
                ):
                    for partial in line.matched_credit_ids:
                        credit_line_ids.add(partial.credit_move_id.id)

            credit_items = []
            total_over = 0.0
            if credit_line_ids:
                unreconciled = self.env['account.move.line'].browse(
                    list(credit_line_ids)
                ).filtered(lambda l: not l.reconciled and l.amount_residual != 0)
                for line in unreconciled:
                    amt = abs(line.amount_residual)
                    total_over += amt
                    label = line.move_id.name or line.name or _('Credit')
                    credit_items.append((label, amt))

            wizard.total_overpayment = total_over
            wizard.has_overpayments = bool(credit_items)
            wizard.has_partial_payments = bool(partials)

            # ── 3. Build human-readable breakdown text ───────────────────
            lines = []

            if credit_items:
                lines.append('OUTSTANDING CREDITS (Extra money available):')
                for label, amt in credit_items:
                    lines.append(f'  • {label}: {amt:,.2f} {sym}')
                lines.append(f'  → Total credit: {total_over:,.2f} {sym}')
                lines.append(f'  → These will be deducted from the remaining balance.')
                lines.append('')

            if partials:
                lines.append('⚠  PARTIAL PAYMENTS — Settle these before rescheduling:')
                for num, name, paid, owed in partials:
                    lines.append(
                        f'  • Installment #{num} ({name}): '
                        f'paid {paid:,.2f} {sym}, still owed {owed:,.2f} {sym}'
                    )
                lines.append('')

            if not credit_items and not partials:
                lines.append('✓  No outstanding credits or partial payments — all invoices are clean.')

            wizard.payment_status_details = '\n'.join(lines)

    @api.depends('plan_id', 'plan_id.installment_schedule_ids', 'plan_id.installment_schedule_ids.state',
                 'plan_id.installment_schedule_ids.remaining_amount', 'plan_id.installment_schedule_ids.late_fee')
    def _compute_remaining_amount(self):
        for wizard in self:
            if not wizard.plan_id:
                wizard.remaining_amount = 0.0
                wizard.total_penalties = 0.0
                continue

            unpaid_schedules = wizard.plan_id.installment_schedule_ids.filtered(
                lambda s: not _is_effectively_paid(s)
            )

            # Sum invoice residuals for invoiced schedules, full amount for non-invoiced
            total_remaining = 0.0
            for schedule in unpaid_schedules:
                if schedule.invoice_id and schedule.invoice_id.state == 'posted':
                    total_remaining += schedule.invoice_id.amount_residual
                else:
                    total_remaining += schedule.amount

            # Subtract outstanding receivable credits (overpayments / credit notes)
            credit_lines = self.env['account.move.line'].search([
                ('partner_id', '=', wizard.plan_id.partner_id.id),
                ('account_id.account_type', '=', 'asset_receivable'),
                ('reconciled', '=', False),
                ('amount_residual', '<', 0),
                ('move_id.state', '=', 'posted'),
            ])
            total_credits = sum(abs(l.amount_residual) for l in credit_lines)
            wizard.remaining_amount = max(total_remaining - total_credits, 0.0)
            wizard.total_penalties = sum(unpaid_schedules.mapped('late_fee'))

    @api.depends('remaining_amount', 'rescheduling_fee', 'new_duration_months',
                 'apply_new_interest', 'new_interest_rate', 'penalty_handling', 'total_penalties')
    def _compute_new_schedule(self):
        for wizard in self:
            if wizard.new_duration_months <= 0:
                wizard.new_total_amount = 0.0
                wizard.new_monthly_installment = 0.0
                wizard.new_total_interest = 0.0
                continue

            # Issue #1 fix: use principal-only remaining so that old interest
            # is stripped before re-applying new interest (or no interest).
            # This prevents the "stale 12-month interest divided by 6" bug.
            unpaid_schedules = wizard.plan_id.installment_schedule_ids.filtered(
                lambda s: not _is_effectively_paid(s)
            )
            principal_only = sum(s.principal_amount or s.amount for s in unpaid_schedules)
            base_amount = principal_only if principal_only > 0 else wizard.remaining_amount

            # Handle penalties
            if wizard.penalty_handling == 'add_to_remaining':
                base_amount += wizard.total_penalties
            elif wizard.penalty_handling == 'forgive':
                # Penalties will be forgiven
                pass

            # Add rescheduling fee if applicable
            if wizard.apply_rescheduling_fee:
                base_amount += wizard.rescheduling_fee

            # Calculate with or without interest
            if wizard.apply_new_interest and wizard.new_interest_rate > 0:
                # Calculate EMI with interest
                monthly_rate = wizard.new_interest_rate / 100 / 12
                n = wizard.new_duration_months

                if wizard.interest_type == 'reducing':
                    # EMI Formula: P * r * (1+r)^n / ((1+r)^n - 1)
                    if monthly_rate > 0:
                        emi = base_amount * monthly_rate * ((1 + monthly_rate) ** n) / (((1 + monthly_rate) ** n) - 1)
                        wizard.new_monthly_installment = round(emi, 2)
                        total_payable = wizard.new_monthly_installment * n
                        wizard.new_total_interest = total_payable - base_amount
                        wizard.new_total_amount = total_payable
                    else:
                        wizard.new_monthly_installment = round(base_amount / n, 2)
                        wizard.new_total_interest = 0.0
                        wizard.new_total_amount = base_amount
                else:  # flat rate
                    # Simple Interest: P + (P * r * n)
                    total_interest = base_amount * (wizard.new_interest_rate / 100) * (n / 12)
                    total_with_interest = base_amount + total_interest
                    wizard.new_monthly_installment = round(total_with_interest / n, 2)
                    wizard.new_total_interest = total_interest
                    wizard.new_total_amount = total_with_interest
            else:
                # No interest - simple division
                wizard.new_monthly_installment = round(base_amount / wizard.new_duration_months, 2)
                wizard.new_total_interest = 0.0
                wizard.new_total_amount = base_amount

    @api.depends('plan_id', 'new_duration_months', 'new_monthly_installment', 'current_paid_installments')
    def _compute_schedule_preview(self):
        for wizard in self:
            if not wizard.plan_id or wizard.new_duration_months <= 0:
                wizard.schedule_preview = ''
                continue

            lines = []
            lines.append("=" * 60)
            lines.append("NEW INSTALLMENT SCHEDULE PREVIEW")
            lines.append("=" * 60)
            lines.append("")

            # Show paid installments
            paid_schedules = wizard.plan_id.installment_schedule_ids.filtered(
                lambda s: s.state == 'paid'
            ).sorted('installment_number')

            if paid_schedules:
                lines.append("ALREADY PAID INSTALLMENTS:")
                lines.append("-" * 60)
                for schedule in paid_schedules:
                    lines.append(f"  ✓ Installment #{schedule.installment_number}: "
                               f"{schedule.amount:,.2f} {wizard.currency_id.symbol} "
                               f"(Paid on {schedule.paid_date})")
                lines.append("")

            # Show new installments
            lines.append("NEW UNPAID INSTALLMENTS:")
            lines.append("-" * 60)

            # Get the next due date (after last paid installment)
            last_paid = paid_schedules[-1] if paid_schedules else None
            if last_paid:
                next_due_date = last_paid.due_date + relativedelta(months=1)
            else:
                next_due_date = wizard.plan_id.first_installment_date

            for i in range(wizard.new_duration_months):
                installment_num = wizard.current_paid_installments + i + 1
                due_date = next_due_date + relativedelta(months=i)
                lines.append(f"  ○ Installment #{installment_num}: "
                           f"{wizard.new_monthly_installment:,.2f} {wizard.currency_id.symbol} "
                           f"(Due: {due_date.strftime('%Y-%m-%d')})")

            lines.append("")
            lines.append("=" * 60)
            lines.append("SUMMARY:")
            lines.append("-" * 60)
            lines.append(f"  Original Monthly:      {wizard.current_monthly_amount:,.2f} {wizard.currency_id.symbol}")
            lines.append(f"  New Monthly:           {wizard.new_monthly_installment:,.2f} {wizard.currency_id.symbol}")

            diff = wizard.new_monthly_installment - wizard.current_monthly_amount
            if diff > 0:
                lines.append(f"  Difference:            +{diff:,.2f} {wizard.currency_id.symbol} (Increase)")
            else:
                lines.append(f"  Difference:            {diff:,.2f} {wizard.currency_id.symbol} (Decrease)")

            lines.append("")
            lines.append(f"  Remaining Amount:      {wizard.remaining_amount:,.2f} {wizard.currency_id.symbol}")
            if wizard.total_penalties > 0:
                lines.append(f"  Total Penalties:       {wizard.total_penalties:,.2f} {wizard.currency_id.symbol}")
            if wizard.apply_rescheduling_fee:
                lines.append(f"  Rescheduling Fee:      {wizard.rescheduling_fee:,.2f} {wizard.currency_id.symbol}")
            if wizard.new_total_interest > 0:
                lines.append(f"  New Interest:          {wizard.new_total_interest:,.2f} {wizard.currency_id.symbol}")
            lines.append(f"  New Total:             {wizard.new_total_amount:,.2f} {wizard.currency_id.symbol}")
            lines.append("=" * 60)

            wizard.schedule_preview = '\n'.join(lines)

    # ==================== CONSTRAINT METHODS ====================

    @api.constrains('new_duration_months')
    def _check_new_duration(self):
        for wizard in self:
            if wizard.new_duration_months <= 0:
                raise ValidationError(_('New duration must be greater than zero.'))

            if wizard.reschedule_type == 'shorten' and wizard.new_duration_months >= wizard.current_unpaid_installments:
                raise ValidationError(
                    _('For shortening, new duration (%d months) must be less than current unpaid installments (%d months).')
                    % (wizard.new_duration_months, wizard.current_unpaid_installments)
                )

    @api.constrains('rescheduling_fee')
    def _check_rescheduling_fee(self):
        for wizard in self:
            if wizard.apply_rescheduling_fee and wizard.rescheduling_fee < 0:
                raise ValidationError(_('Rescheduling fee cannot be negative.'))

    @api.constrains('new_interest_rate')
    def _check_new_interest_rate(self):
        for wizard in self:
            if wizard.apply_new_interest and wizard.new_interest_rate < 0:
                raise ValidationError(_('Interest rate cannot be negative.'))

    # ==================== ONCHANGE METHODS ====================

    @api.onchange('reschedule_type')
    def _onchange_reschedule_type(self):
        if self.reschedule_type == 'extend':
            # Suggest extending by 50%
            self.new_duration_months = int(self.current_unpaid_installments * 1.5)
        elif self.reschedule_type == 'shorten':
            # Suggest shortening by 50%
            self.new_duration_months = max(1, int(self.current_unpaid_installments * 0.5))

    # ==================== ACTION METHODS ====================

    def action_preview_schedule(self):
        """Refresh the preview"""
        self._compute_schedule_preview()
        return {
            'type': 'ir.actions.do_nothing',
        }

    def action_confirm_reschedule(self):
        """Apply the rescheduling"""
        self.ensure_one()

        # ── Recompute live values at action time (not from cached compute) ──
        # Use _is_effectively_paid to catch schedules whose invoice is paid
        # but whose state wasn't synced yet.
        all_schedules = self.plan_id.installment_schedule_ids
        paid_schedules = all_schedules.filtered(lambda s: _is_effectively_paid(s))
        unpaid_schedules = all_schedules.filtered(lambda s: not _is_effectively_paid(s))

        live_paid_count = len(paid_schedules)
        live_unpaid_count = len(unpaid_schedules)
        live_monthly = self.plan_id.monthly_installment  # current plan monthly

        # Issue #1 fix: use principal-only remaining so old interest is
        # stripped before recalculating with the new rate / duration.
        live_remaining = 0.0
        for schedule in unpaid_schedules:
            if schedule.invoice_id and schedule.invoice_id.state == 'posted':
                live_remaining += schedule.invoice_id.amount_residual
            else:
                live_remaining += (schedule.principal_amount or schedule.amount)

        # Subtract outstanding credits from this plan's invoices
        plan_invoices = self.env['account.move'].search([
            ('installment_plan_id', '=', self.plan_id.id),
            ('state', '=', 'posted'),
            ('move_type', '=', 'out_invoice'),
        ])
        credit_line_ids = set()
        for inv in plan_invoices:
            for line in inv.line_ids.filtered(
                lambda l: l.account_id.account_type == 'asset_receivable'
            ):
                for partial in line.matched_credit_ids:
                    credit_line_ids.add(partial.credit_move_id.id)
        if credit_line_ids:
            credits = self.env['account.move.line'].browse(list(credit_line_ids)).filtered(
                lambda l: not l.reconciled and l.amount_residual != 0
            )
            live_remaining -= sum(abs(l.amount_residual) for l in credits)
        live_remaining = max(live_remaining, 0.0)

        # Validations
        if self.new_duration_months <= 0:
            raise UserError(_('Please specify a valid new duration.'))

        if live_remaining <= 0:
            raise UserError(_('No unpaid amount remaining to reschedule.'))

        if not unpaid_schedules:
            raise UserError(_('No unpaid installments to reschedule.'))

        # Block rescheduling if any invoice has partial payment (live re-check)
        live_partials = []
        for schedule in unpaid_schedules:
            inv = schedule.invoice_id
            if inv and inv.state == 'posted' and 0 < inv.amount_residual < inv.amount_total:
                live_partials.append(
                    _('Installment #%s (%s): paid %s, still owed %s') % (
                        schedule.installment_number, inv.name,
                        inv.amount_total - inv.amount_residual,
                        inv.amount_residual,
                    )
                )
        if live_partials:
            raise UserError(_(
                'Cannot reschedule: the following invoices have partial payments.\n'
                'Fully pay or cancel them first:\n\n%s'
            ) % '\n'.join(live_partials))

        # Forgive penalties if requested
        if self.penalty_handling == 'forgive' and self.total_penalties > 0:
            for schedule in unpaid_schedules.filtered(lambda s: s.late_fee > 0):
                schedule.write({
                    'late_fee': 0.0,
                    'late_fee_forgiven': True,
                    'forgiveness_reason': f'Forgiven during rescheduling: {self.reason}',
                    'forgiven_by': self.env.user.id,
                    'forgiven_date': fields.Date.today(),
                })

        # Get the last paid installment to determine next due date
        last_paid = paid_schedules.sorted('installment_number')[-1] if paid_schedules else None

        # Calculate starting date for new schedule
        if last_paid:
            next_due_date = last_paid.due_date + relativedelta(months=1)
        else:
            self.plan_id._compute_first_installment_date()
            next_due_date = self.plan_id.first_installment_date

        # Cancel / reset draft invoices linked to unpaid schedules
        draft_invoices = unpaid_schedules.mapped('invoice_id').filtered(
            lambda inv: inv.state == 'draft'
        )
        if draft_invoices:
            draft_invoices.button_cancel()

        # Reset posted-but-unpaid invoices to draft then cancel
        posted_unpaid = unpaid_schedules.mapped('invoice_id').filtered(
            lambda inv: inv.state == 'posted'
            and inv.payment_state in ('not_paid', 'nothing_to_pay')
        )
        if posted_unpaid:
            posted_unpaid.button_draft()
            posted_unpaid.button_cancel()

        # Delete all unpaid schedules
        unpaid_schedules.unlink()

        # Create new schedule entries using live values
        new_schedules = []
        starting_installment_num = live_paid_count + 1

        # New monthly installment based on live remaining
        base_for_schedule = live_remaining
        if self.apply_rescheduling_fee:
            base_for_schedule += self.rescheduling_fee
        if self.penalty_handling == 'add_to_remaining':
            base_for_schedule += self.total_penalties

        # Recalculate new monthly from live remaining
        if self.apply_new_interest and self.new_interest_rate > 0:
            monthly_rate = self.new_interest_rate / 100 / 12
            n = self.new_duration_months
            if self.interest_type == 'reducing' and monthly_rate > 0:
                live_monthly_new = round(
                    base_for_schedule * monthly_rate * ((1 + monthly_rate) ** n)
                    / (((1 + monthly_rate) ** n) - 1), 2
                )
            else:
                total_int = base_for_schedule * (self.new_interest_rate / 100) * (n / 12)
                live_monthly_new = round((base_for_schedule + total_int) / n, 2)
        else:
            live_monthly_new = round(base_for_schedule / self.new_duration_months, 2)

        # remaining_principal starts from base_for_schedule
        # (fee + penalties already included in base_for_schedule above)
        remaining_principal = base_for_schedule

        for i in range(self.new_duration_months):
            due_date = next_due_date + relativedelta(months=i)

            # Calculate interest and principal portions
            is_last = (i == self.new_duration_months - 1)
            if self.apply_new_interest and self.new_interest_rate > 0:
                if self.interest_type == 'reducing':
                    monthly_rate = self.new_interest_rate / 100 / 12
                    interest_amount = remaining_principal * monthly_rate
                    principal_amount = live_monthly_new - interest_amount
                    if is_last:
                        principal_amount = remaining_principal
                        interest_amount = live_monthly_new - principal_amount
                    principal_amount = min(principal_amount, remaining_principal)
                    remaining_principal = max(remaining_principal - principal_amount, 0.0)
                else:  # flat
                    total_interest = base_for_schedule * \
                        (self.new_interest_rate / 100) * (self.new_duration_months / 12)
                    interest_amount = total_interest / self.new_duration_months
                    principal_amount = live_monthly_new - interest_amount
            else:
                interest_amount = 0.0
                principal_amount = remaining_principal if is_last else live_monthly_new
                remaining_principal = max(remaining_principal - principal_amount, 0.0)

            # On the last installment, use exact remaining to eliminate rounding gap
            installment_amount = (
                round(principal_amount + interest_amount, 2) if is_last else live_monthly_new
            )
            new_schedules.append({
                'plan_id': self.plan_id.id,
                'installment_number': starting_installment_num + i,
                'due_date': due_date,
                'amount': installment_amount,
                'principal_amount': principal_amount,
                'interest_amount': interest_amount,
                'state': 'pending',
            })

        # Create new schedule records
        new_schedule_records = self.env['installment.schedule'].create(new_schedules)

        # Update plan duration using live paid count
        self.plan_id.write({
            'duration_type': 'custom',
            'custom_duration': live_paid_count + self.new_duration_months,
        })

        # Auto-create draft invoices for all new schedules
        created_invoices = self.env['account.move']
        for schedule in new_schedule_records:
            try:
                invoice = schedule._create_invoice()
                created_invoices |= invoice
            except Exception as e:
                _logger.warning('Could not create invoice for schedule #%s: %s',
                                schedule.installment_number, e)

        sym = self.currency_id.symbol or ''
        # Log rescheduling in chatter using LIVE values
        message_body = f"""
═══════════════════════════════════════════════════════
INSTALLMENT PLAN RESCHEDULED
═══════════════════════════════════════════════════════

Type: {dict(self._fields['reschedule_type'].selection).get(self.reschedule_type)}
Reason: {self.reason}

───────────────────────────────────────────────────────
CHANGES:
───────────────────────────────────────────────────────
• Paid Installments: {live_paid_count}
• Unpaid (before reschedule): {live_unpaid_count} months
• New Duration: {self.new_duration_months} months
• Previous Monthly: {live_monthly:,.2f} {sym}
• New Monthly: {live_monthly_new:,.2f} {sym}

───────────────────────────────────────────────────────
FINANCIAL DETAILS:
───────────────────────────────────────────────────────
• Remaining Amount (before reschedule): {live_remaining:,.2f} {sym}
"""

        if self.total_penalties > 0:
            message_body += f"• Penalties: {self.total_penalties:,.2f} {self.currency_id.symbol} "
            if self.penalty_handling == 'forgive':
                message_body += "(Forgiven)\n"
            elif self.penalty_handling == 'add_to_remaining':
                message_body += "(Added to remaining)\n"
            else:
                message_body += "(Kept separate)\n"

        if self.apply_rescheduling_fee:
            message_body += f"• Rescheduling Fee: {self.rescheduling_fee:,.2f} {self.currency_id.symbol}\n"

        if self.apply_new_interest:
            message_body += f"• New Interest Rate: {self.new_interest_rate}% ({self.interest_type})\n"
            message_body += f"• New Interest Amount: {self.new_total_interest:,.2f} {self.currency_id.symbol}\n"

        message_body += f"\n>>> NEW TOTAL AMOUNT: {self.new_total_amount:,.2f} {self.currency_id.symbol} <<<\n"

        if self.notes:
            message_body += f"\nNotes: {self.notes}\n"

        message_body += f"\n───────────────────────────────────────────────────────\nRescheduled by: {self.env.user.name}\nDate: {fields.Datetime.now()}\n═══════════════════════════════════════════════════════"

        self.plan_id.message_post(
            body=message_body,
            subject=_('Installment Plan Rescheduled'),
            message_type='notification'
        )

        # Send SMS to customer
        if self.send_sms_notification:
            try:
                if self.partner_id.phone:
                    phone_number = self.partner_id.phone

                    # Create detailed SMS body based on reschedule type
                    if self.reschedule_type == 'extend':
                        sms_intro = _('INSTALLMENT EXTENDED')
                        payment_change = _('Your monthly payment has been REDUCED.')
                    else:
                        sms_intro = _('INSTALLMENT SHORTENED')
                        payment_change = _('Your monthly payment has been INCREASED.')

                    sms_body = _(
                        '%s: Dear %s, your installment plan %s has been rescheduled. '
                        '%s '
                        'OLD: %s %s/month for %d months. '
                        'NEW: %s %s/month for %d months. '
                        'Next payment due: %s. '
                    ) % (
                        sms_intro,
                        self.partner_id.name,
                        self.plan_id.name,
                        payment_change,
                        self.current_monthly_amount,
                        self.currency_id.symbol,
                        self.current_unpaid_installments,
                        self.new_monthly_installment,
                        self.currency_id.symbol,
                        self.new_duration_months,
                        next_due_date.strftime('%d-%b-%Y')
                    )

                    # Add fee information if applicable
                    if self.apply_rescheduling_fee and self.rescheduling_fee > 0:
                        sms_body += _('Rescheduling fee: %s %s. ') % (
                            self.rescheduling_fee,
                            self.currency_id.symbol
                        )

                    # Add penalty information if applicable
                    if self.total_penalties > 0:
                        if self.penalty_handling == 'forgive':
                            sms_body += _('Late fees of %s %s have been FORGIVEN. ') % (
                                self.total_penalties,
                                self.currency_id.symbol
                            )
                        elif self.penalty_handling == 'add_to_remaining':
                            sms_body += _('Late fees of %s %s added to installments. ') % (
                                self.total_penalties,
                                self.currency_id.symbol
                            )

                    sms_body += _('For details, please contact us. Thank you!')

                    # Send SMS using _message_sms method
                    self.plan_id._message_sms(
                        body=sms_body,
                        partner_ids=self.partner_id.ids,
                    )

                    self.plan_id.message_post(
                        body=_('✓ Rescheduling SMS sent to %s (%s)\nMessage: %s') % (
                            self.partner_id.name,
                            phone_number,
                            sms_body
                        ),
                        message_type='notification'
                    )
                else:
                    self.plan_id.message_post(
                        body=_('⚠ SMS not sent: Customer phone number not available'),
                        message_type='notification'
                    )
            except Exception as e:
                self.plan_id.message_post(
                    body=_('✗ Failed to send SMS: %s') % str(e),
                    message_type='notification'
                )
        else:
            self.plan_id.message_post(
                body=_('ℹ SMS notification skipped (disabled by user)'),
                message_type='notification'
            )

        sym = self.currency_id.symbol or ''
        # Navigate back to the plan form — avoids ControllerNotFoundError
        self.plan_id.message_post(
            body=_(
                '✅ Rescheduled: %d new installments at %s %s/month. '
                '%d draft invoice(s) created automatically.'
            ) % (self.new_duration_months, live_monthly_new, sym, len(created_invoices)),
            subject=_('Reschedule Complete')
        )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Installment Plan'),
            'res_model': 'installment.plan',
            'res_id': self.plan_id.id,
            'view_mode': 'form',
            'target': 'current',
        }
