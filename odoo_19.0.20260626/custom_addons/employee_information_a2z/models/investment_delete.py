# -*- coding: utf-8 -*-
"""Delete an investment entered by mistake — and undo everything it caused.

installment_management only lets a clean draft be deleted, and Terminate only
cancels the unpaid royalty/renewal schedule: it leaves the funding in the books
and every commission where it was, so an approved commission of a terminated
investment stays withdrawable (INV/2026/00442 was exactly that — ৳12,250 in
eight agents' balances).

Delete, for a user with "Investment: Delete", does it all in one transaction:

* posted funding accounting is REVERSED (the bank/liability entry, the Paid
  receipt invoice and its IFR settlement), each reversal reconciled with its
  original, so the ledger nets to zero and both sides stay in the audit trail;
* posted in-charge pool allocations are reversed through the pool's own flow;
* every commission that has not been paid out is CANCELLED — pending, partial
  and approved alike — so it leaves every balance;
* commission already paid to an employee (in a withdrawal) cannot be taken
  back silently: the user is asked, and if they choose to, a debit balance
  adjustment ("Correction") is raised per employee so the money is recovered
  from their balance / future commissions;
* the unpaid royalty and renewal schedules are cancelled;
* the investment is kept, marked Deleted and archived — out of every list,
  report and total, but an administrator can still open it, with who deleted
  it, when, why and a summary of everything that was undone.

It refuses when royalty has already been PAID to the investor: that money has
left the company, so it is not a data-entry mistake any more — reverse the
royalty payment first.
"""
from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError

DELETE_GROUP = 'employee_information_a2z.group_feature_investment_delete'


