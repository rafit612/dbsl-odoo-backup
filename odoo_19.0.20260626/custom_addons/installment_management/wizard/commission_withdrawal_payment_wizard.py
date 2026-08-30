# -*- coding: utf-8 -*-
"""
Soft-warning popup for paying out a commission withdrawal — the money-OUT
mirror of investment.funding.detail.wizard on the money-IN side.

Same rule: WARN, never BLOCK. Whatever is filled in gets written onto the
withdrawal bill and its payment entry so the accounts officer can trace the
payout; whatever is left blank is recorded as "not fully recorded" rather
than stopping the payment.
"""

from odoo import _, api, fields, models


class CommissionWithdrawalPaymentWizard(models.TransientModel):
    _name = 'commission.withdrawal.payment.wizard'
    _description = 'Confirm Commission Withdrawal Payment Details'

    withdrawal_id = fields.Many2one(
        'commission.withdrawal', required=True, readonly=True, ondelete='cascade')
    employee_id = fields.Many2one(related='withdrawal_id.employee_id', readonly=True)
    withdrawal_amount = fields.Monetary(related='withdrawal_id.withdrawal_amount', readonly=True)
    currency_id = fields.Many2one(related='withdrawal_id.currency_id', readonly=True)

    payment_journal_id = fields.Many2one(
        'account.journal',
        string='Pay From (Bank / MFS / Cash)',
        domain="[('type', 'in', ('bank', 'cash'))]",
    )
    payment_journal_is_mfs = fields.Boolean(related='payment_journal_id.is_mfs', readonly=True)
    payment_journal_type = fields.Selection(related='payment_journal_id.type', readonly=True)

    payment_bank_method = fields.Selection([
        ('npsb', 'NPSB'),
        ('bftn', 'BFTN'),
        ('rtgs', 'RTGS'),
        ('cheque', 'Cheque'),
        ('other', 'Other'),
    ], string='Transfer Method')
    payment_account_number = fields.Char(string='Account Number')
    payment_branch_name = fields.Char(string='Branch Name')
    payment_account_holder = fields.Char(string='Account Holder Name')
    payment_mfs_txn_id = fields.Char(string='Transaction ID (TrxID)')
    payment_mfs_receiver_number = fields.Char(string='Receiver Number')
    payment_reference = fields.Char(string='Payment Reference')

    warning_text = fields.Text(compute='_compute_warning_text', readonly=True)

    _CARRY_FIELDS = (
        'payment_journal_id', 'payment_bank_method', 'payment_account_number',
        'payment_branch_name', 'payment_account_holder', 'payment_mfs_txn_id',
        'payment_mfs_receiver_number', 'payment_reference',
    )

    @api.model
    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        withdrawal = self.env['commission.withdrawal'].browse(
            vals.get('withdrawal_id') or self.env.context.get('default_withdrawal_id'))
        if withdrawal.exists():
            vals.setdefault('withdrawal_id', withdrawal.id)
            for fname in self._CARRY_FIELDS:
                if fname not in fields_list:
                    continue
                value = withdrawal[fname]
                vals[fname] = value.id if fname.endswith('_id') and value else value
        return vals

    @api.depends('payment_journal_id', 'payment_bank_method', 'payment_account_number',
                 'payment_branch_name', 'payment_account_holder',
                 'payment_mfs_txn_id', 'payment_mfs_receiver_number')
    def _compute_warning_text(self):
        """Recomputed from the SAME checker the model uses, against what is
        typed here — so the warning shrinks live as fields are filled."""
        for wizard in self:
            withdrawal = wizard.withdrawal_id
            if not withdrawal:
                wizard.warning_text = ''
                continue
            probe = withdrawal.new({
                'payment_journal_id': wizard.payment_journal_id.id,
                'payment_bank_method': wizard.payment_bank_method,
                'payment_account_number': wizard.payment_account_number,
                'payment_branch_name': wizard.payment_branch_name,
                'payment_account_holder': wizard.payment_account_holder,
                'payment_mfs_txn_id': wizard.payment_mfs_txn_id,
                'payment_mfs_receiver_number': wizard.payment_mfs_receiver_number,
            })
            wizard.warning_text = '\n'.join(
                '• %s' % w for w in probe._get_payment_detail_warnings())

    def _write_back(self):
        self.ensure_one()
        self.withdrawal_id.write({
            'payment_journal_id': self.payment_journal_id.id or False,
            'payment_bank_method': self.payment_bank_method,
            'payment_account_number': self.payment_account_number,
            'payment_branch_name': self.payment_branch_name,
            'payment_account_holder': self.payment_account_holder,
            'payment_mfs_txn_id': self.payment_mfs_txn_id,
            'payment_mfs_receiver_number': self.payment_mfs_receiver_number,
            'payment_reference': self.payment_reference,
        })

    def action_save_details(self):
        self.ensure_one()
        self._write_back()
        return {'type': 'ir.actions.act_window_close'}

    def action_mark_paid(self):
        """Pay out regardless of what's still blank. Calls action_mark_paid()
        directly (not the _ui wrapper) so the warning that produced this
        popup cannot bounce the user straight back into it."""
        self.ensure_one()
        self._write_back()
        return self.withdrawal_id.action_mark_paid()
