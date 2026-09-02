# -*- coding: utf-8 -*-
"""
Step 18a — the accounting configuration the invoice run needs, and a clean slate

The 200-invoice pilot exposed two configuration faults. Both are fixed here,
and the pilot's documents are removed so the full run starts from one
consistent state rather than two.

**1. Payments produced no journal entry and reconciled nothing.**
Odoo 19 changed `account.payment`: `_generate_journal_entry()` only builds a
move for payments that have an `outstanding_account_id`
(account/models/account_payment.py), and nothing set one — so all 200 payments
sat in the new `in_process` state with `move_id` empty, and every invoice still
showed its full amount as residual. Registering a payment was not enough.

The fix is the "post straight to the bank account" configuration: set the
inbound payment method line's `payment_account_id` to the journal's own
asset_cash account. Then the payment posts Bank Dr / Receivable Cr, the
register wizard reconciles it against the invoice, and `action_post` moves the
payment to `paid` (the asset_cash branch at account_payment.py:1141) instead of
parking it in outstanding receipts.

That is the RIGHT choice here specifically because this is history: these
collections reached the bank years ago. Outstanding receipts exist to hold
money that is received but not yet seen on a bank statement, and there is no
statement left to match.

**2. Invoices credited the wrong income account.**
With no income account on the product, Odoo fell back to the journal default,
"400100 Income Clearing Account". A2Z's own land-sale income account is
`3001 Sales` — the account the 2,812 legacy sale entries credit with
৳15,292,651,898. The invoices have to land there or the P&L splits land revenue
across two accounts.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

ARMED = os.environ.get('A2Z_COMMIT') == 'YES'
print('MODE: %s' % ('*** COMMITTING ***' if ARMED else 'REPORT ONLY'))

Journal = env['account.journal'].sudo()
Account = env['account.account'].sudo()
Move = env['account.move'].sudo()
Payment = env['account.payment'].sudo()
Sched = env['installment.schedule'].sudo()
Tmpl = env['product.template'].sudo()

# ── 1. the payment journal ───────────────────────────────────────────────
journal = Journal.search([('type', '=', 'bank'), ('company_id', '=', env.company.id)], limit=1)
print('journal        : %s (default account %s)'
      % (journal.name, journal.default_account_id.display_name))
inbound = journal.inbound_payment_method_line_ids
print('inbound lines  : %s' % ', '.join(
    '%s (outstanding=%s)' % (l.name, l.payment_account_id.display_name or 'NONE')
    for l in inbound))

# ── 2. the income account ────────────────────────────────────────────────
sales = Account.search([('code', '=', '3001')], limit=1) or \
    Account.search([('name', 'ilike', 'Sales'), ('account_type', '=', 'income')], limit=1)
print('income account : %s' % sales.display_name)

tmpl = Tmpl.search([('name', '=', 'Installment Payment Service')], limit=1)
print('product        : %s (income account now %s)'
      % (tmpl.display_name or 'NOT CREATED YET',
         tmpl.property_account_income_id.display_name or 'unset -> journal default'))

# ── 3. what the pilot left behind ────────────────────────────────────────
invoices = Move.search([('move_type', '=', 'out_invoice')])
payments = Payment.search([])
print('')
print('pilot documents to remove: %s invoices, %s payments'
      % ('{:,}'.format(len(invoices)), '{:,}'.format(len(payments))))

if not ARMED:
    print('\nREPORT ONLY — set A2Z_COMMIT=YES to apply')
else:
    # Config first, and committed on its own: if clearing the pilot then fails,
    # the configuration fix must not be lost with it.
    for line in inbound:
        line.payment_account_id = journal.default_account_id.id
    if tmpl and sales:
        tmpl.property_account_income_id = sales.id
    env.cr.commit()
    print('')
    print('configuration applied:')
    for line in journal.inbound_payment_method_line_ids:
        print('   %-28s outstanding = %s' % (line.name, line.payment_account_id.display_name))
    print('   %-28s income      = %s' % (tmpl.name, tmpl.property_account_income_id.display_name))

    # ── the pilot cleanup is one-time, and now dangerous ─────────────
    # This block existed to remove a 200-invoice pilot. The full run has since
    # produced 25,787 invoices and 25,787 payments, and a resumed pipeline
    # re-entering this step would delete every one of them — it very nearly
    # did on 2026-09-01, and was stopped mid-run.
    #
    # The cleanup only ever made sense against a pilot, so it now says so: more
    # than PILOT_MAX documents means this is the real history, not a pilot, and
    # the step does the configuration half of its job and stops. A2Z_PILOT_WIPE
    # exists for the one case where somebody genuinely does want the documents
    # gone, and has to be asked for by hand.
    PILOT_MAX = int(os.environ.get('A2Z_PILOT_MAX', '500'))
    WIPE = os.environ.get('A2Z_PILOT_WIPE') == 'YES'
    if (len(invoices) > PILOT_MAX or len(payments) > PILOT_MAX) and not WIPE:
        print('')
        print('NOT a pilot: %s invoices and %s payments are the real migrated'
              % ('{:,}'.format(len(invoices)), '{:,}'.format(len(payments))))
        print('history. Configuration applied; nothing deleted.')
        print('Set A2Z_PILOT_WIPE=YES only if you truly mean to destroy them.')
        raise SystemExit(0)

    # Now the pilot. account_move.unlink() in this module refuses anything in
    # the audit trail — posted, paid, or linked to a plan/schedule — and it is
    # right to. The sanctioned route is to take the documents back OUT of the
    # audit trail first, in the order the guard checks:
    #   payments (so payment_state falls back to not_paid)
    #   -> schedule.invoice_id
    #   -> invoice back to draft
    #   -> the plan/schedule links on the move itself
    # An invoice that is draft, unpaid, unlinked and carries no commission is
    # deletable by the module's own rules, with no patch and no forcing.
    print('')
    for i in range(0, len(payments), 200):
        chunk = payments[i:i + 200]
        try:
            with env.cr.savepoint():
                chunk.action_draft()
        except Exception as exc:
            print('   payments would not go to draft: %s' % str(exc).split('\n')[0][:80])
        chunk.unlink()
    print('   payments removed: %s' % '{:,}'.format(len(payments)))

    Sched.search([('invoice_id', 'in', invoices.ids)]).write({'invoice_id': False})
    env.cr.flush()

    removed = 0
    for i in range(0, len(invoices), 100):
        chunk = invoices[i:i + 100]
        chunk.button_draft()
        chunk.write({'installment_plan_id': False, 'installment_schedule_id': False})
        env.cr.flush()
        chunk.unlink()
        removed += len(chunk)
    env.cr.commit()
    print('   invoices removed: %s' % '{:,}'.format(removed))

    print('')
    print('invoices remaining : %s' % Move.search_count([('move_type', '=', 'out_invoice')]))
    print('payments remaining : %s' % Payment.search_count([]))
    print('schedules pointing at an invoice: %s'
          % Sched.search_count([('invoice_id', '!=', False)]))
    print('schedule lines with money (the full run\'s workload): %s'
          % '{:,}'.format(Sched.search_count([('paid_amount', '>', 0)])))
