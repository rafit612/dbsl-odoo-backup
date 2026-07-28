# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

from .precision_utils import rate_compare, rate_round


class InstallmentPaymentType(models.Model):
    _name = 'installment.payment.type'
    _description = 'Installment Payment Type'
    _order = 'sequence, name'

    name = fields.Char(
        string='Payment Type Name',
        required=True,
        help='Name of the payment type (e.g., Booking Money, Down Payment, Construction Payment)'
    )
    code = fields.Char(
        string='Code',
        help='Unique code for programmatic lookup (e.g., BOOK, DOWN, INSTALL).',
        index=True,
    )
    sequence = fields.Integer(
        string='Sequence',
        default=10,
        help='Display order'
    )
    description = fields.Text(
        string='Description',
        help='Description of this payment type'
    )
    trigger_event = fields.Selection([
        ('on_invoice', 'On Invoice Issued'),
        ('on_payment', 'On Payment Received'),
        ('yearly', 'Yearly / Periodic'),
        ('on_milestone', 'On Construction Milestone'),
        ('manual', 'Manual'),
    ], string='Trigger',
        default='on_payment',
        help='Documentation only — when this commission is conceptually earned. '
             'Future automation can hook into this value.'
    )
    category = fields.Selection([
        ('sale', 'Sale'),
        ('investment', 'Investment'),
    ], string='Category', default='sale', required=True,
        help='Sale: Booking, Down Payment, Installment, etc.\n'
             'Investment: Referral, Royalty commission types.')

    active = fields.Boolean(
        string='Active',
        default=True,
        help='If unchecked, this payment type will not be available for selection'
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
    )

    # ── Min / Max Amount Rules ────────────────────────────────────
    amount_basis = fields.Selection([
        ('fixed', 'Fixed Amount'),
        ('percent_of_total', '% of Total Plan Amount'),
        ('percent_of_selling_price', '% of Selling Price'),
        ('per_unit_area', 'Per Unit Area (e.g. per Katha)'),
    ], string='Amount Basis', default='percent_of_total',
        help='How the min/max for this payment type is measured.')
    min_percent = fields.Float('Min %', digits='Commission Rate',
        help='Minimum percentage allowed (when basis is percent-based).')
    max_percent = fields.Float('Max %', digits='Commission Rate',
        help='Maximum percentage allowed (when basis is percent-based).')
    min_amount = fields.Monetary('Min Amount', currency_field='currency_id',
        help='Minimum fixed amount allowed.')
    max_amount = fields.Monetary('Max Amount', currency_field='currency_id',
        help='Maximum fixed amount allowed. 0 = no upper limit.')
    per_unit_amount = fields.Monetary('Amount per Unit Area', currency_field='currency_id',
        help='Fixed amount charged per unit (e.g. 500 BDT per Katha).')
    per_unit_uom_id = fields.Many2one('uom.uom', string='Per Unit (UoM)',
        help='Unit of measure for per-unit pricing (e.g. Katha, Sq Ft).')
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )

    # ── Company / Director Share Lines ───────────────────────────
    share_line_ids = fields.One2many(
        'installment.payment.type.share',
        'payment_type_id',
        string='Distribution Shares',
    )
    total_share_percent = fields.Float(
        'Total Share %',
        compute='_compute_share_totals',
        store=True,
        digits='Commission Rate',
    )
    remainder_percent = fields.Float(
        'Remainder %',
        compute='_compute_share_totals',
        store=True,
        digits='Commission Rate',
        help='Percentage not allocated to any share — goes to commission pool / reserve.',
    )

    @api.depends('share_line_ids.percentage')
    def _compute_share_totals(self):
        for rec in self:
            total = sum(rec.share_line_ids.mapped('percentage'))
            rec.total_share_percent = total
            rec.remainder_percent = rate_round(rec.env, 100.0 - total)

    @api.constrains('share_line_ids')
    def _check_share_total(self):
        for rec in self:
            total = sum(rec.share_line_ids.mapped('percentage'))
            if rate_compare(rec.env, total, 100.0) > 0:
                raise ValidationError(
                    _('"%s" distribution shares total %.2f%% — cannot exceed 100%%.') % (rec.name, total)
                )

    def _validate_amount(self, amount, plan):
        """Validate that `amount` is within the allowed min/max for this payment type on `plan`.
        Raises ValidationError if out of range.
        """
        self.ensure_one()
        if not self.amount_basis:
            return
        basis = self.get_effective_min_max(plan)
        if not basis:
            return
        min_val = basis.get('min', 0.0)
        max_val = basis.get('max', 0.0)
        label = self.name
        if min_val and amount < min_val:
            raise ValidationError(
                _('%(type)s amount %(amount)s is below the minimum %(min)s.') % {
                    'type': label, 'amount': amount, 'min': min_val,
                }
            )
        if max_val and amount > max_val:
            raise ValidationError(
                _('%(type)s amount %(amount)s exceeds the maximum %(max)s.') % {
                    'type': label, 'amount': amount, 'max': max_val,
                }
            )

    def get_effective_min_max(self, plan):
        """Return effective min/max dict for this payment type on the given plan.
        Priority: product-level override → project-level override → payment type own settings.
        Returns dict {'min': X, 'max': Y, 'basis': Z} or {}.
        """
        self.ensure_one()
        MinMax = self.env['installment.payment.min.max.rule']

        # 1. Product-level override
        product_tmpl_ids = plan.product_line_ids.mapped('product_id.product_tmpl_id').ids
        if product_tmpl_ids:
            rule = MinMax.search([
                ('payment_type_id', '=', self.id),
                ('parent_product_tmpl_id', 'in', product_tmpl_ids),
            ], limit=1)
            if rule:
                return rule._to_dict(plan)

        # 2. Project-level override
        if plan.project_id:
            rule = MinMax.search([
                ('payment_type_id', '=', self.id),
                ('parent_project_id', '=', plan.project_id.id),
            ], limit=1)
            if rule:
                return rule._to_dict(plan)

        # 3. Payment type own settings
        return self._own_min_max(plan)

    def _own_min_max(self, plan):
        """Compute min/max from this payment type's own fields."""
        self.ensure_one()
        basis = self.amount_basis
        if not basis:
            return {}
        if basis in ('percent_of_total', 'percent_of_selling_price'):
            if basis == 'percent_of_selling_price':
                ref = plan.plan_re_total_price or plan.total_amount
            else:
                ref = plan.total_amount
            if not ref:
                return {}
            return {
                'min': (self.min_percent / 100.0) * ref if self.min_percent else 0.0,
                'max': (self.max_percent / 100.0) * ref if self.max_percent else 0.0,
                'basis': basis,
            }
        if basis == 'fixed':
            return {'min': self.min_amount, 'max': self.max_amount, 'basis': basis}
        if basis == 'per_unit_area' and self.per_unit_uom_id and plan.plan_re_size_unit_id:
            size_in_uom = plan.plan_re_size_unit_id._compute_quantity(
                plan.plan_re_size, self.per_unit_uom_id)
            unit_amt = self.per_unit_amount * size_in_uom
            return {'min': unit_amt, 'max': unit_amt, 'basis': basis}
        return {}

    def _post_share_distribution(self, amount, plan, journal, payment_date, ref):
        """Post journal entries to distribute `amount` among share_line_ids.

        For each share line with an account_id, a journal entry line is created:
        - Debit: journal's default account (the bank/cash that received the payment)
        - Credit: share_line.account_id

        This is called AFTER the main payment journal entry is created and posted.
        The distribution entry is a separate 'entry' move for audit purposes.

        Args:
            amount: total payment amount being split
            plan: installment.plan record
            journal: account.journal (bank/cash) where payment was received
            payment_date: date of the payment
            ref: reference string for the journal entries
        """
        self.ensure_one()
        if not self.share_line_ids:
            return

        lines = []
        total_distributed = 0.0

        for share in self.share_line_ids.sorted('sequence'):
            if not share.account_id:
                continue  # Skip shares without a configured account
            share_amount = plan.currency_id.round(amount * share.percentage / 100.0)
            if share_amount <= 0:
                continue
            total_distributed += share_amount
            beneficiary_name = share.beneficiary_partner_id.name if share.beneficiary_partner_id else dict(share._fields['beneficiary_type'].selection).get(share.beneficiary_type, share.beneficiary_type)
            line_name = _('%(ref)s — %(type)s share: %(name)s (%(pct)s%%)') % {
                'ref': ref,
                'type': self.name,
                'name': beneficiary_name,
                'pct': share.percentage,
            }
            lines.append((0, 0, {
                'name': line_name,
                'account_id': share.account_id.id,
                'debit': 0.0,
                'credit': share_amount,
                'partner_id': share.beneficiary_partner_id.id if share.beneficiary_partner_id else plan.partner_id.id,
                'analytic_distribution': {},
            }))

        if not lines:
            return

        # Balancing debit line
        debit_account = journal.default_account_id
        if not debit_account:
            return  # Cannot create entry without a debit account

        lines.append((0, 0, {
            'name': _('%(ref)s — Distribution debit (%(type)s)') % {
                'ref': ref,
                'type': self.name,
            },
            'account_id': debit_account.id,
            'debit': total_distributed,
            'credit': 0.0,
            'partner_id': plan.partner_id.id,
            'analytic_distribution': {},
        }))

        move_vals = {
            'move_type': 'entry',
            'journal_id': journal.id,
            'date': payment_date,
            'ref': _('Distribution — %(ref)s') % {'ref': ref},
            'partner_id': plan.partner_id.id,
            'company_id': plan.company_id.id,
            'line_ids': lines,
        }

        move = self.env['account.move'].create(move_vals)
        move.action_post()

        # Log to the plan
        share_details = []
        for share in self.share_line_ids.sorted('sequence'):
            if not share.account_id:
                continue
            share_amount = plan.currency_id.round(amount * share.percentage / 100.0)
            if share_amount > 0:
                name = share.beneficiary_partner_id.name if share.beneficiary_partner_id else dict(share._fields['beneficiary_type'].selection).get(share.beneficiary_type, share.beneficiary_type)
                share_details.append(f'{name}: {share_amount} {plan.currency_id.symbol} ({share.percentage}%)')

        if share_details:
            plan.message_post(
                body=_(
                    '📊 Distribution posted for %(type)s:<br/>%(details)s<br/>'
                    'Journal Entry: %(entry)s'
                ) % {
                    'type': self.name,
                    'details': '<br/>'.join(share_details),
                    'entry': move.name,
                },
                subject=_('Share Distribution Posted'),
            )

    _name_company_uniq = models.Constraint(
        'UNIQUE(name, company_id)',
        'Payment type name must be unique per company!',
    )


