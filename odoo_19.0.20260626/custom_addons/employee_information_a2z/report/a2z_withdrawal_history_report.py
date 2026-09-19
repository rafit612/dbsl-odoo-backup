# -*- coding: utf-8 -*-
"""Withdrawal History PDF — one employee, every withdrawal, split by purpose.

The Employee Query page answers "what does this agent's money look like right
now"; this is the same picture on paper, which is what gets handed to the agent
or filed with the voucher. Cancelled and rejected requests are listed but never
counted, exactly as the page counts them, so the two can be put side by side.
"""
from odoo import _, api, fields, models
from odoo.exceptions import AccessError

COUNTED_OUT = ('rejected', 'cancelled')


class A2zWithdrawalHistoryReport(models.AbstractModel):
    _name = 'report.employee_information_a2z.report_a2z_withdrawal_history'
    _description = 'Withdrawal History Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        # The PDF carries one employee's whole commission and payout history,
        # so it is gated like the Employee Query page itself — a direct
        # /report/pdf/... request from someone without that right is refused.
        try:
            self.env['a2z.employee.query']._check_query_access()
        except AccessError:
            raise AccessError(_(
                'The Withdrawal History PDF shows an employee\'s balance and '
                'every payout, and is restricted to users who may see '
                'employee commission information.'))
        employees = self.env['hr.employee'].sudo().with_context(active_test=False).browse(docids)
        return {
            'doc_ids': employees.ids,
            'doc_model': 'hr.employee',
            'docs': employees,
            'history': {emp.id: self._history(emp) for emp in employees},
            'today': fields.Date.to_string(fields.Date.context_today(self)),
        }

    def _history(self, employee):
        currency = employee.company_id.currency_id or self.env.company.currency_id
        withdrawals = self.env['commission.withdrawal'].sudo().search(
            [('employee_id', '=', employee.id)], order='date desc, id desc')
        counted = withdrawals.filtered(lambda w: w.state not in COUNTED_OUT)

        purposes = {}
        for withdrawal in counted:
            purpose = withdrawal.withdrawal_purpose_id
            row = purposes.setdefault(purpose.id or 0, {
                'name': purpose.name or _('Purpose not set'),
                'paid': 0.0, 'paid_count': 0, 'open': 0.0, 'open_count': 0,
            })
            if withdrawal.state == 'paid':
                row['paid'] += withdrawal.withdrawal_amount or 0.0
                row['paid_count'] += 1
            else:
                row['open'] += withdrawal.withdrawal_amount or 0.0
                row['open_count'] += 1

        totals = self.env['commission.record'].sudo()._read_balance_totals(
            [employee.id]).get(employee.id, {})
        paid = counted.filtered(lambda w: w.state == 'paid')
        return {
            'currency': currency,
            'withdrawals': withdrawals,
            'purposes': sorted(purposes.values(), key=lambda r: -r['paid']),
            'paid_total': sum(paid.mapped('withdrawal_amount')),
            'paid_count': len(paid),
            'open_total': sum((counted - paid).mapped('withdrawal_amount')),
            'open_count': len(counted - paid),
            'request_count': len(counted),
            'balance': totals.get('available', 0.0) or 0.0,
            'earned': totals.get('earned', 0.0) or 0.0,
        }
