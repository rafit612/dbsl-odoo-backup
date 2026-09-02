# -*- coding: utf-8 -*-
"""
Step 10 — journals

Two sets, because the source needs both.

1. One journal per A2Z document type, so every voucher keeps its
   classification: Payment Voucher, Installment Collection, Clearing Cheque,
   Sales Voucher, Down Payment Voucher, Booking Payment, Receipt Voucher,
   GL Voucher, GL Single Entry, Booking Payment Extend.

   All are Miscellaneous (type `general`) except Sales Voucher, which is a
   sale journal. That is deliberate: the real bank or cash account is on the
   LINE (gldetail.xacc, usage Bank/Cash), the entries balance on their own, and
   a `general` journal books them exactly as recorded. Forcing them through
   Odoo bank journals would drag in the suspense-account and statement
   machinery, which has nothing to reconcile against for six-year-old history.

2. A bank journal per real bank account (7) and a cash journal for the cash
   account, so day-to-day receipts and payments have somewhere to go in Odoo
   after the migration.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step, load, clean   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Journal = env['account.journal'].sudo()
Account = env['account.account'].sudo()
company = env.company

DOCTYPE_JOURNALS = {
    'Sales Voucher':                  ('A2Z Sales', 'A2ZSA', 'sale'),
    'Installment Collection':         ('A2Z Installment Collection', 'A2ZIC', 'general'),
    'Payment Voucher':                ('A2Z Payment Voucher', 'A2ZPV', 'general'),
    'Clearing Cheque':                ('A2Z Cheque Clearing', 'A2ZCC', 'general'),
    'Down Payment Voucher':           ('A2Z Down Payment', 'A2ZDP', 'general'),
    'Booking Payment':                ('A2Z Booking Payment', 'A2ZBP', 'general'),
    'Booking Payment Extend Voucher': ('A2Z Booking Extend', 'A2ZBE', 'general'),
    'Receipt Voucher':                ('A2Z Receipt', 'A2ZRC', 'general'),
    'GL Voucher':                     ('A2Z Miscellaneous', 'A2ZGL', 'general'),
    'GL Single Entry':                ('A2Z Miscellaneous', 'A2ZGL', 'general'),
}

step = Step(env, 'Step 10 — journals per A2Z document type',
            'account.journal', 'journal')
made = {}
for doctype, (name, code, jtype) in DOCTYPE_JOURNALS.items():
    if code in made:
        continue
    existing = Journal.search([('code', '=', code), ('company_id', '=', company.id)], limit=1)
    if existing:
        made[code] = existing
        print('   %-32s -> %-28s (existing %s)' % (doctype, name, code))
        continue
    made[code] = step.upsert(code, {
        'name': name, 'code': code, 'type': jtype, 'company_id': company.id,
    })
    print('   %-32s -> %-28s %s/%s' % (doctype, name, code, jtype))
step.report()

# ── bank and cash journals, one per real account ─────────────────────────
print('')
print('Step 10b — bank / cash journals from the accounts marked Bank and Cash')
bank_step = Step(env, 'Step 10b — bank & cash journals', 'account.journal', 'bankj')
seen_codes = set(Journal.search([]).mapped('code'))
n = 0
for row in load('glchart'):
    usage = clean(row.get('xaccusage'))
    if usage not in ('Bank', 'Cash'):
        continue
    acc_code = clean(row.get('xacc')).replace('-', '.')
    name = clean(row.get('xdesc'))[:60] or acc_code
    account = Account.search([('code', '=', acc_code)], limit=1)
    jcode = ('B' if usage == 'Bank' else 'C') + acc_code.replace('.', '')[:4]
    suffix = 1
    base = jcode
    while jcode in seen_codes:
        suffix += 1
        jcode = '%s%d' % (base[:4], suffix)
    seen_codes.add(jcode)
    vals = {'name': name, 'code': jcode, 'company_id': company.id,
            'type': 'bank' if usage == 'Bank' else 'cash'}
    if account:
        vals['default_account_id'] = account.id
    try:
        bank_step.upsert(acc_code, vals)
        n += 1
        print('   %-6s %-42s -> %s (%s)' % (acc_code, name[:42], jcode, vals['type']))
    except Exception as exc:
        bank_step.reject(acc_code, '%s: %s' % (type(exc).__name__, str(exc).split('\n')[0][:80]), row)
bank_step.report(expected=n)

print('')
print('journals in this company now: %s' % '{:,}'.format(Journal.search_count([])))
for j in Journal.search([], order='type, code'):
    print('   %-8s %-34s %s' % (j.code, (j.name or '')[:34], j.type))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
