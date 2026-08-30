# -*- coding: utf-8 -*-
"""
Soft-warning popup shown when posting investor funding without the
money-received paperwork filled in.

Design intent (owner's explicit rule): this must WARN, never BLOCK. By the
time anyone opens this screen the investor's money has physically arrived —
refusing to record it because a branch name is missing would be worse than
recording it with a gap. So every field here is optional and the confirm
button always proceeds; whatever IS filled gets written onto the funding
journal entry and the investor receipt invoice for the accounts officer to
trace back later.
"""

from odoo import _, api, fields, models


class InvestmentFundingDetailWizard(models.TransientModel):
    _name = 'investment.funding.detail.wizard'
    _description = 'Confirm Investor Funding Payment Details'

    investment_id = fields.Many2one(
        'investment.record', required=True, readonly=True, ondelete='cascade')
    partner_id = fields.Many2one(related='investment_id.partner_id', readonly=True)
    amount = fields.Monetary(related='investment_id.amount', readonly=True)
    currency_id = fields.Many2one(related='investment_id.currency_id', readonly=True)

    receipt_journal_id = fields.Many2one(
        'account.journal',
        string='Received In (Bank / MFS / Cash)',
        domain="[('type', 'in', ('bank', 'cash'))]",
        help='Which bank account or mobile wallet the investor money came into.',
    )
    receipt_journal_is_mfs = fields.Boolean(related='receipt_journal_id.is_mfs', readonly=True)
    receipt_journal_type = fields.Selection(related='receipt_journal_id.type', readonly=True)

    funding_bank_method = fields.Selection([
        ('npsb', 'NPSB'), ('bftn', 'BFTN'), ('rtgs', 'RTGS'),
        ('cheque', 'Cheque'), ('other', 'Other'),
    ], string='Transfer Method')
    funding_account_number = fields.Char(string='Account Number')
    funding_branch_name = fields.Char(string='Branch Name')
    funding_account_holder = fields.Char(string='Account Holder Name')
    funding_mfs_txn_id = fields.Char(string='Transaction ID (TrxID)')
    funding_mfs_sender_number = fields.Char(string='Sender Number')
    funding_payment_note = fields.Char(string='Payment Note')

    warning_text = fields.Text(compute='_compute_warning_text', readonly=True)

    @api.model
    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        investment = self.env['investment.record'].browse(
            vals.get('investment_id') or self.env.context.get('default_investment_id'))
        if investment.exists():
            vals.setdefault('investment_id', investment.id)
            # Carry over anything already typed on the investment itself so the
            # popup is a continuation of that form, not a blank restart.
            for fname in ('receipt_journal_id', 'funding_bank_method', 'funding_account_number',
                          'funding_branch_name', 'funding_account_holder',
                          'funding_mfs_txn_id', 'funding_mfs_sender_number',
                          'funding_payment_note'):
                if fname not in fields_list:
                    continue
                value = investment[fname]
                vals[fname] = value.id if fname.endswith('_id') and value else value
        return vals

    @api.depends('receipt_journal_id', 'funding_account_number', 'funding_branch_name',
                 'funding_account_holder', 'funding_mfs_txn_id',
                 'funding_mfs_sender_number')
    def _compute_warning_text(self):
        """Live-recomputed from the SAME checker the model uses, against the
        values currently typed in this popup — so the warning shrinks as the
        user fills fields in, without saving anything yet."""
        for wizard in self:
            investment = wizard.investment_id
            if not investment:
                wizard.warning_text = ''
                continue
            probe = investment.new({
                'receipt_journal_id': wizard.receipt_journal_id.id,
                'funding_account_number': wizard.funding_account_number,
                'funding_branch_name': wizard.funding_branch_name,
                'funding_account_holder': wizard.funding_account_holder,
                'funding_mfs_txn_id': wizard.funding_mfs_txn_id,
                'funding_mfs_sender_number': wizard.funding_mfs_sender_number,
            })
            warnings = probe._get_funding_detail_warnings()
            wizard.warning_text = '\n'.join('• %s' % w for w in warnings)

    def _write_back(self):
        self.ensure_one()
        self.investment_id.write({
            'receipt_journal_id': self.receipt_journal_id.id or False,
            'funding_bank_method': self.funding_bank_method,
            'funding_account_number': self.funding_account_number,
            'funding_branch_name': self.funding_branch_name,
            'funding_account_holder': self.funding_account_holder,
            'funding_mfs_txn_id': self.funding_mfs_txn_id,
            'funding_mfs_sender_number': self.funding_mfs_sender_number,
            'funding_payment_note': self.funding_payment_note,
        })

    def action_save_details(self):
        """Save what's been typed and stay out of the funding flow, so the
        user can go collect the missing slip/TrxID and post later."""
        self.ensure_one()
        self._write_back()
        return {'type': 'ir.actions.act_window_close'}

    def action_post_funding(self):
        """Proceed with funding regardless of what's still blank. Calls
        action_register_funding() directly (not the _ui wrapper) so the
        warning that produced this popup cannot bounce the user straight
        back into it."""
        self.ensure_one()
        self._write_back()
        return self.investment_id.action_register_funding()
