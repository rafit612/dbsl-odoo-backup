# -*- coding: utf-8 -*-
"""What the money was taken for — and where it lands in the books.

A withdrawal is not always a plain commission payout. The owner also pays an
agent's balance out as an event ticket, a loan, a product, food, a vehicle or
"something else, here is why". All of it still leaves the same balance and is
still paid from the same cash/bank/MFS journal; what changes is the EXPENSE
side of the bill, which the accountant wants booked under its own account so
the P&L separates commission from event cost, staff loan, food and so on.

Keeping the list as records (not a hard-coded selection) means the client can
add a purpose next year without a module upgrade, and every purpose carries its
own account, so nothing about the accounting is guessed at run time. A purpose
with NO account behaves exactly like before: the bill uses the configured
commission expense account.
"""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class A2zWithdrawalPurpose(models.Model):
    _name = 'a2z.withdrawal.purpose'
    _description = 'Withdrawal Purpose'
    _order = 'sequence, name'

    name = fields.Char(string='Purpose', required=True, translate=True)
    code = fields.Char(
        string='Code', required=True,
        help='Short technical key, used by reports and imports. Must be unique.')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    description = fields.Char(
        string='Description', translate=True,
        help='Shown under the purpose on the Employee Query page.')

    account_id = fields.Many2one(
        'account.account', string='Expense Account',
        domain="[('account_type', 'not in', ('asset_receivable', 'liability_payable'))]",
        help='Account debited on the withdrawal bill for this purpose. '
             'Leave empty to use the commission expense account configured in '
             'Settings > Installment Management.')
    company_id = fields.Many2one(
        'res.company', string='Company',
        help='Leave empty to offer this purpose in every company.')

    requires_note = fields.Boolean(
        string='Reason Required',
        help='Ask for a written reason — used by "Other Expense", so the '
             'reason is kept in the system instead of in someone\'s head.')
    is_commission_payout = fields.Boolean(
        string='Plain Commission Payout',
        help='The ordinary "pay the agent their commission" purpose. It is '
             'proposed by default and books to the commission expense account.')

    withdrawal_count = fields.Integer(
        string='Withdrawals', compute='_compute_withdrawal_count')

    # Odoo 19 ignores _sql_constraints; table objects are the supported form.
    _code_uniq = models.Constraint(
        'UNIQUE (code)', 'A withdrawal purpose code must be unique.')

    def _compute_withdrawal_count(self):
        counts = dict(self.env['commission.withdrawal']._read_group(
            [('withdrawal_purpose_id', 'in', self.ids)],
            ['withdrawal_purpose_id'], ['__count']))
        for purpose in self:
            purpose.withdrawal_count = counts.get(purpose, 0)

    @api.constrains('company_id')
    def _check_company(self):
        for purpose in self:
            if not purpose.company_id or not purpose.account_id:
                continue
            companies = purpose.account_id.company_ids
            if companies and purpose.company_id not in companies:
                raise ValidationError(_(
                    'The account %(account)s does not belong to %(company)s.',
                    account=purpose.account_id.display_name,
                    company=purpose.company_id.display_name))

    @api.model
    def _available(self, company=None):
        """Purposes this company may use, ordered."""
        company = company or self.env.company
        return self.search(['|', ('company_id', '=', False), ('company_id', '=', company.id)])

    @api.model
    def _default_purpose(self, company=None):
        available = self._available(company)
        return available.filtered('is_commission_payout')[:1] or available[:1]

    def action_view_withdrawals(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Withdrawals — %s', self.name),
            'res_model': 'commission.withdrawal',
            'view_mode': 'list,form',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('withdrawal_purpose_id', '=', self.id)],
            'context': {'search_default_group_by_employee': 1},
        }
