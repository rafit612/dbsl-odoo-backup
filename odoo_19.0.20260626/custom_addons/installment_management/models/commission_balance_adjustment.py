# -*- coding: utf-8 -*-
"""Employee commission balance adjustments.

A manual credit or debit an administrator applies to an employee's commission
balance outside the normal earn-at-payment flow:

- **Debit** (loan/advance, a ticket bought on the employee's behalf, a
  penalty): the amount is RECOVERED from the employee's commissions. At
  confirmation the adjustment immediately consumes the employee's available
  approved commissions (like a mini-withdrawal paid against the claim instead
  of cash) and posts Dr Commission Expense (gross) / Cr Agency Retention Income
  (agency deduction) / Cr Employee Advances (the claim is settled). Any
  shortfall stays OPEN on the adjustment — that is the employee's negative
  balance — and auto-settles as soon as new commissions are approved.
- **Credit** (bonus, correction in the employee's favour): posts
  Dr Adjustment Expense / Cr Employee Balance Clearing at confirmation and
  raises the withdrawable balance. When a withdrawal pays the credit out, the
  withdrawal bill carries a Clearing line so the payable equals what is
  actually paid and the clearing account nets to zero.

Every movement is a real posted journal entry — "connected with accounting" —
and each adjustment keeps a full trail (who, when, why, which commissions it
consumed, the journal entry) in its chatter and on the linked records.
"""

