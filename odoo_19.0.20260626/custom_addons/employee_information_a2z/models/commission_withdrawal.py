# -*- coding: utf-8 -*-
"""Two-stage commission withdrawal: Draft -> Confirmed.

The owner wants withdrawals kept simple for now. installment_management's
flow has five steps (Submit, Approve, Create Invoice, Mark as Paid, plus the
invoice sync); this collapses them into one Confirm WITHOUT re-implementing any
of them, so every accounting entry is exactly the one the long flow posts:

* approve  — links the employee's approved commissions to the withdrawal
             (splitting the last one to match the amount exactly) and, when
             auto-generate is on, creates the bill;
* bill     — an in_receipt on the employee's partner: expense for the gross
             commission, retention income for company/administration
             deductions, payable for the net — this is what the partner
             ledger shows;
* paid     — posts the bill and registers a real account.payment from the
             Pay From journal, reconciling the payable.

It runs as one transaction: if any step raises (missing account, journal,
insufficient balance) nothing is kept and the withdrawal stays in Draft.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class CommissionWithdrawal(models.Model):
    _inherit = 'commission.withdrawal'

    # Same keys, so every existing record and domain keeps working; only the
    # label of the final state changes to match the two-stage wording.
    state = fields.Selection(selection=[
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('in_payment', 'In Payment'),
        ('paid', 'Confirmed'),
        ('rejected', 'Rejected'),
        ('cancelled', 'Cancelled'),
    ])

    # ------------------------------------------------------------------
    # Purpose — what the money was taken for
    # ------------------------------------------------------------------
    withdrawal_purpose_id = fields.Many2one(
        'a2z.withdrawal.purpose', string='Purpose', tracking=True,
        default=lambda self: self.env['a2z.withdrawal.purpose']._default_purpose(),
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help='What this money is being taken for. It decides which expense '
             'account the withdrawal bill debits.')
    purpose_note = fields.Char(
        string='Purpose Reason', tracking=True,
        help='Why the money was taken — required for purposes marked '
             '"Reason Required", such as Other Expense.')
    purpose_requires_note = fields.Boolean(
        related='withdrawal_purpose_id.requires_note')
    purpose_account_id = fields.Many2one(
        related='withdrawal_purpose_id.account_id', string='Purpose Account',
        help='Expense account this purpose books to. Empty means the '
             'commission expense account from Settings.')

    @api.constrains('withdrawal_purpose_id', 'purpose_note')
    def _check_purpose_note(self):
        for record in self:
            purpose = record.withdrawal_purpose_id
            if purpose.requires_note and not (record.purpose_note or '').strip():
                raise ValidationError(_(
                    'Write the reason for "%(purpose)s" on %(name)s — that is '
                    'what keeps it in the system instead of only in the '
                    'accountant\'s memory.',
                    purpose=purpose.name, name=record.name))

    def action_create_invoice(self):
        """Book the bill against the purpose's own expense account.

        installment_management always debits the commission expense account.
        That is right for a plain commission payout, but an event ticket, a
        loan, a product, food or a vehicle belongs in its own account so the
        P&L separates them. Everything else about the bill — the partner, the
        payable, the retention lines, the payment — is untouched, so a purpose
        with no account configured behaves exactly as before.
        """
        action = super().action_create_invoice()
        self._a2z_apply_purpose_to_invoice()
        return action

    def _a2z_apply_purpose_to_invoice(self):
        for record in self:
            purpose = record.withdrawal_purpose_id
            invoice = record.invoice_id.sudo()
            if not purpose or not invoice or invoice.state != 'draft':
                continue
            label = purpose.name
            if record.purpose_note:
                label = '%s: %s' % (purpose.name, record.purpose_note)
            # Only the commission expense line moves; the retention income and
            # pool/clearing lines keep the accounts the base flow chose.
            prefix = 'Commission Withdrawal - %s' % record.name
            for line in invoice.invoice_line_ids:
                if not (line.name or '').startswith(prefix):
                    continue
                vals = {'name': '%s [%s]' % (line.name, label)}
                if purpose.account_id:
                    vals['account_id'] = purpose.account_id.id
                line.write(vals)
            invoice.ref = ' · '.join(x for x in (invoice.ref, label) if x)
            record.message_post(body=_(
                'Purpose: %(label)s — booked to %(account)s.',
                label=label,
                account=(purpose.account_id.display_name
                         or _('the commission expense account'))))

    def action_a2z_confirm(self):
        self._check_withdrawal_approver_access()
        for record in self:
            if record.state != 'draft':
                raise UserError(_(
                    'Only a draft withdrawal can be confirmed; %(name)s is already %(state)s.',
                    name=record.name,
                    state=dict(record._fields['state']._description_selection(record.env)).get(record.state)))
            if not record.payment_journal_id:
                journal = record._default_payment_journal()
                if not journal:
                    raise UserError(_(
                        'Choose the cash, bank or mobile-wallet journal %s is paid from.',
                        record.name))
                record.payment_journal_id = journal
            if not record.payment_date:
                record.payment_date = fields.Date.context_today(record)
            record._a2z_check_payout_journal()

            record.action_submit()
            record.action_approve()
            if not record.invoice_id:
                record.action_create_invoice()
            record.action_mark_paid()

            record.message_post(body=_(
                'Confirmed in one step: commissions allocated, bill %(bill)s posted '
                'and paid from %(journal)s.',
                bill=record.invoice_id.name or '-',
                journal=record.payment_journal_id.display_name or '-'))
        return True

    def _a2z_check_payout_journal(self):
        """Refuse up front if the Pay From journal cannot post the payment.

        With om_account_accountant installed, Odoo 19 records a payment made
        through a method line that has no payment account WITHOUT any journal
        entry: the bill then shows "In Payment" with its whole amount still
        owing, and installment_management's Mark as Paid fails with a generic
        "could not be settled" error after everything else has run. Checking
        here names the journal and the fix instead."""
        self.ensure_one()
        journal = self.payment_journal_id
        lines = journal.sudo().outbound_payment_method_line_ids
        if not lines.filtered('payment_account_id'):
            raise UserError(_(
                'The journal "%(journal)s" cannot record payouts yet: its outgoing payment '
                'method has no account, so the payment would post no journal entry. '
                'In Accounting > Configuration > Journals > %(journal)s > Outgoing Payments, '
                'set the account (normally the journal\'s own cash or bank account), then confirm again.',
                journal=journal.display_name))
