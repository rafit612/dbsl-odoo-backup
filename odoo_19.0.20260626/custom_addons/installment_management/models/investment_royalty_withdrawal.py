# -*- coding: utf-8 -*-
"""Investor Royalty Withdrawals.

Posting a royalty payment credits Investor Royalty Payable (per investor).
This model pays that balance out when the investor actually comes to
collect: Dr Investor Royalty Payable / Cr Bank-or-Cash. The investor's
"ready" balance is always read from the ledger (payable credits − debits),
so royalties paid out through any path stay consistent with the books.
"""
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class InvestmentRoyaltyWithdrawal(models.Model):
    _name = 'investment.royalty.withdrawal'
    _description = 'Investor Royalty Withdrawal'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(default=lambda self: _('New'), readonly=True, copy=False)
    partner_id = fields.Many2one(
        'res.partner', string='Investor', required=True, index=True,
        tracking=True,
    )
    partner_customer_id = fields.Char(
        string='Customer ID', related='partner_id.maryland_customer_id',
        store=True, index=True, readonly=True,
        help='A2Z customer ID of the investor, so royalty withdrawals can be '
             'found by the same ID used everywhere else.')

    # A royalty withdrawal is per investor across all their investments, so
    # searching by invoice reaches through to the investor's investments.
    investment_voucher_search = fields.Char(
        string='A2Z Invoice', store=False, search='_search_investment_voucher',
        help="Search-only: finds this investor's royalty withdrawals by any of "
             "their investment invoice numbers.")

    @api.model
    def _search_investment_voucher(self, operator, value):
        if operator in ('=', 'ilike', 'like', '=like', '=ilike') and isinstance(value, str):
            value = self.env['res.partner'].normalise_voucher(value) or value
        investments = self.env['investment.record'].sudo().search(
            [('maryland_voucher', operator, value)])
        return [('partner_id', 'in', investments.mapped('partner_id').ids)]

    date = fields.Date(default=fields.Date.context_today, required=True, tracking=True)
    amount = fields.Monetary(required=True, tracking=True, currency_field='currency_id')
    available_balance = fields.Monetary(
        compute='_compute_available_balance', currency_field='currency_id',
        help="Investor's accrued royalty (payable-account balance) not yet withdrawn.",
    )
    journal_id = fields.Many2one(
        'account.journal', string='Payment Journal',
        domain="[('type', 'in', ('bank', 'cash'))]",
        help='Bank/cash journal the royalty is paid from. Defaults to the '
             'configured royalty payment journal.',
    )
    payment_move_id = fields.Many2one('account.move', string='Payment Entry', readonly=True, copy=False)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('paid', 'Paid'),
        ('cancelled', 'Cancelled'),
    ], default='draft', required=True, tracking=True, index=True)
    note = fields.Char()
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company, required=True,
    )
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'investment.royalty.withdrawal') or _('New')
        return super().create(vals_list)

    @api.depends('partner_id', 'company_id')
    def _compute_available_balance(self):
        for record in self:
            record.available_balance = record.partner_id._get_royalty_payable_balance(
                record.company_id) if record.partner_id else 0.0

    @api.constrains('amount')
    def _check_amount(self):
        for record in self:
            if record.amount <= 0:
                raise ValidationError(_('Withdrawal amount must be greater than zero.'))

    def action_pay(self):
        if not (self.env.user.has_group('installment_management.group_investment_manager')
                or self.env.user.has_group('account.group_account_user')):
            raise UserError(_('Only an Investment Manager or an Accountant can pay a royalty withdrawal.'))
        for record in self:
            self.env.cr.execute(
                'SELECT id FROM investment_royalty_withdrawal WHERE id = %s FOR UPDATE',
                (record.id,),
            )
            record.invalidate_recordset(['state', 'payment_move_id'])
            if record.state != 'draft':
                raise UserError(_('Only draft withdrawals can be paid.'))
            available = record.partner_id._get_royalty_payable_balance(record.company_id)
            if record.amount - available > 0.005:
                raise UserError(_(
                    '%(investor)s has %(available).2f royalty ready — a withdrawal of '
                    '%(amount).2f is more than their balance.'
                ) % {'investor': record.partner_id.display_name,
                     'available': available, 'amount': record.amount})
            journal = record.journal_id or record._get_default_journal()
            payable = record._get_payable_account()
            liquidity = journal.default_account_id
            if not liquidity:
                raise UserError(_('Journal %s has no default account.') % journal.display_name)
            ref = _('Royalty withdrawal %(name)s - %(investor)s') % {
                'name': record.name, 'investor': record.partner_id.display_name}
            move = self.env['account.move'].sudo().create({
                'move_type': 'entry',
                'journal_id': journal.id,
                'date': record.date,
                'ref': ref,
                'partner_id': record.partner_id.id,
                'company_id': record.company_id.id,
                'line_ids': [
                    (0, 0, {
                        'name': ref,
                        'account_id': payable.id,
                        'debit': record.amount,
                        'credit': 0.0,
                        'partner_id': record.partner_id.id,
                    }),
                    (0, 0, {
                        'name': ref,
                        'account_id': liquidity.id,
                        'debit': 0.0,
                        'credit': record.amount,
                        'partner_id': record.partner_id.id,
                    }),
                ],
            })
            move.action_post()
            record.write({'state': 'paid', 'payment_move_id': move.id, 'journal_id': journal.id})
            record.message_post(body=_(
                'Royalty withdrawal paid: %(move)s (Dr Investor Royalty Payable / Cr %(journal)s).'
            ) % {'move': move.name, 'journal': journal.display_name})
            # Tells the INVESTOR their royalty withdrawal was paid. Shares the
            # 'withdrawal' event toggle with the employee-side withdrawal
            # notification; the templates differ. Cannot raise.
            self.env['installment.notification.engine'].notify(
                'withdrawal', record,
                customer=record.partner_id,
                employees=None,
                values={
                    'reference': record.name or '',
                    'amount': '%.2f' % (record.amount or 0.0),
                    'payment_date': str(record.date or ''),
                    'journal_name': journal.display_name or '',
                    'company_name': self.env.company.name or '',
                },
                log_base={'company_id': record.company_id.id},
            )
        return True

    def action_cancel(self):
        if self.filtered(lambda record: record.state == 'paid'):
            raise UserError(_(
                'A paid royalty withdrawal cannot be cancelled — reverse its journal '
                'entry through accounting instead.'
            ))
        self.write({'state': 'cancelled'})

    def action_reset_to_draft(self):
        self.filtered(lambda record: record.state == 'cancelled').write({'state': 'draft'})

    def unlink(self):
        if self.filtered(lambda record: record.state == 'paid' or record.payment_move_id):
            raise UserError(_('Paid royalty withdrawals cannot be deleted (audit trail).'))
        return super().unlink()

    def _get_default_journal(self):
        self.ensure_one()
        journal = False
        value = self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.royalty_payment_journal_id')
        if value:
            journal = self.env['account.journal'].browse(int(value))
            if not journal.exists() or journal.type not in ('bank', 'cash'):
                journal = False
        if not journal:
            journal = self.env['account.journal'].search([
                ('type', 'in', ('bank', 'cash')),
                ('company_id', '=', self.company_id.id),
            ], limit=1)
        if not journal:
            raise UserError(_('Configure a bank/cash journal for royalty withdrawals.'))
        return journal

    def _get_payable_account(self):
        self.ensure_one()
        value = self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.investor_royalty_payable_account_id')
        account = self.env['account.account'].browse(int(value)) if value else self.env['account.account']
        if not account or not account.exists():
            raise UserError(_(
                'Configure the Investor Royalty Payable account in Settings > '
                'Installment Management first.'
            ))
        return account