import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class CommissionBalanceAdjustment(models.Model):
    _name = 'commission.balance.adjustment'
    _description = 'Employee Commission Balance Adjustment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False, readonly=True,
        default=lambda self: _('New'),
    )
    employee_id = fields.Many2one(
        'hr.employee', string='Employee', required=True, index=True, tracking=True,
    )
    date = fields.Date(
        string='Date', required=True, default=fields.Date.context_today, tracking=True,
    )
    adjustment_type = fields.Selection([
        ('debit', 'Debit (Recover from Balance)'),
        ('credit', 'Credit (Add to Balance)'),
    ], string='Type', required=True, default='debit', tracking=True,
        help='Debit: amount the company recovers from the employee\'s commissions '
             '(loan/advance, a purchase made on their behalf, a penalty). '
             'Credit: extra amount granted to the employee (bonus, correction).')
    category = fields.Selection([
        ('loan', 'Loan / Advance'),
        ('purchase', 'Purchase on Employee\'s Behalf (e.g. Ticket)'),
        ('bonus', 'Bonus'),
        ('penalty', 'Penalty'),
        ('correction', 'Correction'),
        ('other', 'Other'),
    ], string='Category', required=True, default='other', tracking=True)
    amount = fields.Monetary(
        string='Amount', required=True, currency_field='currency_id', tracking=True,
        help='Always a positive value; the sign is applied by Type.',
    )
    settled_amount = fields.Monetary(
        string='Settled Amount', currency_field='currency_id', readonly=True, copy=False,
        help='Debit: portion already recovered from approved commissions. '
             'Credit: portion already paid out through withdrawals.',
    )
    open_amount = fields.Monetary(
        string='Open Amount', currency_field='currency_id',
        compute='_compute_open_amount', store=True,
        help='Amount not yet settled. For a debit this is the employee\'s negative '
             'balance portion; it auto-settles when new commissions are approved.',
    )
    reason = fields.Text(string='Reason', required=True, tracking=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('settled', 'Settled'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', required=True, tracking=True, index=True)
    move_ids = fields.Many2many(
        'account.move', string='Journal Entries', readonly=True, copy=False,
    )
    move_count = fields.Integer(compute='_compute_move_count')
    commission_record_ids = fields.One2many(
        'commission.record', 'balance_adjustment_id',
        string='Commissions Consumed',
        help='Commission records recovered by this debit adjustment (paid against the '
             'claim instead of cash).',
    )
    confirmed_by = fields.Many2one('res.users', string='Confirmed By', readonly=True, copy=False)
    confirmed_date = fields.Datetime(string='Confirmed On', readonly=True, copy=False)

    company_id = fields.Many2one(
        'res.company', string='Company', default=lambda self: self.env.company, required=True,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency', related='company_id.currency_id', store=True,
    )

    # ==================== COMPUTES / CONSTRAINTS ====================

    @api.depends('amount', 'settled_amount', 'state')
    def _compute_open_amount(self):
        for record in self:
            if record.state in ('confirmed', 'settled'):
                record.open_amount = record.amount - record.settled_amount
            else:
                record.open_amount = 0.0

    def _compute_move_count(self):
        for record in self:
            record.move_count = len(record.move_ids)

    @api.constrains('amount')
    def _check_amount_positive(self):
        for record in self:
            if record.amount <= 0:
                raise ValidationError(_('Adjustment amount must be greater than zero.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('commission.balance.adjustment') or _('New')
        return super().create(vals_list)

    def unlink(self):
        for record in self:
            if record.state in ('confirmed', 'settled'):
                raise UserError(_(
                    'Cannot delete %s: it is confirmed and has accounting behind it. '
                    'Create an opposite adjustment instead.') % record.name)
        return super().unlink()

    # ==================== HELPERS ====================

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

    def _get_adjustment_journal(self):
        journal = self._get_config_record(
            'installment_management.commission_adjustment_journal_id', 'account.journal')
        if not journal:
            raise UserError(_(
                'Configure the Balance Adjustment Journal in Settings > Installment '
                'Management before confirming balance adjustments.'))
        return journal

    def _get_employee_partner(self):
        self.ensure_one()
        partner = self.employee_id.work_contact_id or self.employee_id.user_partner_id
        if not partner:
            raise UserError(_(
                'Employee %s has no work contact or user partner configured — needed to '
                'post the accounting entry.') % self.employee_id.name)
        return partner

    @api.model
    def _allow_negative_balance(self):
        return self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.allow_negative_commission_balance', 'False') == 'True'

    # ==================== WORKFLOW ====================

    def action_confirm(self):
        if not (self.env.user.has_group('installment_management.group_installment_manager')
                or self.env.user.has_group('installment_management.group_investment_manager')):
            raise UserError(_('Only an Installment or Investment Manager can confirm a balance adjustment.'))
        for record in self:
            if record.state != 'draft':
                raise UserError(_('Only draft adjustments can be confirmed (%s is %s).') % (record.name, record.state))
            record._get_employee_partner()  # validates early

            if record.adjustment_type == 'debit':
                available = record._available_commission_net()
                if available < record.amount and not self._allow_negative_balance():
                    raise UserError(_(
                        'Recovering %(amount).2f from %(employee)s would exceed their available '
                        'commission balance (%(available).2f) and leave a negative balance. '
                        'Enable "Allow Negative Commission Balance" in Settings if this is '
                        'intentional, or reduce the amount.'
                    ) % {
                        'amount': record.amount,
                        'employee': record.employee_id.name,
                        'available': available,
                    })

            record.write({
                'state': 'confirmed',
                'confirmed_by': self.env.user.id,
                'confirmed_date': fields.Datetime.now(),
            })

            if record.adjustment_type == 'credit':
                record._post_credit_grant_move()
            else:
                record._settle_debit_from_commissions()

            record.message_post(body=_(
                '%(type)s adjustment of %(amount).2f confirmed (%(category)s). Reason: %(reason)s'
            ) % {
                'type': dict(record._fields['adjustment_type'].selection).get(record.adjustment_type),
                'amount': record.amount,
                'category': dict(record._fields['category'].selection).get(record.category),
                'reason': record.reason,
            })
        return True

    def action_cancel(self):
        for record in self:
            if record.state != 'draft':
                raise UserError(_(
                    'Only draft adjustments can be cancelled (%s is %s). To undo a confirmed '
                    'adjustment, create an opposite one — posted books are never rewritten.'
                ) % (record.name, record.state))
            record.state = 'cancelled'
        return True

    def action_reset_to_draft(self):
        for record in self:
            if record.state != 'cancelled':
                raise UserError(_('Only cancelled adjustments can be reset to draft.'))
            record.state = 'draft'
        return True

    def action_view_moves(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Adjustment Journal Entries'),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.move_ids.ids)],
        }

    # ==================== CREDIT SIDE ====================

    def _post_credit_grant_move(self):
        """Bonus/correction granted: Dr Adjustment Expense / Cr Employee
        Balance Clearing (partner). The clearing credit is paid out later by a
        withdrawal, whose bill carries the matching Dr Clearing line — so the
        clearing account nets to zero per employee once everything is paid."""
        self.ensure_one()
        journal = self._get_adjustment_journal()
        expense = self._get_config_record(
            'installment_management.commission_adjustment_expense_account_id', 'account.account')
        clearing = self._get_config_record(
            'installment_management.employee_balance_clearing_account_id', 'account.account')
        if not expense or not clearing:
            raise UserError(_(
                'Configure the Employee Adjustment Expense and Employee Balance Clearing '
                'accounts in Settings > Installment Management before confirming credit '
                'adjustments.'))
        partner = self._get_employee_partner()
        move = self.env['account.move'].sudo().create({
            'move_type': 'entry',
            'journal_id': journal.id,
            'date': self.date,
            'ref': _('Balance Credit %s - %s') % (self.name, self.employee_id.name),
            'company_id': self.company_id.id,
            'line_ids': [
                (0, 0, {
                    'name': _('%s: %s') % (self.name, self.reason),
                    'account_id': expense.id,
                    'debit': self.amount, 'credit': 0.0,
                }),
                (0, 0, {
                    'name': _('%s: %s') % (self.name, self.reason),
                    'account_id': clearing.id,
                    'partner_id': partner.id,
                    'debit': 0.0, 'credit': self.amount,
                }),
            ],
        })
        move.action_post()
        self.move_ids = [(4, move.id)]
        self.message_post(body=_('Journal entry %s posted (bonus granted to clearing).') % move.name)

    def register_credit_payout(self, amount):
        """Called by the withdrawal flow when part of a withdrawal is paid out
        of this credit adjustment rather than out of commission records."""
        for record in self:
            take = min(record.open_amount, amount)
            if take <= 0:
                continue
            record.settled_amount += take
            amount -= take
            if record.currency_id.compare_amounts(record.open_amount, 0.0) <= 0:
                record.state = 'settled'
            record.message_post(body=_('%(take).2f of this credit was paid out through a withdrawal.') % {'take': take})
            if amount <= 0:
                break
        return amount

    # ==================== DEBIT SIDE ====================

    def _available_commission_net(self):
        """Net amount of approved, unconsumed commissions for the employee."""
        self.ensure_one()
        records = self.env['commission.record'].sudo().search(
            self._available_commission_domain())
        return sum(records.mapped('net_amount'))

    def _available_commission_domain(self):
        """Approved, unconsumed commission this adjustment may draw on.

        v19.0.2.1.94: scoped to the adjustment's own company. sudo() bypasses
        the company record rule, so without this leg a loan taken in company B
        would settle itself out of company A's commission. The `False` leg
        keeps company-less imported history available to whoever it names.
        """
        self.ensure_one()
        domain = [
            ('employee_id', '=', self.employee_id.id),
            ('state', '=', 'approved'),
            ('withdrawal_id', '=', False),
            ('balance_adjustment_id', '=', False),
        ]
        if self.company_id:
            domain.append(('company_id', 'in', (False, self.company_id.id)))
        return domain

    def _settle_debit_from_commissions(self):
        """Consume available approved commissions to cover this debit — a
        mini-withdrawal paid against the company's claim instead of cash:

            Dr Commission Expense (gross of consumed commissions)
            Cr Agency Retention Income (their agency deduction)
            Cr Employee Advances (net — the loan/purchase claim is repaid)

        Splits the last commission record when it only partially fits (same
        proportional-split pattern as withdrawal approval). Any shortfall
        stays open on the adjustment (= the employee's negative balance) and
        auto-settles when new commissions are approved
        (see commission.record.action_approve hook).
        """
        self.ensure_one()
        remaining = self.amount - self.settled_amount
        if remaining <= 0:
            return
        currency = self.currency_id
        Commission = self.env['commission.record'].sudo()
        records = Commission.search(
            self._available_commission_domain(), order='date, id')

        consumed = Commission
        for commission in records:
            if currency.compare_amounts(remaining, 0.0) <= 0:
                break
            if currency.compare_amounts(commission.net_amount, remaining) <= 0:
                consumed |= commission
                remaining -= commission.net_amount
            else:
                # Partial fit: split the record so exactly `remaining` net is consumed.
                ratio = remaining / commission.net_amount
                keep_gross = currency.round(commission.commission_amount * (1 - ratio))
                keep_base = currency.round(commission.base_amount * (1 - ratio))
                split_gross = commission.commission_amount - keep_gross
                split_base = commission.base_amount - keep_base
                split = commission.copy({
                    'name': self.env['ir.sequence'].next_by_code('commission.record') or _('New'),
                    'commission_amount': split_gross,
                    'base_amount': split_base,
                    'state': 'approved',
                })
                split._recompute_deduction_amounts()
                commission.write({
                    'commission_amount': keep_gross,
                    'base_amount': keep_base,
                })
                commission._recompute_deduction_amounts()
                # Force the split piece's net to exactly the remaining amount.
                # Keep administration_deduction_amount as recomputed above and
                # absorb the (rounding-only) residual into deduction_amount, so
                # net still equals commission - deduction - administration_deduction.
                split.write({
                    'net_amount': currency.round(remaining),
                    'deduction_amount': currency.round(
                        split.commission_amount - remaining - split.administration_deduction_amount),
                })
                consumed |= split
                remaining = 0.0

        if consumed:
            settled_now = sum(consumed.mapped('net_amount'))
            gross = sum(consumed.mapped('commission_amount'))
            deduction = sum(consumed.mapped('deduction_amount'))
            admin_deduction = sum(consumed.mapped('administration_deduction_amount'))
            move = self._post_debit_recovery_move(gross, deduction, settled_now, admin_deduction)
            consumed.write({
                'balance_adjustment_id': self.id,
                'state': 'paid',
                'is_withdrawn': True,
                'withdrawal_date': fields.Date.context_today(self),
            })
            self.settled_amount += settled_now
            self.message_post(body=_(
                'Recovered %(settled).2f from %(count)d commission record(s) '
                '(gross %(gross).2f, company deduction %(deduction).2f). Journal entry %(move)s.'
            ) % {
                'settled': settled_now, 'count': len(consumed),
                'gross': gross, 'deduction': deduction, 'move': move.name,
            })

        if self.currency_id.compare_amounts(self.open_amount, 0.0) <= 0:
            self.state = 'settled'
        elif self.settled_amount < self.amount:
            self.message_post(body=_(
                '%(open).2f remains open — the employee\'s balance is negative by this '
                'amount; it will settle automatically as new commissions are approved.'
            ) % {'open': self.amount - self.settled_amount})

    def _post_debit_recovery_move(self, gross, deduction, net, administration_deduction=0.0):
        self.ensure_one()
        journal = self._get_adjustment_journal()
        expense = self._get_config_record(
            'installment_management.commission_expense_account_id', 'account.account')
        retention = self._get_config_record(
            'installment_management.commission_retention_income_account_id', 'account.account')
        admin_retention = self._get_config_record(
            'installment_management.administration_retention_income_account_id', 'account.account')
        advances = self._get_config_record(
            'installment_management.employee_advance_account_id', 'account.account')
        if not expense or not advances or (deduction and not retention) \
                or (administration_deduction and not admin_retention):
            raise UserError(_(
                'Configure the Commission Expense, Agency Retention Income, '
                'Administration Retention Income and Employee Advances accounts in '
                'Settings > Installment Management before confirming debit adjustments.'))
        partner = self._get_employee_partner()
        line_ids = [
            (0, 0, {
                'name': _('%s: commission recovery (gross)') % self.name,
                'account_id': expense.id,
                'debit': gross, 'credit': 0.0,
            }),
            (0, 0, {
                'name': _('%s: %s') % (self.name, self.reason),
                'account_id': advances.id,
                'partner_id': partner.id,
                'debit': 0.0, 'credit': net,
            }),
        ]
        if deduction:
            line_ids.insert(1, (0, 0, {
                'name': _('%s: company retention') % self.name,
                'account_id': retention.id,
                'debit': 0.0, 'credit': deduction,
            }))
        if administration_deduction:
            line_ids.insert(1, (0, 0, {
                'name': _('%s: administration retention') % self.name,
                'account_id': admin_retention.id,
                'debit': 0.0, 'credit': administration_deduction,
            }))
        move = self.env['account.move'].sudo().create({
            'move_type': 'entry',
            'journal_id': journal.id,
            'date': fields.Date.context_today(self),
            'ref': _('Balance Recovery %s - %s') % (self.name, self.employee_id.name),
            'company_id': self.company_id.id,
            'line_ids': line_ids,
        })
        move.action_post()
        self.move_ids = [(4, move.id)]
        return move

    @api.model
    def settle_open_debits_for_employee(self, employee):
        """Auto-settlement hook: consume newly approved commissions against
        any OPEN debit adjustments (negative balance) of this employee.
        Called after commission approval; savepoint-guarded by callers."""
        open_debits = self.sudo().search([
            ('employee_id', '=', employee.id),
            ('adjustment_type', '=', 'debit'),
            ('state', '=', 'confirmed'),
        ], order='date, id')
        for adjustment in open_debits:
            if adjustment.open_amount > 0:
                adjustment._settle_debit_from_commissions()
