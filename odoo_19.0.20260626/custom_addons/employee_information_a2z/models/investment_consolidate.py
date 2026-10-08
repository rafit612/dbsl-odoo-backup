# -*- coding: utf-8 -*-
"""One investor, one investment — consolidating duplicates.

Some investors were entered as several investments, one per customer ID, often
one per instalment of the money (the Kashem Vi list, 28 Sep 2026: 36
investors, 50 extra investments, ৳1.3 crore). Each carried its own royalty
schedule, its own commissions of every type and its own amount split.

The money itself really did come in, in those instalments, so the cash
receipts are NOT touched — the bank ledger keeps matching the bank statement.
What is corrected is the bookkeeping around them:

* each duplicate is archived as Deleted: every commission type cancelled
  (withdrawn commission recovered from the employee with a reason), royalty and
  renewal schedules cancelled, split and pools archived — but its receipt stays;
* its investor liability is moved from the duplicate's contact to the main
  investor by a transfer entry, so the partner ledger shows one investor owed
  the whole amount;
* the main investment is reset, its amount set to the total, and confirmed and
  funded again WITHOUT a new receipt: it reuses its own original receipt and its
  original funding date, so the royalty calendar does not move, and the split
  and commissions are rebuilt at the full amount.
"""
from markupsafe import Markup, escape

from odoo import _, fields, models
from odoo.exceptions import UserError