class InvestmentRecord(models.Model):
    _inherit = 'investment.record'

    state = fields.Selection(
        selection_add=[('deleted', 'Deleted')],
        ondelete={'deleted': lambda records: records.write({'state': 'terminated'})})
    # Not in installment_management: added so a deleted investment drops out of
    # every search, list, dashboard and total through the ORM's own active
    # test, instead of patching each of them. Every existing row is active.
    active = fields.Boolean(default=True, tracking=True)
    a2z_deleted_by = fields.Many2one('res.users', string='Deleted By', readonly=True, copy=False)
    a2z_deleted_on = fields.Datetime(string='Deleted On', readonly=True, copy=False)
    a2z_delete_reason = fields.Text(string='Reason for Deletion', readonly=True, copy=False)
    a2z_delete_summary = fields.Html(string='What Was Undone', readonly=True, copy=False,
                                     sanitize=True)

    # ------------------------------------------------------------------
    # Entry point
    # ------------------------------------------------------------------
    def action_a2z_open_delete_wizard(self):
        self.ensure_one()
        self._a2z_check_delete_right()
        if self.state == 'deleted':
            raise UserError(_('%s is already deleted.', self.name))
        wizard = self.env['a2z.investment.delete.wizard'].create({'investment_id': self.id})
        return {
            'type': 'ir.actions.act_window',
            'name': _('Delete %s', self.name),
            'res_model': 'a2z.investment.delete.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
        }

    def _a2z_check_delete_right(self):
        if not self.env.user.has_group(DELETE_GROUP):
            raise UserError(_(
                'Deleting an investment reverses its accounting and cancels its commissions, '
                'so it needs the "Investment: Delete" right (Investment Managers and '
                'Administrators have it; a single user can be given it in Settings > Users).'))

    # ------------------------------------------------------------------
    # What a delete would do — shown to the user before anything happens
    # ------------------------------------------------------------------
    def _a2z_delete_plan(self):
        self.ensure_one()
        Commission = self.env['commission.record'].sudo().with_context(active_test=False)
        Royalty = self.env['investment.royalty.line'].sudo().with_context(active_test=False)
        commissions = Commission.search([('investment_record_id', '=', self.id)])
        paid_out = commissions.filtered(
            lambda c: c.state != 'cancelled' and (c.withdrawal_id or c.state == 'paid' or c.balance_adjustment_id))
        to_cancel = commissions.filtered(lambda c: c.state != 'cancelled') - paid_out
        royalties = Royalty.search([('record_id', '=', self.id)])
        paid_royalty = royalties.filtered(lambda l: l.state == 'paid')
        pools = self.env['investment.incharge.pool'].sudo().with_context(active_test=False).search(
            [('record_id', '=', self.id)])
        allocations = pools.mapped('allocation_ids')
        per_employee = {}
        for commission in paid_out:
            if not commission.employee_id:
                continue
            per_employee.setdefault(commission.employee_id, 0.0)
            per_employee[commission.employee_id] += commission.net_amount
        return {
            'commissions_to_cancel': to_cancel,
            'commissions_paid_out': paid_out,
            'paid_out_by_employee': per_employee,
            'royalty_to_cancel': royalties.filtered(lambda l: l.state in ('pending', 'due')),
            'paid_royalty': paid_royalty,
            'renewal_to_cancel': self.renewal_line_ids.filtered(lambda l: l.state in ('pending', 'due')),
            'moves_to_reverse': self._a2z_funding_moves(),
            'allocations_to_reverse': allocations.filtered(lambda a: a.state == 'posted'),
            'pools': pools,
        }

    def _a2z_funding_moves(self):
        """Posted entries this investment's funding created, not yet reversed:
        the funding entry, the Paid receipt invoice, whatever settled that
        invoice (the IFR entry), and anything else tagged to the investment
        that is not a royalty payment or a pool allocation (those have their
        own reversal paths)."""
        self.ensure_one()
        Move = self.env['account.move'].sudo()
        moves = self.receipt_move_id | self.funding_receipt_invoice_id
        invoice = self.funding_receipt_invoice_id
        if invoice:
            receivable = invoice.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable')
            partials = receivable.matched_debit_ids | receivable.matched_credit_ids
            moves |= (partials.debit_move_id | partials.credit_move_id).move_id
        if 'investment_record_id' in Move._fields:
            tagged = Move.search([('investment_record_id', '=', self.id), ('state', '=', 'posted')])
            if 'investment_royalty_line_id' in Move._fields:
                tagged = tagged.filtered(lambda m: not m.investment_royalty_line_id)
            # Pool allocations are reversed through the pool's own action.
            allocation_moves = self.env['investment.incharge.pool.allocation'].sudo().search(
                [('record_id', '=', self.id)]).mapped('move_id')
            moves |= tagged - allocation_moves
        return moves.filtered(lambda m: m.state == 'posted' and not m.reversal_move_ids
                              and not m.reversed_entry_id)

    # ------------------------------------------------------------------
    # Doing it
    # ------------------------------------------------------------------
    def _a2z_execute_delete(self, reason, adjust_paid_out):
        self.ensure_one()
        self._a2z_check_delete_right()
        reason = (reason or '').strip()
        if not reason:
            raise UserError(_('Write why %s is being deleted.', self.name))
        if self.state == 'deleted':
            raise UserError(_('%s is already deleted.', self.name))
        result = self._a2z_unwind(reason, adjust_paid_out, verb=_('deleted'))
        summary = self._a2z_summary_html(result['summary'])
        self.write({
            'state': 'deleted',
            'a2z_deleted_by': self.env.user.id,
            'a2z_deleted_on': fields.Datetime.now(),
            'a2z_delete_reason': reason,
            'a2z_delete_summary': summary,
        })
        self.message_post(body=Markup('<p><b>%s</b></p>%s') % (
            _('Investment deleted by %(user)s. Reason: %(reason)s', user=self.env.user.name, reason=reason),
            summary))
        self.active = False
        return result

    # ------------------------------------------------------------------
    # Reset to draft with a new amount, then regenerate
    # ------------------------------------------------------------------
    def _a2z_reset_for_amount_change(self, new_amount, reason, adjust_paid_out='adjust'):
        """Undo everything this investment caused, put it back in Draft with a
        new amount, ready to be confirmed and funded again.

        Used when one investor's money was entered as several investments under
        several customer IDs: the duplicates are deleted, and the one that is
        kept is reset to the TOTAL and regenerated — royalty schedule, amount
        split and commissions all rebuilt at the new amount. The frozen
        commission structure (who is paid, at what rate) is kept, so the new
        commissions follow the terms the investment was sold with."""
        self.ensure_one()
        self._a2z_check_delete_right()
        reason = (reason or '').strip()
        if not reason:
            raise UserError(_('Write why %s is being reset.', self.name))
        if self.state in ('draft', 'deleted'):
            raise UserError(_('%(name)s is %(state)s; only a confirmed or funded investment can be reset.',
                              name=self.name, state=self.state))
        old_amount = self.amount
        result = self._a2z_unwind(reason, adjust_paid_out, verb=_('reset for an amount change'))
        # The reversed funding entries stay in the books with their reversals;
        # the investment just stops pointing at them so it can be funded again.
        self.with_context(tracking_disable=True).write({
            'receipt_move_id': False,
            'funding_receipt_invoice_id': False,
        })
        self.write({'state': 'draft', 'amount': new_amount})
        result['summary'].append(_('Amount changed %(old)s → %(new)s; back in Draft to be confirmed and '
                                   'funded again.', old=old_amount, new=new_amount))
        self.message_post(body=Markup('<p><b>%s</b></p>%s') % (
            _('Investment reset by %(user)s. Reason: %(reason)s', user=self.env.user.name, reason=reason),
            self._a2z_summary_html(result['summary'])))
        return result

    def _a2z_regenerate(self):
        """Confirm and fund again after `_a2z_reset_for_amount_change`, on the
        ORIGINAL funding date so the royalty calendar does not move."""
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(_('%s is not in Draft.', self.name))
        hidden = self._a2z_hide_old_commissions()
        try:
            self = self.with_context(active_test=True)   # see _a2z_consolidate
            self.action_confirm()
            if self.funding_date and self.maryland_source != 'invoice':
                raise UserError(_(
                    '%s would be funded on today\'s date, not its original funding date %s. '
                    'Stopped so the royalty calendar does not move.', self.name, self.funding_date))
            self.action_register_funding()
        finally:
            self._a2z_restore_old_commissions(hidden)
        return True

    # ------------------------------------------------------------------
    # Undo everything an investment caused (shared by delete and reset)
    # ------------------------------------------------------------------
    def _a2z_summary_html(self, lines):
        if not lines:
            return Markup('<p>%s</p>') % _('Nothing had been posted or earned yet.')
        return Markup('<ul>%s</ul>') % Markup('').join(Markup('<li>%s</li>') % escape(line) for line in lines)

    def _a2z_unwind(self, reason, adjust_paid_out, verb, reverse_funding=True):
        """reverse_funding=False keeps the funding entries: used when the money
        really was received and only the investment bookkeeping was wrong
        (one investor entered as several investments)."""
        self.ensure_one()
        # Serialise: two people pressing the button must not reverse twice.
        self.env.cr.execute('SELECT id FROM investment_record WHERE id = %s FOR UPDATE', (self.id,))
        plan = self._a2z_delete_plan()
        if plan['paid_royalty']:
            raise UserError(_(
                '%(name)s cannot be %(verb)s: royalty has already been paid to the investor '
                '(%(periods)s). That money has left the company, so this is no longer a '
                'data-entry mistake. Reverse those royalty payments first.',
                name=self.name, verb=verb,
                periods=', '.join('%s/%s' % (l.year_number, l.period_number) for l in plan['paid_royalty'])))
        if plan['paid_out_by_employee'] and adjust_paid_out not in ('adjust', 'keep'):
            raise UserError(_('Choose whether the commission already paid out is recovered from the employees.'))

        today = fields.Date.context_today(self)
        currency = self.currency_id or self.env.company.currency_id
        lines = []

        # 1. accounting
        reversals = self.env['account.move']
        if not reverse_funding:
            if plan['moves_to_reverse']:
                lines.append(_('Kept the posted receipt entr%(y)s %(names)s: the money really was received.',
                               y='y' if len(plan['moves_to_reverse']) == 1 else 'ies',
                               names=', '.join(plan['moves_to_reverse'].mapped('name'))))
            plan = dict(plan, moves_to_reverse=self.env['account.move'])
        for move in plan['moves_to_reverse']:
            move.line_ids.filtered(lambda l: l.reconciled or l.matched_debit_ids or l.matched_credit_ids) \
                .remove_move_reconcile()
        for move in plan['moves_to_reverse']:
            reversals |= move._reverse_moves(default_values_list=[{
                'date': today,
                'ref': _('Reversal of %(move)s — investment %(inv)s %(verb)s', move=move.name, inv=self.name, verb=verb),
            }], cancel=True)
        if reversals:
            lines.append(_('Reversed %(count)d posted entr%(y)s: %(names)s → %(rev)s',
                           count=len(plan['moves_to_reverse']),
                           y='y' if len(plan['moves_to_reverse']) == 1 else 'ies',
                           names=', '.join(plan['moves_to_reverse'].mapped('name')),
                           rev=', '.join(reversals.mapped('name'))))
        if plan['allocations_to_reverse']:
            plan['allocations_to_reverse'].action_reverse()
            lines.append(_('Reversed %d in-charge pool allocation(s).', len(plan['allocations_to_reverse'])))

        # 2. commissions not paid out: cancelled, so they leave every balance
        cancelled = plan['commissions_to_cancel']
        if cancelled:
            by_state = {}
            for commission in cancelled:
                by_state.setdefault(commission.state, [0, 0.0])
                by_state[commission.state][0] += 1
                by_state[commission.state][1] += commission.net_amount
            cancelled.write({'state': 'cancelled'})
            lines.append(_('Cancelled %(count)d commission(s), net %(net)s — %(detail)s',
                           count=len(cancelled),
                           net=currency.round(sum(v[1] for v in by_state.values())),
                           detail=', '.join('%s %d (%.2f)' % (s, v[0], v[1]) for s, v in sorted(by_state.items()))))

        # 3. commission already paid out: recover it, and say why on both ends
        adjustments = self._a2z_recover_paid_out(plan, reason, adjust_paid_out, verb, lines, currency, today)

        # 4. schedules, split and pools — cancelled or archived, never deleted
        if plan['royalty_to_cancel']:
            plan['royalty_to_cancel'].write({'state': 'cancelled'})   # also archives them
            lines.append(_('Cancelled %d unpaid royalty period(s).', len(plan['royalty_to_cancel'])))
        if plan['renewal_to_cancel']:
            plan['renewal_to_cancel'].write({'state': 'cancelled'})
            lines.append(_('Cancelled %d renewal year(s).', len(plan['renewal_to_cancel'])))
        splits = self.env['investment.amount.split'].sudo().search([('investment_record_id', '=', self.id)])
        if splits:
            splits.write({'active': False})
            lines.append(_('Archived %(count)d amount split record(s) (company / agency / commission '
                           'shares of %(total)s).', count=len(splits),
                           total=currency.round(sum(splits.mapped('total_amount')))))
        if plan['pools']:
            plan['pools'].write({'active': False})
            lines.append(_('Archived %d in-charge pool(s).', len(plan['pools'])))
        return {'reversals': reversals, 'adjustments': adjustments, 'summary': lines}

    def _a2z_recover_paid_out(self, plan, reason, adjust_paid_out, verb, lines, currency, today):
        adjustments = self.env['commission.balance.adjustment']
        if not plan['paid_out_by_employee']:
            return adjustments
        total = currency.round(sum(plan['paid_out_by_employee'].values()))
        if adjust_paid_out != 'adjust':
            lines.append(_('Commission already paid out (%(total)s) was kept as paid — NOT recovered from '
                           '%(count)d employee(s), by choice.',
                           total=total, count=len(plan['paid_out_by_employee'])))
            return adjustments
        paid_out = plan['commissions_paid_out'].filtered('employee_id')
        if self.env.context.get('a2z_defer_recovery'):
            # A batch collects every investment's paid-out commission first and
            # recovers once per employee at the end — otherwise one recovery
            # would settle itself against commissions the next investment is
            # about to cancel. Collected on the cursor (lives exactly as long
            # as the transaction); a mutable value in the context would break
            # the environment's hashing.
            collector = getattr(self.env.cr, '_a2z_recovery_collector', None)
            if collector is None:
                collector = self.env.cr._a2z_recovery_collector = {}
            collector.setdefault(self.id, []).extend(paid_out.ids)
            lines.append(_('Commission already paid out (%(total)s, %(count)d employee(s)) will be recovered '
                           'from their balances once the whole batch is corrected.',
                           total=total, count=len(plan['paid_out_by_employee'])))
            return adjustments
        for employee in paid_out.mapped('employee_id'):
            mine = paid_out.filtered(lambda c: c.employee_id == employee)
            adjustments |= self.env['investment.record']._a2z_create_recovery(
                employee, mine, _('%(inv)s (A2Z %(voucher)s) was %(verb)s. Reason: %(reason)s',
                                  inv=self.name, voucher=self.maryland_voucher or '-', verb=verb, reason=reason))
        lines.append(_('Commission already paid out (%(total)s) is being recovered: debit adjustment for '
                       '%(count)d employee(s) %(names)s, noted on the withdrawals concerned.',
                       total=total, count=len(adjustments), names=', '.join(adjustments.mapped('name'))))
        left = adjustments.filtered(lambda a: a.state == 'draft')
        if left:
            lines.append(_('Left in DRAFT for a manager: %s', ', '.join(left.mapped('employee_id.name'))))
        return adjustments

    @api.model
    def _a2z_create_recovery(self, employee, commissions, why, allow_negative=False):
        """Recover commission that was paid out on an investment that turned
        out to be wrong. One debit adjustment for the employee, and first a
        CLAIM entry that takes the mistaken commission back out of the P&L:

            Dr Employee Advances (net paid out, on the employee)
            Dr Agency / Administration Retention Income (what was retained)
                Cr Commission Expense (gross)   — or the pool payable for pool-funded rows

        installment_management's settlement then consumes the employee's
        approved commissions (Dr Expense / Cr Retention / Cr Employee
        Advances), so Employee Advances nets to zero as the money comes back and
        whatever is still open is exactly what the employee still owes."""
        currency = (commissions[:1].currency_id or self.env.company.currency_id)
        net = currency.round(sum(commissions.mapped('net_amount')))
        if currency.compare_amounts(net, 0.0) <= 0:
            return self.env['commission.balance.adjustment']
        withdrawals = commissions.mapped('withdrawal_id')
        investments = commissions.mapped('investment_record_id')
        Adjustment = self.env['commission.balance.adjustment'].sudo()
        adjustment = Adjustment.create({
            'employee_id': employee.id,
            'adjustment_type': 'debit',
            'category': 'correction',
            'amount': net,
            'date': fields.Date.context_today(self),
            'company_id': (employee.company_id or self.env.company).id,
            'reason': _('Recovery of %(amount)s commission already paid out on %(invs)s (paid through '
                        'withdrawal(s) %(wds)s). %(why)s',
                        amount='{:,.2f}'.format(net),
                        invs=', '.join('%s (A2Z %s)' % (i.name, i.maryland_voucher or '-') for i in investments),
                        wds=', '.join(withdrawals.mapped('name')) or '-', why=why),
        })
        claim = self._a2z_post_recovery_claim(adjustment, commissions)
        adjustment.move_ids = [(4, claim.id)]
        try:
            with self.env.cr.savepoint():
                adjustment.with_context(a2z_allow_negative_recovery=allow_negative).action_confirm()
        except UserError:
            pass   # would go negative while that is off: left in draft for a manager
        for withdrawal in withdrawals:
            part = currency.round(sum(commissions.filtered(lambda c: c.withdrawal_id == withdrawal).mapped('net_amount')))
            withdrawal.sudo().message_post(body=_(
                '%(part)s of this withdrawal was commission on %(invs)s, which turned out to be wrong. It is '
                'being recovered from %(employee)s\'s balance by adjustment %(adj)s. %(why)s',
                part='{:,.2f}'.format(part),
                invs=', '.join(commissions.filtered(lambda c: c.withdrawal_id == withdrawal)
                               .mapped('investment_record_id.name')),
                employee=employee.name, adj=adjustment.name, why=why))
        return adjustment

    @api.model
    def _a2z_post_recovery_claim(self, adjustment, commissions):
        get = adjustment._get_config_record
        expense = get('installment_management.commission_expense_account_id', 'account.account')
        retention = get('installment_management.commission_retention_income_account_id', 'account.account')
        admin_retention = get('installment_management.administration_retention_income_account_id', 'account.account')
        advances = get('installment_management.employee_advance_account_id', 'account.account')
        pool_payable = get('installment_management.employee_commission_payable_account_id', 'account.account')
        pool_rows = commissions.filtered(lambda c: c.funding_source == 'unallocated_incharge') \
            if 'funding_source' in commissions._fields else commissions.browse()
        normal_rows = commissions - pool_rows
        if not expense or not advances:
            raise UserError(_('Configure the Commission Expense and Employee Advances accounts in '
                              'Settings > Installment Management first.'))
        partner = adjustment._get_employee_partner()
        currency = adjustment.currency_id
        lines = [(0, 0, {'name': _('%s: commission paid out in error, now owed back') % adjustment.name,
                         'account_id': advances.id, 'partner_id': partner.id,
                         'debit': currency.round(sum(commissions.mapped('net_amount'))), 'credit': 0.0})]
        deduction = currency.round(sum(commissions.mapped('deduction_amount')))
        admin_deduction = currency.round(sum(commissions.mapped('administration_deduction_amount')))
        if deduction:
            lines.append((0, 0, {'name': _('%s: retention on it reversed') % adjustment.name,
                                 'account_id': retention.id, 'debit': deduction, 'credit': 0.0}))
        if admin_deduction:
            lines.append((0, 0, {'name': _('%s: administration retention on it reversed') % adjustment.name,
                                 'account_id': admin_retention.id, 'debit': admin_deduction, 'credit': 0.0}))
        if normal_rows:
            lines.append((0, 0, {'name': _('%s: commission expense reversed') % adjustment.name,
                                 'account_id': expense.id, 'debit': 0.0,
                                 'credit': currency.round(sum(normal_rows.mapped('commission_amount')))}))
        if pool_rows:
            lines.append((0, 0, {'name': _('%s: pool payout reversed') % adjustment.name,
                                 'account_id': (pool_payable or expense).id, 'debit': 0.0,
                                 'credit': currency.round(sum(pool_rows.mapped('commission_amount')))}))
        move = self.env['account.move'].sudo().create({
            'move_type': 'entry',
            'journal_id': adjustment._get_adjustment_journal().id,
            'date': fields.Date.context_today(self),
            'ref': _('Recovery claim %s - %s') % (adjustment.name, adjustment.employee_id.name),
            'narration': adjustment.reason,
            'company_id': adjustment.company_id.id,
            'line_ids': lines,
        })
        move.action_post()
        return move


class CommissionBalanceAdjustment(models.Model):
    _inherit = 'commission.balance.adjustment'

    def _allow_negative_balance(self):
        # Only for recovering commission that was paid out in error: the owner
        # wants it taken from the employee's balance even when that goes below
        # zero — the shortfall then settles from their next commissions.
        if self.env.context.get('a2z_allow_negative_recovery'):
            return True
        return super()._allow_negative_balance()


class InvestmentAmountSplit(models.Model):
    _inherit = 'investment.amount.split'

    # installment_management gives the split no active flag; added so a
    # deleted or reset investment's split drops out of every split report
    # while the record itself is kept. Every existing row is active.
    active = fields.Boolean(default=True)