class InstallmentPaymentStructure(models.Model):
    _name = 'installment.payment.structure'
    _description = 'Installment Payment Structure Line'
    _order = 'sequence, id'

    plan_id = fields.Many2one(
        'installment.plan',
        string='Installment Plan',
        required=True,
        ondelete='cascade',
        index=True
    )
    sequence = fields.Integer(
        string='Sequence',
        default=10,
        help='Display order'
    )
    payment_type_id = fields.Many2one(
        'installment.payment.type',
        string='Payment Type',
        required=True,
        help='Select or create a payment type'
    )
    payment_type_name = fields.Char(
        string='Payment Type Name',
        related='payment_type_id.name',
        store=True,
        readonly=True
    )
    name = fields.Char(
        string='Description',
        help='Optional custom description for this payment'
    )
    amount = fields.Monetary(
        string='Amount',
        required=True,
        currency_field='currency_id',
        help='Payment amount'
    )
    percentage = fields.Float(
        string='% of Total',
        compute='_compute_percentage',
        store=True,
        help='Percentage of total amount'
    )
    payment_date = fields.Date(
        string='Payment Date',
        help='Expected or actual payment date'
    )
    is_paid = fields.Boolean(
        string='Paid',
        default=False,
        help='Mark as paid when payment is received'
    )
    notes = fields.Text(
        string='Notes',
        help='Additional notes or conditions for this payment'
    )

    # Invoice tracking
    invoice_id = fields.Many2one(
        'account.move',
        string='Invoice',
        help='Invoice created for this payment',
        copy=False
    )
    invoice_state = fields.Selection(
        related='invoice_id.state',
        string='Invoice Status',
        store=True
    )

    # Related fields
    currency_id = fields.Many2one(
        related='plan_id.currency_id',
        store=True,
        readonly=True
    )
    company_id = fields.Many2one(
        related='plan_id.company_id',
        store=True,
        readonly=True
    )

    @api.depends('amount', 'plan_id.total_amount')
    def _compute_percentage(self):
        for record in self:
            if record.plan_id.total_amount > 0:
                record.percentage = (record.amount / record.plan_id.total_amount) * 100
            else:
                record.percentage = 0.0

    @api.onchange('percentage')
    def _onchange_percentage(self):
        """Allow entering percentage to auto-calculate amount"""
        if self.percentage > 0 and self.plan_id.total_amount > 0:
            self.amount = (self.percentage / 100) * self.plan_id.total_amount

    @api.constrains('amount')
    def _check_amount(self):
        for record in self:
            if record.amount <= 0:
                raise ValidationError(_('Payment structure amount must be greater than zero.'))
            plan = record.plan_id
            if plan and plan.use_payment_structure and plan.total_amount:
                total_structure = sum(plan.payment_structure_ids.mapped('amount'))
                if total_structure > plan.total_amount:
                    raise ValidationError(_('Total payment structure amount cannot be greater than total amount.'))

    @api.constrains('amount', 'payment_type_id', 'plan_id')
    def _check_payment_type_min_max(self):
        """Enforce the product/project/payment-type Min-Max limits.

        The amount entered for a payment type (Booking, Down Payment, etc.)
        cannot fall below the configured minimum or rise above the maximum.
        Limits resolve with priority product → project → payment type
        (see ``installment.payment.type.get_effective_min_max``). When nothing
        is configured the check is a no-op.
        """
        for record in self:
            if record.payment_type_id and record.plan_id and record.amount:
                record.payment_type_id._validate_amount(record.amount, record.plan_id)

    def action_record_payment(self):
        """
        Open wizard to record payment for this payment structure (booking money, down payment)
        Similar to installment payment recording
        """
        self.ensure_one()

        # Check if already paid
        if self.is_paid:
            from odoo.exceptions import UserError
            raise UserError(_('This payment structure has already been paid.'))

        # Check if invoice exists
        if not self.invoice_id:
            from odoo.exceptions import UserError
            raise UserError(_('No invoice found for this payment structure. Please generate invoices first.'))

        return {
            'name': _('Record Payment - %s') % self.payment_type_name,
            'type': 'ir.actions.act_window',
            'res_model': 'payment.structure.payment.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_payment_structure_id': self.id,
                'default_plan_id': self.plan_id.id,
                'default_amount': self.amount,
            }
        }

    def action_record_payment_hybrid(self, payment_vals):
        """
        Record payment for payment structure using direct journal entry (Phase 3 - Hybrid Payment)
        Similar to installment schedule payment recording

        :param payment_vals: dict containing payment details (payment_date, amount, journal_id, payment_method, etc.)
        :return: account.move (journal entry)
        """
        self.ensure_one()

        # Validate
        if not self.invoice_id:
            from odoo.exceptions import UserError
            raise UserError(_('No invoice found for this payment structure.'))

        if self.is_paid:
            from odoo.exceptions import UserError
            raise UserError(_('This payment structure is already marked as paid.'))

        invoice = self.invoice_id
        amount = payment_vals.get('amount', self.amount)

        if amount <= 0:
            from odoo.exceptions import UserError
            raise UserError(_('Payment amount must be greater than zero.'))

        if invoice.state == 'draft':
            invoice.action_post()

        if invoice.state != 'posted':
            from odoo.exceptions import UserError
            raise UserError(_('Invoice must be posted before recording payment.'))

        currency = invoice.currency_id or self.currency_id
        if currency.compare_amounts(amount, invoice.amount_residual) != 0:
            from odoo.exceptions import UserError
            raise UserError(_(
                'Payment structure payments must clear the full outstanding amount. '
                'Outstanding: %(outstanding)s, Payment: %(payment)s'
            ) % {
                'outstanding': invoice.amount_residual,
                'payment': amount,
            })

        # Get journal (bank/cash)
        journal_id = payment_vals.get('journal_id')
        if not journal_id:
            from odoo.exceptions import UserError
            raise UserError(_('Payment journal is required.'))

        journal = self.env['account.journal'].browse(journal_id)
        if journal.company_id != self.company_id:
            from odoo.exceptions import UserError
            raise UserError(_('Payment journal must belong to company %s.') % self.company_id.name)

        # Get liquidity account (where money goes - debit side)
        liquidity_account = journal.default_account_id
        if not liquidity_account:
            from odoo.exceptions import UserError
            raise UserError(_('Journal %s has no default account configured.') % journal.name)

        # Get receivable account (credit side)
        receivable_account = self.plan_id.partner_id.with_company(self.company_id).property_account_receivable_id
        if not receivable_account or (hasattr(receivable_account, 'company_id') and receivable_account.company_id.id != self.company_id.id):
            receivable_account = self.env['account.account'].search([
                ('account_type', '=', 'asset_receivable'),
                '|', ('company_ids', '=', False), ('company_ids', 'in', [self.company_id.id]),
            ], limit=1)

        if not receivable_account:
            from odoo.exceptions import UserError
            raise UserError(_('No receivable account found for company %s.') % self.company_id.name)

        # Create payment reference
        ref = payment_vals.get('payment_reference') or f"{self.plan_id.name} - {self.payment_type_name}"

        # Create payment journal entry directly (Odoo 19 compatible)
        payment_move_vals = {
            'move_type': 'entry',
            'journal_id': journal.id,
            'date': payment_vals.get('payment_date', fields.Date.today()),
            'ref': ref,
            'partner_id': self.plan_id.partner_id.id,
            'company_id': self.company_id.id,
            'line_ids': [
                # Debit: Bank/Cash (increase asset)
                (0, 0, {
                    'name': ref,
                    'account_id': liquidity_account.id,
                    'debit': amount,
                    'credit': 0.0,
                    'partner_id': self.plan_id.partner_id.id,
                    # Odoo 19: analytic_distribution cannot be NULL/False
                    # Empty dict {} = "no analytics needed" (bypasses mandatory check)
                    # Payment lines don't need cost center tracking - that's on the invoice
                    'analytic_distribution': {},
                }),
                # Credit: Accounts Receivable (decrease receivable)
                (0, 0, {
                    'name': ref,
                    'account_id': receivable_account.id,
                    'debit': 0.0,
                    'credit': amount,
                    'partner_id': self.plan_id.partner_id.id,
                    # Receivable lines are balance sheet accounts, no analytics needed
                    'analytic_distribution': {},
                }),
            ],
        }

        # Create and post the payment journal entry
        payment_move = self.env['account.move'].create(payment_move_vals)
        payment_move.action_post()

        # Reconcile with invoice
        self._reconcile_move_with_invoice(payment_move, invoice)

        # Update payment structure status after successful reconciliation.
        invoice.invalidate_recordset(['payment_state', 'amount_residual'])
        is_operationally_paid = (
            invoice.payment_state == 'paid'
            or (
                invoice.payment_state == 'in_payment'
                and currency.compare_amounts(invoice.amount_residual, 0.0) <= 0
            )
        )
        if not is_operationally_paid:
            from odoo.exceptions import UserError
            raise UserError(_('Payment was posted but invoice %s is not fully settled.') % invoice.name)

        self.write({
            'is_paid': True,
            'payment_date': payment_vals.get('payment_date', fields.Date.today()),
        })

        # Post message to plan
        self.plan_id.message_post(
            body=_(
                '💰 Payment Recorded\n'
                'Type: %(type)s\n'
                'Amount: %(amount)s %(currency)s\n'
                'Method: %(method)s\n'
                'Date: %(date)s\n'
                'Journal Entry: %(entry)s'
            ) % {
                'type': self.payment_type_name,
                'amount': amount,
                'currency': self.currency_id.symbol,
                'method': payment_vals.get('payment_method', 'N/A'),
                'date': payment_vals.get('payment_date', fields.Date.today()),
                'entry': payment_move.name,
            },
            subject=_('Payment Structure Paid')
        )

        # Post share distribution (Feature 11 — Company/Director/Fund splits)
        if self.payment_type_id and self.payment_type_id.share_line_ids:
            self.payment_type_id._post_share_distribution(
                amount=amount,
                plan=self.plan_id,
                journal=journal,
                payment_date=payment_vals.get('payment_date', fields.Date.today()),
                ref=ref,
            )

        # Trigger commission approval if applicable
        # Commission will be generated when button clicked or cron runs

        return payment_move

    def _reconcile_move_with_invoice(self, payment_move, invoice):
        """
        Reconcile payment journal entry with invoice
        Similar to installment schedule reconciliation
        """
        self.ensure_one()

        # Find receivable lines from payment (credit side)
        payment_lines = payment_move.line_ids.filtered(
            lambda l: l.account_id.account_type == 'asset_receivable' and l.credit > 0
        )

        # Find invoice receivable lines (debit side)
        invoice_lines = invoice.line_ids.filtered(
            lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled
        )

        lines_to_reconcile = payment_lines + invoice_lines
        if not payment_lines:
            from odoo.exceptions import UserError
            raise UserError(_('No receivable payment line found on journal entry %s.') % payment_move.name)
        if not invoice_lines:
            currency = invoice.currency_id or self.currency_id
            if invoice.payment_state in ['paid', 'in_payment'] and currency.compare_amounts(invoice.amount_residual, 0.0) <= 0:
                return
            from odoo.exceptions import UserError
            raise UserError(_('No open receivable line found on invoice %s.') % invoice.name)

        try:
            lines_to_reconcile.reconcile()
        except Exception as e:
            from odoo.exceptions import UserError
            raise UserError(_('Failed to reconcile payment with invoice %s: %s') % (invoice.name, str(e)))

    def _sync_with_invoice_payment(self):
        """
        Sync payment structure status with invoice payment state
        Returns True if status was updated

        This detects when an accountant reconciles the invoice from Accounting module
        """
        self.ensure_one()

        if not self.invoice_id:
            return False

        invoice = self.invoice_id

        currency = invoice.currency_id or self.currency_id
        is_operationally_paid = (
            invoice.payment_state == 'paid'
            or (
                invoice.payment_state == 'in_payment'
                and currency.compare_amounts(invoice.amount_residual, 0.0) <= 0
            )
        )

        # Check if invoice is fully paid or in payment with no residual amount.
        if is_operationally_paid and not self.is_paid:
            # Invoice was paid externally (e.g., from Accounting module)
            # Update payment structure to match

            self.write({
                'is_paid': True,
                'payment_date': fields.Date.today(),
            })

            # Post message to plan
            self.plan_id.message_post(
                body=_(
                    '💰 Payment Structure Auto-Synced\n'
                    'Type: %(type)s\n'
                    'Invoice %(invoice)s was reconciled externally\n'
                    'Amount: %(amount)s %(currency)s\n'
                    'Status updated to: Paid ✅'
                ) % {
                    'type': self.payment_type_name,
                    'invoice': invoice.name,
                    'amount': self.amount,
                    'currency': self.currency_id.symbol,
                },
                subject=_('Auto-Sync: Payment Structure Paid')
            )

            return True

        return False
