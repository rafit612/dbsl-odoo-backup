# -*- coding: utf-8 -*-
"""The confirmation shown before an investment is deleted.

It lists everything the delete will undo — with the money — and, only when
some commission has already been paid to employees, asks the one question the
owner wants asked: recover it from their balances, or not."""
from markupsafe import Markup, escape

from odoo import _, api, fields, models


class A2zInvestmentDeleteWizard(models.TransientModel):
    _name = 'a2z.investment.delete.wizard'
    _description = 'Delete Investment'

    investment_id = fields.Many2one('investment.record', required=True, readonly=True,
                                    ondelete='cascade')
    # Required in the form and enforced again by _a2z_execute_delete; not a
    # column constraint, because the button creates the wizard before the
    # user has typed anything.
    reason = fields.Text(string='Why is it being deleted?')
    has_paid_out = fields.Boolean(compute='_compute_plan')
    blocked = fields.Boolean(compute='_compute_plan')
    adjust_paid_out = fields.Selection([
        ('adjust', 'Yes — recover it from the employees\' balances'),
        ('keep', 'No — leave what was paid as paid'),
    ], string='Commission already paid out')
    plan_html = fields.Html(compute='_compute_plan', sanitize=False)
    paid_out_html = fields.Html(compute='_compute_plan', sanitize=False)

    @api.depends('investment_id')
    def _compute_plan(self):
        for wizard in self:
            inv = wizard.investment_id
            if not inv:
                wizard.update({'has_paid_out': False, 'blocked': False,
                               'plan_html': False, 'paid_out_html': False})
                continue
            plan = inv._a2z_delete_plan()
            currency = inv.currency_id or self.env.company.currency_id
            money = lambda v: '%s %s' % (currency.symbol or '', '{:,.2f}'.format(currency.round(v)))
            rows = []
            if plan['paid_royalty']:
                rows.append(('text-danger', _('BLOCKED — royalty already paid to the investor for %d '
                                              'period(s). Reverse those payments first.',
                                              len(plan['paid_royalty']))))
            if plan['moves_to_reverse']:
                # Listed one by one, not summed: the funding entry, the receipt
                # invoice and its settlement are three views of the SAME money.
                rows.append(('', _('Reverse %(count)d posted entr%(y)s of the %(amount)s funding: %(names)s',
                                   count=len(plan['moves_to_reverse']),
                                   y='y' if len(plan['moves_to_reverse']) == 1 else 'ies',
                                   amount=money(inv.amount),
                                   names=', '.join('%s (%s)' % (m.name, money(m.amount_total))
                                                   for m in plan['moves_to_reverse']))))
            if plan['allocations_to_reverse']:
                rows.append(('', _('Reverse %d in-charge pool allocation(s).',
                                   len(plan['allocations_to_reverse']))))
            cancel = plan['commissions_to_cancel']
            if cancel:
                approved = cancel.filtered(lambda c: c.state == 'approved')
                rows.append(('', _('Cancel %(count)d commission(s), net %(net)s — %(appr)d of them '
                                   'approved (%(appr_net)s), which leaves those employees\' balances.',
                                   count=len(cancel), net=money(sum(cancel.mapped('net_amount'))),
                                   appr=len(approved), appr_net=money(sum(approved.mapped('net_amount'))))))
            if plan['royalty_to_cancel']:
                rows.append(('', _('Cancel %d unpaid royalty period(s).', len(plan['royalty_to_cancel']))))
            if plan['renewal_to_cancel']:
                rows.append(('', _('Cancel %d renewal year(s).', len(plan['renewal_to_cancel']))))
            rows.append(('text-muted', _('The investment is kept, marked Deleted and hidden from every '
                                         'list and total; an administrator can still open it.')))
            wizard.plan_html = Markup('<ul class="mb-0">%s</ul>') % Markup('').join(
                Markup('<li class="%s">%s</li>') % (cls, escape(text)) for cls, text in rows)

            per_employee = plan['paid_out_by_employee']
            wizard.has_paid_out = bool(per_employee)
            wizard.blocked = bool(plan['paid_royalty'])
            if per_employee:
                balances = self.env['commission.record'].sudo()._read_balance_totals(
                    [e.id for e in per_employee])
                body = Markup('').join(
                    Markup('<tr><td>%s</td><td>%s</td><td class="text-end">%s</td>'
                           '<td class="text-end">%s</td></tr>') % (
                        employee.legacy_agent_code or '', employee.name,
                        money(amount), money(balances.get(employee.id, {}).get('available', 0.0)))
                    for employee, amount in sorted(per_employee.items(), key=lambda kv: -kv[1]))
                wizard.paid_out_html = Markup(
                    '<table class="table table-sm mb-0"><thead><tr><th>Agent</th><th>Employee</th>'
                    '<th class="text-end">Already paid</th><th class="text-end">Balance now</th>'
                    '</tr></thead><tbody>%s</tbody></table>') % body
            else:
                wizard.paid_out_html = False

    def action_delete(self):
        self.ensure_one()
        result = self.investment_id._a2z_execute_delete(self.reason, self.adjust_paid_out)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('%s deleted', self.investment_id.name),
                'message': ' · '.join(result['summary']) or _('Nothing had been posted or earned yet.'),
                'type': 'success',
                'sticky': True,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
