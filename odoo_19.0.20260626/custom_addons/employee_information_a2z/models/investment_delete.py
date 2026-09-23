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
        # Serialise: two people pressing Delete must not reverse twice.
        self.env.cr.execute('SELECT id FROM investment_record WHERE id = %s FOR UPDATE', (self.id,))
        plan = self._a2z_delete_plan()
        if plan['paid_royalty']:
            raise UserError(_(
                '%(name)s cannot be deleted: royalty has already been paid to the investor '
                '(%(periods)s). That money has left the company, so this is no longer a '
                'data-entry mistake. Reverse those royalty payments first, then delete.',
                name=self.name,
                periods=', '.join('%s/%s' % (l.year_number, l.period_number) for l in plan['paid_royalty'])))
        if plan['paid_out_by_employee'] and adjust_paid_out not in ('adjust', 'keep'):
            raise UserError(_('Choose whether the commission already paid out is recovered from the employees.'))

        today = fields.Date.context_today(self)
        currency = self.currency_id or self.env.company.currency_id
        lines = []

        # 1. accounting
        reversals = self.env['account.move']
        for move in plan['moves_to_reverse']:
            move.line_ids.filtered(lambda l: l.reconciled or l.matched_debit_ids or l.matched_credit_ids) \
                .remove_move_reconcile()
        for move in plan['moves_to_reverse']:
            reversals |= move._reverse_moves(default_values_list=[{
                'date': today,
                'ref': _('Reversal of %(move)s — investment %(inv)s deleted', move=move.name, inv=self.name),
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

        # 2. commissions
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

        adjustments = self.env['commission.balance.adjustment']
        if plan['paid_out_by_employee']:
            total = currency.round(sum(plan['paid_out_by_employee'].values()))
            if adjust_paid_out == 'adjust':
                Adjustment = self.env['commission.balance.adjustment'].sudo()
                left_draft = []
                for employee, amount in plan['paid_out_by_employee'].items():
                    amount = currency.round(amount)
                    if currency.compare_amounts(amount, 0.0) <= 0:
                        continue
                    adjustment = Adjustment.create({
                        'employee_id': employee.id,
                        'adjustment_type': 'debit',
                        'category': 'correction',
                        'amount': amount,
                        'date': today,
                        'company_id': (employee.company_id or self.company_id or self.env.company).id,
                        'reason': _('Recovery of commission already paid for investment %(inv)s, '
                                    'which was deleted: %(reason)s', inv=self.name, reason=reason),
                    })
                    try:
                        with self.env.cr.savepoint():
                            adjustment.action_confirm()
                    except UserError:
                        # Typically: it would take the balance negative and
                        # negative balances are off in Settings. Kept as a
                        # draft for a manager to decide — never dropped.
                        left_draft.append(employee.name)
                    adjustments |= adjustment
                lines.append(_('Commission already paid out (%(total)s) will be recovered: debit '
                               'adjustment for %(count)d employee(s) %(names)s.',
                               total=total, count=len(adjustments),
                               names=', '.join(adjustments.mapped('name'))))
                if left_draft:
                    lines.append(_('Left in DRAFT because it would take the balance negative '
                                   '(allowed only when "Allow Negative Commission Balance" is on): %s',
                                   ', '.join(left_draft)))
            else:
                lines.append(_('Commission already paid out (%(total)s) was kept as paid — NOT '
                               'recovered from %(count)d employee(s), by choice.',
                               total=total, count=len(plan['paid_out_by_employee'])))

        # 3. schedules
        if plan['royalty_to_cancel']:
            plan['royalty_to_cancel'].write({'state': 'cancelled'})
            lines.append(_('Cancelled %d unpaid royalty period(s).', len(plan['royalty_to_cancel'])))
        if plan['renewal_to_cancel']:
            plan['renewal_to_cancel'].write({'state': 'cancelled'})
            lines.append(_('Cancelled %d renewal year(s).', len(plan['renewal_to_cancel'])))

        # 4. the record itself
        summary = Markup('<ul>%s</ul>') % Markup('').join(
            Markup('<li>%s</li>') % escape(line) for line in lines) if lines else \
            Markup('<p>%s</p>') % _('Nothing had been posted or earned yet.')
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
        return {'reversals': reversals, 'adjustments': adjustments, 'summary': lines}
