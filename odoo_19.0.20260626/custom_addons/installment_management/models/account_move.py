# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    installment_plan_id = fields.Many2one(
        'installment.plan',
        string='Installment Plan',
        readonly=True,
        copy=False,
        help='Linked installment plan'
    )
    installment_schedule_id = fields.Many2one(
        'installment.schedule',
        string='Installment Schedule',
        readonly=True,
        copy=False,
        help='Specific installment schedule entry'
    )
    is_down_payment_invoice = fields.Boolean(
        string='Down Payment Invoice',
        default=False,
        copy=False,
        help='Indicates if this is a down payment invoice'
    )
    installment_schedule_ids = fields.One2many(
        'installment.schedule',
        'invoice_id',
        string='Installment Schedules',
        help='Installment schedules linked to this invoice'
    )
    investment_record_id = fields.Many2one(
        'investment.record',
        string='Investment Contract',
        readonly=True,
        copy=False,
        help='Investment contract linked to this accounting entry.',
    )

    # Invoice traceability: every money record that hangs off an investment
    # carries the A2Z voucher, so anything derived from a collection —
    # royalty, commission, journal entry, company/agency/administration split,
    # deduction — can be traced back to the invoice it came from.
    investment_voucher = fields.Char(
        string='A2Z Invoice', related='investment_record_id.maryland_voucher',
        store=True, index=True, readonly=True)
    investment_royalty_line_id = fields.Many2one(
        'investment.royalty.line',
        string='Investment Royalty Line',
        readonly=True,
        copy=False,
        help='Royalty schedule line paid by this accounting entry.',
    )
    has_installments = fields.Boolean(
        string='Has Installments',
        compute='_compute_has_installments',
        store=True
    )
    installment_count = fields.Integer(
        string='Installments',
        compute='_compute_installment_count'
    )
    commission_generated = fields.Boolean(
        string='Commission Generated Boolean',
        compute='_compute_commission_generated',
        store=True,
        help='Indicates if commission has been generated for this invoice'
    )
    commission_status = fields.Selection([
        ('not_generated', 'Not Generated'),
        ('generated', 'Generated')
    ], string='Commission Status', compute='_compute_commission_generated', store=True)
    commission_count = fields.Integer(
        string='Commission Records',
        compute='_compute_commission_count'
    )

    def _installment_is_operationally_paid(self):
        """Treat paid and fully covered in-payment invoices as settled.

        Odoo can keep an invoice in ``in_payment`` while the payment is waiting
        for bank-statement matching. For installment operations this counts as
        paid only when the residual amount is zero.
        """
        self.ensure_one()
        currency = self.currency_id or self.company_currency_id
        return (
            self.payment_state == 'paid'
            or (
                self.payment_state == 'in_payment'
                and currency.compare_amounts(self.amount_residual, 0.0) <= 0
            )
        )

    @api.depends('installment_plan_id', 'installment_schedule_id')
    def _compute_has_installments(self):
        for move in self:
            move.has_installments = bool(move.installment_plan_id or move.installment_schedule_id)

    def _compute_installment_count(self):
        for move in self:
            if move.installment_plan_id:
                move.installment_count = len(move.installment_plan_id.installment_schedule_ids)
            else:
                move.installment_count = 0

    def _compute_commission_generated(self):
        """Check if commission has been generated for this invoice"""
        # v19.0.2.1.37 FIX: no `groups=` wraps this field, so it's fetched
        # (and this `store=True` compute runs) for EVERY invoice
        # create/open — including plain Invoicing/Accounting users with no
        # ACL on commission.record at all, who would otherwise hit
        # AccessError just posting an unrelated bill.
        Commission = self.env['commission.record'].sudo()
        for move in self:
            commission_count = Commission.search_count([
                ('invoice_id', '=', move.id)
            ])
            move.commission_generated = commission_count > 0
            move.commission_status = 'generated' if commission_count > 0 else 'not_generated'

    def _compute_commission_count(self):
        """Count commission records for this invoice"""
        Commission = self.env['commission.record'].sudo()
        for move in self:
            move.commission_count = Commission.search_count([
                ('invoice_id', '=', move.id)
            ])

    def action_open_reschedule_wizard(self):
        """Open the reschedule wizard from the installment invoice list header.
        Plan is resolved from action context set by action_view_installment_invoices.
        """
        plan_id = self.env.context.get('default_installment_plan_id')
        if not plan_id:
            raise UserError(_('No installment plan found in context. Open this list from an Installment Plan record.'))
        plan = self.env['installment.plan'].browse(plan_id)
        if not plan.exists():
            raise UserError(_('Installment plan not found.'))
        if plan.state not in ('confirmed', 'in_progress'):
            raise UserError(_('Only confirmed or in-progress plans can be rescheduled.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Reschedule Installment Plan — %s') % plan.name,
            'res_model': 'installment.reschedule.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_plan_id': plan_id},
        }

    def action_view_commissions(self):
        """View commission records linked to this invoice."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Commissions — %s') % self.name,
            'res_model': 'commission.record',
            'domain': [('invoice_id', '=', self.id)],
            'view_mode': 'list,form',
            'target': 'current',
            'context': {
                'default_invoice_id': self.id,
                'search_default_group_by_employee': 1,
                'search_default_group_by_designation': 1,
            },
        }

    def action_view_installment_plan(self):
        """View linked installment plan"""
        self.ensure_one()

        if not self.installment_plan_id:
            return False

        return {
            'type': 'ir.actions.act_window',
            'name': _('Installment Plan'),
            'res_model': 'installment.plan',
            'res_id': self.installment_plan_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_installment_schedule(self):
        """View linked installment schedule"""
        self.ensure_one()

        if not self.installment_schedule_id:
            return False

        return {
            'type': 'ir.actions.act_window',
            'name': _('Installment Schedule'),
            'res_model': 'installment.schedule',
            'res_id': self.installment_schedule_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_all_installment_schedules(self):
        """View all installment schedules for the linked plan"""
        self.ensure_one()

        if not self.installment_plan_id:
            return False

        return {
            'type': 'ir.actions.act_window',
            'name': _('Installment Schedules'),
            'res_model': 'installment.schedule',
            'domain': [('plan_id', '=', self.installment_plan_id.id)],
            'view_mode': 'list,form,calendar',
            'target': 'current',
        }

    def unlink(self):
        """Block deletion of accounting documents linked to module financial activity."""
        protected = self.env['account.move']
        reasons = []
        Commission = self.env['commission.record'].sudo()
        Withdrawal = self.env['commission.withdrawal'].sudo()
        Receipt = self.env['installment.payment.receipt'].sudo()
        Refund = self.env['installment.payment.refund'].sudo()
        Royalty = self.env['investment.royalty.line'].sudo()
        Investment = self.env['investment.record'].sudo()
        for move in self:
            move_reasons = []
            if move.state == 'posted':
                move_reasons.append(_('posted journal entry/invoice'))
            if move.payment_state and move.payment_state not in ('not_paid', 'legacy'):
                move_reasons.append(_('registered payment or reconciliation'))
            if move.installment_plan_id or move.installment_schedule_id or move.installment_schedule_ids:
                move_reasons.append(_('installment plan or schedule'))
            if move.investment_record_id or move.investment_royalty_line_id:
                move_reasons.append(_('investment or royalty transaction'))
            if Commission.search_count([('invoice_id', '=', move.id)]):
                move_reasons.append(_('commission records'))
            if Withdrawal.search_count([('invoice_id', '=', move.id)]):
                move_reasons.append(_('commission withdrawal'))
            if Receipt.search_count([('journal_entry_id', '=', move.id)]):
                move_reasons.append(_('payment receipt'))
            if Refund.search_count([('journal_entry_id', '=', move.id)]):
                move_reasons.append(_('refund/credit transaction'))
            if Royalty.search_count([('payment_move_id', '=', move.id)]):
                move_reasons.append(_('royalty payment'))
            if Investment.search_count([('receipt_move_id', '=', move.id)]):
                move_reasons.append(_('investment funding'))
            if move_reasons:
                protected |= move
                reasons.append('%s: %s' % (move.display_name, ', '.join(move_reasons)))
        if protected:
            message = _(
                'These accounting documents cannot be deleted because they are part of the financial audit trail:\n%s\n\n'
                'Cancel/reverse, unreconcile, refund, or create a credit note through the authorized accounting workflow.'
            ) % '\n'.join(reasons)
            raise UserError(message)
        return super().unlink()

    def write(self, vals):
        """Sync commission-withdrawal state on invoice state changes."""
        result = super(AccountMove, self).write(vals)
        if 'state' in vals or 'payment_state' in vals:
            self._installment_invoice_change_hooks(vals)
        return result

    def _invoice_paid_hook(self):
        """Framework hook fired from reconciliation when invoices transition to
        'paid' / 'in_payment'.

        This is the RELIABLE trigger in Odoo 19: ``payment_state`` is a
        computed-stored field whose update during reconciliation bypasses the
        public ``write()`` override, so hooking ``write`` never fired on payment.
        ``_invoice_paid_hook`` is called by ``account.move.line._reconcile_post_hook``
        for exactly the invoices that just became paid/in_payment — so the paid
        sync + commission generation happen here.
        """
        res = super()._invoice_paid_hook()
        for move in self:
            # Covers both sides:
            #  - customer out_invoice linked to a plan -> paid-sync + commission generation
            #  - vendor in_invoice/in_receipt linked to a commission withdrawal -> withdrawal
            #    auto-marked paid (the helper's withdrawal sync runs for any move type).
            move._installment_invoice_change_hooks({'payment_state': move.payment_state})
        return res

    def _installment_invoice_change_hooks(self, vals):
        """Run when an invoice's state/payment_state changes (write / paid hook).

        This is a SYSTEM synchronization hook, not a manual CRUD action by
        whoever happens to be posting/reconciling the invoice (an accountant,
        a bank-statement import, a portal payment...). It must not silently
        no-op because that user isn't the installment plan's own salesperson
        or an Installment Manager — `installment_schedule_user_rule` /
        `installment_plan_user_rule` (ir.rule: ``user_id = current user``)
        and `group_installment_user`'s read-only ACL on commission.record
        used to filter searches down to nothing / block writes for anyone
        else, so schedules never flipped to 'paid' and commissions never
        generated for those users — with no visible error. Sudo throughout.
        """
        self = self.sudo()

        # POLICY: commissions are NOT created when the invoice is merely
        # posted/confirmed. They are generated only once the invoice is
        # actually collected (payment_state 'in_payment' or 'paid') — see
        # the payment_state branch below. This keeps the books clean: an
        # employee only earns (and can withdraw) commission on money the
        # company has actually received.

        # Find commission withdrawals linked to these invoices
        withdrawals = self.env['commission.withdrawal'].sudo().search([
            ('invoice_id', 'in', self.ids)
        ])
        if withdrawals:
            # Trigger state synchronization
            withdrawals._sync_state_with_invoice()

        # REAL-TIME SYNC: Auto-sync installment schedule status when payment_state changes
        # This handles accountants reconciling payments from Accounting module
        if 'payment_state' in vals:
            ICP = self.env['ir.config_parameter'].sudo()
            sync_installments = ICP.get_param(
                'installment_management.enable_installment_payment_sync',
                'True'
            ) == 'True'
            sync_structures = ICP.get_param(
                'installment_management.enable_structure_payment_sync',
                'True'
            ) == 'True'
            for move in self:
                # Find installment schedules linked to this invoice
                schedules = self.env['installment.schedule']
                if sync_installments:
                    schedules = self.env['installment.schedule'].sudo().search([
                        ('invoice_id', '=', move.id),
                        ('state', '!=', 'paid')  # Only sync if not already paid
                    ])
                if sync_installments and schedules:
                    # Trigger real-time sync
                    for schedule in schedules:
                        try:
                            schedule._sync_with_invoice_payment()
                        except Exception as e:
                            # Log error but don't block invoice reconciliation
                            move.message_post(
                                body=_('Failed to sync installment #%s: %s') % (
                                    schedule.installment_number, str(e)
                                ),
                                message_type='notification'
                            )

                # Also sync payment structures (Booking Money/Down Payment)
                structures = self.env['installment.payment.structure']
                if sync_structures:
                    structures = self.env['installment.payment.structure'].sudo().search([
                        ('invoice_id', '=', move.id),
                        ('is_paid', '=', False)
                    ])
                if sync_structures and structures:
                    for structure in structures:
                        try:
                            structure._sync_with_invoice_payment()
                        except Exception as e:
                            move.message_post(
                                body=_('Failed to sync upfront payment %s: %s') % (
                                    structure.payment_type_name, str(e)
                                ),
                                message_type='notification'
                            )

            # Auto-generate/advance commissions when invoice is paid/in_payment
            auto_commission = ICP.get_param(
                'installment_management.enable_auto_commission', 'True'
            ) == 'True'
            if auto_commission:
                for move in self:
                    if (move.installment_plan_id
                            and move.payment_state in ('in_payment', 'paid')
                            and move.move_type == 'out_invoice'):
                        try:
                            move._generate_commissions_for_invoice()
                        except Exception as e:
                            _logger.error(
                                'Auto-commission failed for invoice %s: %s',
                                move.name, e
                            )
                            move.message_post(body=_(
                                'Automatic commission generation failed for this invoice: '
                                '%s. Use "Generate Commission" manually or contact an '
                                'administrator.') % e)
        return

    def action_generate_commission_manual(self):
        """
        Manual action to generate commissions for paid invoices
        Can be called from UI button or action menu
        Skips duplicates automatically
        """
        generated_count = 0
        skipped_count = 0
        in_payment_count = 0
        error_count = 0
        errors = []

        for move in self.sudo():
            # Only process invoices that are paid, or in payment with no
            # residual amount left to collect.
            if not move._installment_is_operationally_paid():
                error_count += 1
                errors.append(_('Invoice %s is not paid yet!') % move.name)
                continue

            if not move.installment_plan_id:
                error_count += 1
                errors.append(_('Invoice %s is not linked to an installment plan!') % move.name)
                continue

            # Check if commissions already exist - SKIP instead of error
            existing = self.env['commission.record'].sudo().search_count([
                ('invoice_id', '=', move.id)
            ])

            if existing > 0:
                skipped_count += 1
                continue

            # Count in_payment invoices
            if move.payment_state == 'in_payment':
                in_payment_count += 1

            # Generate commissions
            try:
                move._generate_commissions_for_invoice()
                generated_count += 1
            except Exception as e:
                error_count += 1
                errors.append(_('Invoice %s: %s') % (move.name, str(e)))

        # Build result message
        message = _('Commission Generation Complete!\n\n')
        message += _('Total Selected: %d\n') % len(self)
        message += _('Generated: %d\n') % generated_count
        message += _('Skipped (duplicates): %d\n') % skipped_count

        if in_payment_count > 0:
            message += _('\nNote: %d invoice(s) are In Payment with zero residual and were treated as paid for operations.\n') % in_payment_count

        if error_count > 0:
            message += _('\nErrors: %d\n') % error_count
            message += '\n'.join(errors[:5])  # Show first 5 errors
            if len(errors) > 5:
                message += _('\n... and %d more errors') % (len(errors) - 5)

        # Determine notification type
        if error_count > 0 and generated_count == 0:
            notification_type = 'danger'
            title = _('Error')
        elif error_count > 0:
            notification_type = 'warning'
            title = _('Partial Success')
        else:
            notification_type = 'success'
            title = _('Success')

        # Return success message
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': title,
                'message': message,
                'type': notification_type,
                'sticky': True,
            }
        }

    def _generate_commissions_for_invoice(self, initial_state=None):
        """Generate commission records for this invoice — ONLY once it is being
        collected — and put them straight into the withdrawable 'approved' state.

        Policy (per management): an employee earns commission only on money the
        company has actually received. So commissions are created when the
        invoice's payment_state is 'in_payment' or 'paid', and they are created
        already 'approved' so the employee can immediately request a withdrawal.
        Nothing is generated while the invoice is only posted/awaiting payment.

        :param initial_state: ignored, kept for backward-compatibility with
                              existing callers.
        """
        self.ensure_one()

        # Gate: only generate for in-payment / paid invoices.
        if self.payment_state not in ('in_payment', 'paid'):
            return 0

        # This is a SYSTEM side effect of money being collected (triggered by
        # reconciliation, a bank import, a portal payment, or any user with
        # plain Invoicing rights) — not a manual CRUD action by the current
        # user. It must not depend on that user's per-record visibility.
        # `installment_plan_user_rule`/`group_installment_user`'s read-only
        # ACL on commission.record silently blocked this for anyone who
        # wasn't an Installment Manager AND the plan's own salesperson: the
        # plan (ir.rule: user_id = current user) or the final
        # `action_approve()` write (ACL: group_installment_user is
        # read-only) would raise an AccessError with the generic "top-secret
        # records" message, caught by the caller's blanket
        # `except Exception` and logged as a WARNING only — commissions
        # silently stayed uncreated or stuck 'pending' with no visible error
        # anywhere in the UI. Sudo the whole chain so it always completes.
        move = self.sudo()
        plan = move.installment_plan_id

        # Find payment structure line linked to this invoice
        payment_structure = self.env['installment.payment.structure'].sudo().search([
            ('invoice_id', '=', move.id),
            ('plan_id', '=', plan.id)
        ], limit=1)

        # If commissions already exist for this invoice, make sure any that are
        # not yet approved get approved (idempotent on re-trigger).
        Commission = self.env['commission.record'].sudo()
        existing_commissions = Commission.search([
            ('invoice_id', '=', move.id)
        ])
        if existing_commissions:
            for commission in existing_commissions.filtered(
                lambda c: c.state in ('forecast', 'new', 'pending')
            ):
                try:
                    commission.action_approve()
                except Exception as e:
                    _logger.warning('Failed to approve commission %s: %s', commission.id, e)
            return len(existing_commissions)

        # CREATE new commission records for this invoice (engine creates 'pending')
        plan._generate_commission_for_invoice(move, payment_structure)

        new_commissions = Commission.search([
            ('invoice_id', '=', move.id)
        ])
        created_count = 0
        approval_errors = []
        for commission in new_commissions:
            try:
                commission.action_approve()   # → 'approved' (ready to withdraw)
                created_count += 1
            except Exception as e:
                # With the sudo() above this should never happen from an ACL/ir.rule
                # denial anymore — if it still does, surface it in the chatter (not
                # just the server log) so it isn't silently invisible again.
                _logger.error('Auto-approval failed for commission %s: %s', commission.id, e)
                approval_errors.append('%s: %s' % (commission.name, e))

        if approval_errors:
            plan.message_post(body=_(
                'Commission(s) were created for invoice %(invoice)s but could not be '
                'auto-approved: %(errors)s. They remain Pending — approve manually.'
            ) % {'invoice': move.name, 'errors': '; '.join(approval_errors)})

        if created_count > 0:
            payment_type_name = payment_structure.payment_type_name if payment_structure else 'Payment'
            plan.message_post(
                body=_('Created %d approved commission record(s) for %s invoice %s '
                       '(invoice %s) — ready to withdraw.') % (
                    created_count, payment_type_name, move.name,
                    dict(move._fields['payment_state'].selection).get(
                        move.payment_state, move.payment_state)
                ),
                subject=_('Commissions Generated & Approved')
            )

        return created_count

    def _send_commission_approval_sms(self, commission, payment_structure=None):
        """Send SMS notification when commission is auto-approved after invoice payment"""
        employee = commission.employee_id
        phone = employee.mobile_phone or employee.work_phone or employee.private_phone

        if not phone:
            return

        payment_type = payment_structure.payment_type_name if payment_structure else 'payment'

        message = _(
            'Dear %s, Your commission of %s %s has been approved after %s received for %s. '
            'You can now request withdrawal. Thank you!'
        ) % (
            employee.name,
            commission.commission_amount,
            commission.currency_id.symbol,
            payment_type,
            self.installment_plan_id.name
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

    @api.model
    def _cron_generate_commissions(self):
        """
        Cron job to automatically generate commissions for paid/in-payment invoices
        Only runs if enabled in settings
        """
        # Check if cron is enabled in settings
        ICP = self.env['ir.config_parameter'].sudo()
        enable_cron = ICP.get_param('installment_management.enable_commission_cron', 'False') == 'True'

        if not enable_cron:
            return

        # Find all invoices that are paid or in_payment, linked to installment plans, and don't have commissions yet
        invoices_needing_commission = self.search([
            ('move_type', '=', 'out_invoice'),
            ('payment_state', 'in', ['in_payment', 'paid']),
            ('installment_plan_id', '!=', False),
        ])

        # Filter out invoices that already have commissions
        invoices_to_process = invoices_needing_commission.filtered(
            lambda inv: inv._installment_is_operationally_paid()
            and not self.env['commission.record'].search_count([('invoice_id', '=', inv.id)])
        )

        if not invoices_to_process:
            return

        # Generate commissions for each invoice
        success_count = 0
        error_count = 0

        for invoice in invoices_to_process:
            try:
                invoice._generate_commissions_for_invoice()
                success_count += 1
            except Exception as e:
                error_count += 1
                # Log error
                invoice.message_post(
                    body=_('Cron commission generation failed: %s') % str(e),
                    subject=_('Commission Generation Error')
                )

        # Log summary
        IrLogging = self.env['ir.logging']
        IrLogging.sudo().create({
            'name': 'Commission Cron Job',
            'type': 'server',
            'level': 'info',
            'message': _('Commission generation completed: %d success, %d errors') % (success_count, error_count),
            'path': 'installment_management.cron',
            'func': '_cron_generate_commissions',
            'line': '0',  # required field on ir.logging
        })