class InvestmentRecord(models.Model):
    _inherit = 'investment.record'

    a2z_reuse_receipt_move_id = fields.Many2one(
        'account.move', string='Original Receipt (kept)', readonly=True, copy=False,
        help='Receipt entry kept through a consolidation; re-used when the investment is funded again.')
    a2z_reuse_receipt_invoice_id = fields.Many2one(
        'account.move', string='Original Receipt Document (kept)', readonly=True, copy=False)
    a2z_original_amount = fields.Monetary(
        string='Amount Before Consolidation', readonly=True, copy=False, currency_field='currency_id')
    a2z_merged_into_id = fields.Many2one(
        'investment.record', string='Merged Into', readonly=True, copy=False,
        help='The investment this one was consolidated into.')

    # ------------------------------------------------------------------
    # Funding again without new money
    # ------------------------------------------------------------------
    def _create_funding_receipt_move(self, payment_date):
        if self.env.context.get('a2z_reuse_funding') and self.a2z_reuse_receipt_move_id:
            return self.a2z_reuse_receipt_move_id
        return super()._create_funding_receipt_move(payment_date)

    def _create_funding_receipt_invoice(self, payment_date):
        if self.env.context.get('a2z_reuse_funding') and self.a2z_reuse_receipt_invoice_id:
            return self.a2z_reuse_receipt_invoice_id
        return super()._create_funding_receipt_invoice(payment_date)

    def _a2z_fund_again_on_original_date(self):
        """installment_management funds on today's date unless the investment
        came from an A2Z invoice, in which case it keeps its funding date.
        Treat it as invoice-sourced for exactly this call, so the royalty
        calendar stays where it was, then put the flag back."""
        self.ensure_one()
        if not self.funding_date:
            raise UserError(_('%s has no funding date to keep.', self.name))
        original = self.maryland_source
        self.env.flush_all()
        self.env.cr.execute("UPDATE investment_record SET maryland_source = 'invoice' WHERE id = %s", (self.id,))
        self.invalidate_recordset(['maryland_source'])
        try:
            self.with_context(a2z_reuse_funding=True, skip_maryland_lock=True).action_register_funding()
        finally:
            self.env.flush_all()
            self.env.cr.execute('UPDATE investment_record SET maryland_source = %s WHERE id = %s',
                                (original, self.id))
            self.invalidate_recordset(['maryland_source'])

    # ------------------------------------------------------------------
    # Consolidate one investor
    # ------------------------------------------------------------------
    def _a2z_consolidate(self, duplicates, new_amount, reason):
        """`self` is the investment that is kept; `duplicates` are merged into it."""
        self.ensure_one()
        self._a2z_check_delete_right()
        main = self
        duplicates = duplicates.with_env(self.env)
        original_date = main.funding_date
        # Who entered what, captured BEFORE anything changes, for the log.
        origin = [(inv, inv._a2z_origin_line()) for inv in (main | duplicates)]
        for inv in (main | duplicates):
            inv.with_context(tracking_disable=True).a2z_original_amount = inv.amount
        creators = (main | duplicates).mapped('create_uid')
        for dup in duplicates:
            if dup == main:
                raise UserError(_('%s cannot be merged into itself.', main.name))
            dup._a2z_merge_into(main, reason)

        # Main: keep its receipt, reset, new amount, fund again on the same date.
        receipt, receipt_doc = main.receipt_move_id, main.funding_receipt_invoice_id
        old_amount = main.amount
        result = main._a2z_unwind(reason, 'adjust', verb=_('consolidated'), reverse_funding=False)
        main.with_context(tracking_disable=True).write({
            'a2z_reuse_receipt_move_id': receipt.id,
            'a2z_reuse_receipt_invoice_id': receipt_doc.id,
            'receipt_move_id': False,
            'funding_receipt_invoice_id': False,
        })
        main.with_context(skip_maryland_lock=True).write({'state': 'draft', 'amount': new_amount})
        hidden = main._a2z_hide_old_commissions()
        try:
            # active_test must be on: the rebuild's own guards have to see the
            # hidden old rows as gone. A caller that looked the investment up
            # with active_test=False (to find archived ones) would otherwise
            # pass that on and the year-1 commissions would never be made.
            rebuild = main.with_context(active_test=True)
            rebuild.action_confirm()
            rebuild._a2z_fund_again_on_original_date()
        finally:
            main._a2z_restore_old_commissions(hidden)
        if main.funding_date != original_date:
            raise UserError(_('%(name)s funding date moved from %(old)s to %(new)s — stopped.',
                              name=main.name, old=original_date, new=main.funding_date))
        result['summary'].append(_(
            'Amount %(old)s → %(new)s (the total of this investor\'s %(n)d investments); confirmed and funded '
            'again on the original funding date %(date)s using the original receipt %(receipt)s — no new '
            'money posted. Royalty schedule, amount split and commissions rebuilt at the full amount.',
            old=old_amount, new=new_amount, n=len(duplicates) + 1, date=original_date, receipt=receipt.name or '-'))
        main.message_post(body=Markup('<p><b>%s</b></p>%s<p><b>%s</b></p>%s') % (
            _('Consolidated by %(user)s. Reason: %(reason)s', user=self.env.user.name, reason=reason),
            main._a2z_summary_html(result['summary']),
            _('How it was entered (the cause):'),
            main._a2z_summary_html([line for _inv, line in origin])))
        main.message_post(body=main._a2z_bangla_note(duplicates, new_amount, creators))
        result['creators'] = creators
        return result

    # ------------------------------------------------------------------
    # installment_management generates the year-1 Investment Sale, In-charge
    # and Special Bonus commissions only if the investment has NONE yet — its
    # guards count every row, cancelled ones included. The investment's old,
    # cancelled (or recovered) commissions would therefore silently stop the
    # rebuilt investment from paying its year-1 commission at all. They are
    # set inactive for the length of the rebuild only, then put back exactly
    # as they were — all inside the same transaction.
    # ------------------------------------------------------------------
    def _a2z_hide_old_commissions(self):
        self.ensure_one()
        self.env.flush_all()
        self.env.cr.execute('SELECT id, active FROM commission_record WHERE investment_record_id = %s', (self.id,))
        rows = self.env.cr.fetchall()
        if rows:
            self.env.cr.execute('UPDATE commission_record SET active = FALSE WHERE id = ANY(%s)',
                                ([r[0] for r in rows],))
            self.env['commission.record'].invalidate_model(['active'])
        return rows

    def _a2z_restore_old_commissions(self, rows):
        if not rows:
            return
        self.env.flush_all()
        for flag in (True, False, None):
            ids = [r[0] for r in rows if r[1] is flag]
            if ids:
                self.env.cr.execute('UPDATE commission_record SET active = %s WHERE id = ANY(%s)', (flag, ids))
        self.env['commission.record'].invalidate_model(['active'])

    def _a2z_origin_line(self):
        self.ensure_one()
        receipt = self.receipt_move_id
        funded = _(' — funding posted by %(who)s on %(date)s (%(move)s)',
                   who=receipt.create_uid.name, date=receipt.date, move=receipt.name) if receipt else ''
        return _('%(name)s (A2Z %(voucher)s, customer %(customer)s, %(amount)s) — entered by %(who)s on '
                 '%(date)s%(funded)s',
                 name=self.name, voucher=self.maryland_voucher or '-',
                 customer=self.partner_maryland_customer_id or '-', amount='{:,.0f}'.format(self.amount),
                 who=self.create_uid.name, date=fields.Datetime.to_string(self.create_date)[:16],
                 funded=funded)

    def _a2z_bangla_note(self, duplicates, total, creators):
        """The note for the people who entered it, in Bangla, kept on the record."""
        self.ensure_one()
        entries = Markup('').join(
            Markup('<li>%s</li>') % escape('%s — A2Z %s, Customer ID %s, ৳%s' % (
                inv.name, inv.maryland_voucher or '-', inv.partner_maryland_customer_id or '-',
                '{:,.0f}'.format(inv.a2z_original_amount or inv.amount)))
            for inv in (self | duplicates))
        return Markup(
            '<p><b>📌 ভুল সংশোধনের নোট</b></p>'
            '<p>এই বিনিয়োগকারীর মোট <b>৳%(total)s</b> একটি investment হিসেবে না ঢুকিয়ে <b>%(n)d টি আলাদা '
            'investment</b> হিসেবে (আলাদা আলাদা Customer ID দিয়ে, কিস্তি অনুযায়ী) ঢোকানো হয়েছিল:</p>'
            '<ul>%(entries)s</ul>'
            '<p>এন্ট্রি করেছিলেন: <b>%(creators)s</b></p>'
            '<p><b>কেন এটা সমস্যা:</b> প্রতিটি আলাদা investment-এর জন্য আলাদা royalty schedule, আলাদা '
            'commission (sale, renewal, in-charge, special bonus, extra) আর আলাদা amount split তৈরি হয়েছিল।</p>'
            '<p><b>কী হতে পারত:</b> বিনিয়োগকারীর royalty ছোট ছোট ভাগে ভুল হিসাবে যেত; employee-দের commission '
            'ভুল হারে ও ভুল সময়ে হিসাব হত — কিছু commission ইতিমধ্যে তোলাও হয়ে গিয়েছিল; রিপোর্টে '
            'বিনিয়োগকারীর মোট বিনিয়োগ ভুল দেখাত; হিসাবের খাতায় তাঁর দায় কয়েকটি আলাদা নামে ভাগ হয়ে থাকত।</p>'
            '<p><b>এখন যা ঠিক করা হয়েছে:</b> অতিরিক্ত investment গুলো archive করা হয়েছে (মুছে ফেলা হয়নি, '
            'রেকর্ড রাখা আছে)। মূল investment <b>%(main)s</b> মোট ৳%(total)s-এ নতুন করে তৈরি হয়েছে — আসল '
            'funding তারিখ আর আসল ব্যাংক রসিদ ঠিক রেখে। আগে তোলা commission কারণসহ employee-র ব্যালেন্স থেকে '
            'adjust করা হয়েছে।</p>'
            '<p><b>মনে রাখবেন: Odoo-তে investment কিস্তিতে হয় না।</b> একজন বিনিয়োগকারীর একটি চুক্তি মানে একটি '
            'investment, পুরো টাকায় — টাকা কয়েক কিস্তিতে এলেও। নতুন এন্ট্রির আগে দেখে নিন বিনিয়োগকারীর আগে '
            'থেকেই investment আছে কিনা।</p>'
        ) % {
            'total': '{:,.0f}'.format(total), 'n': len(duplicates) + 1, 'entries': entries,
            'creators': ', '.join(creators.mapped('name')), 'main': self.name,
        }

    def _a2z_merge_into(self, main, reason):
        """Archive this duplicate, keep its receipt, move its liability to `main`."""
        self.ensure_one()
        if self.state == 'deleted':
            raise UserError(_('%s is already deleted.', self.name))
        result = self._a2z_unwind(reason, 'adjust', verb=_('merged into %s') % main.name, reverse_funding=False)
        transfer = self._a2z_move_liability_to(main, reason)
        if transfer:
            result['summary'].append(_('Investor liability moved to %(partner)s by %(move)s.',
                                       partner=main.partner_id.display_name, move=transfer.name))
        summary = self._a2z_summary_html(result['summary'])
        self.write({
            'state': 'deleted',
            'a2z_merged_into_id': main.id,
            'a2z_deleted_by': self.env.user.id,
            'a2z_deleted_on': fields.Datetime.now(),
            'a2z_delete_reason': reason,
            'a2z_delete_summary': summary,
        })
        self.message_post(body=Markup('<p><b>%s</b></p>%s') % (
            _('Merged into %(main)s by %(user)s. Reason: %(reason)s',
              main=main.name, user=self.env.user.name, reason=reason), summary))
        self.active = False
        return result

    def _a2z_move_liability_to(self, main, reason):
        """Re-point this duplicate's receipt credit lines to the main investor.

        The receipt credited the investor liability (and the reserved in-charge
        and administration shares) on the duplicate's contact. Same accounts,
        same amounts, other partner — debit off the duplicate, credit onto the
        main investor — so the bank lines are untouched and the partner ledger
        shows one investor."""
        self.ensure_one()
        receipt = self.receipt_move_id
        if not receipt or receipt.state != 'posted' or self.partner_id == main.partner_id:
            return self.env['account.move']
        credit_lines = receipt.line_ids.filtered(
            lambda l: l.credit and l.account_id.account_type not in ('asset_cash', 'liability_credit_card'))
        if not credit_lines:
            return self.env['account.move']
        journal = self.env['account.journal'].search(
            [('code', '=', 'IFR'), ('company_id', '=', self.company_id.id)], limit=1) or \
            self.env['account.journal'].search(
                [('type', '=', 'general'), ('company_id', '=', self.company_id.id)], limit=1)
        label = _('%(dup)s merged into %(main)s', dup=self.name, main=main.name)
        vals = []
        for line in credit_lines:
            vals.append((0, 0, {'name': label, 'account_id': line.account_id.id,
                                'partner_id': line.partner_id.id or self.partner_id.id,
                                'debit': line.credit, 'credit': 0.0}))
            vals.append((0, 0, {'name': label, 'account_id': line.account_id.id,
                                'partner_id': main.partner_id.id,
                                'debit': 0.0, 'credit': line.credit}))
        move = self.env['account.move'].sudo().create({
            'move_type': 'entry',
            'journal_id': journal.id,
            'date': fields.Date.context_today(self),
            'ref': _('Investor liability transfer — %s', label),
            'narration': reason,
            'company_id': self.company_id.id,
            'line_ids': vals,
        })
        move.action_post()
        return move
