# -*- coding: utf-8 -*-
"""
Step 11 — glheader (48,606) + gldetail (102,763) -> account.move / .line

The general ledger, 22 Oct 2020 to 31 Aug 2026.

Two things about the source that decide the mapping:

  * `xprime` is SIGNED — credits are stored negative — and `xflag` names the
    side. Odoo wants two positive columns, so the amount is taken as abs() and
    placed in debit or credit according to the flag. Reading xprime as-is makes
    every entry look doubly unbalanced.
  * 48,595 of 48,606 vouchers balance to the cent. The other 11 are genuinely
    unbalanced in the source (the worst is ৳614,275) and Odoo will not accept
    them; they are rejected with their imbalance recorded rather than being
    forced through with a plug entry.

Moves are left in DRAFT. Posting six years of history is a separate, deliberate
act — and posting is irreversible in Odoo once a lock date is set.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step, load, clean, as_float, as_date   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
LIMIT = int(os.environ.get('A2Z_LEDGER_LIMIT', '0'))     # 0 = everything
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))
if LIMIT:
    print('LIMIT: first %s vouchers only' % '{:,}'.format(LIMIT))

Move = env['account.move'].sudo()
Account = env['account.account'].sudo()
Journal = env['account.journal'].sudo()
company = env.company

acc_by_code = {a.code: a.id for a in Account.search([])}
jrnl_by_doctype = {}
DOC_TO_CODE = {
    'Sales Voucher': 'A2ZSA', 'Installment Collection': 'A2ZIC',
    'Payment Voucher': 'A2ZPV', 'Clearing Cheque': 'A2ZCC',
    'Down Payment Voucher': 'A2ZDP', 'Booking Payment': 'A2ZBP',
    'Booking Payment Extend Voucher': 'A2ZBE', 'Receipt Voucher': 'A2ZRC',
    'GL Voucher': 'A2ZGL', 'GL Single Entry': 'A2ZGL',
}
for doc, code in DOC_TO_CODE.items():
    j = Journal.search([('code', '=', code)], limit=1)
    if j:
        jrnl_by_doctype[doc] = j.id
fallback_journal = Journal.search([('code', '=', 'A2ZGL')], limit=1) \
    or Journal.search([('type', '=', 'general')], limit=1)
print('accounts available: %s | journals mapped: %s'
      % ('{:,}'.format(len(acc_by_code)), len(jrnl_by_doctype)))

# ── group the detail lines by voucher ────────────────────────────────────
lines_by_voucher = defaultdict(list)
missing_account = defaultdict(int)
detail_rows = 0
for row in load('gldetail'):
    detail_rows += 1
    code = clean(row.get('xacc')).replace('-', '.')
    acc_id = acc_by_code.get(code)
    if not acc_id:
        missing_account[code] += 1
        continue
    amount = abs(as_float(row.get('xprime')))
    is_debit = clean(row.get('xflag')) == 'Debit'
    lines_by_voucher[clean(row.get('xvoucher'))].append({
        'account_id': acc_id,
        'name': clean(row.get('xremarks'))[:120] or '/',
        'debit': amount if is_debit else 0.0,
        'credit': 0.0 if is_debit else amount,
    })
print('detail rows read: %s | vouchers with lines: %s'
      % ('{:,}'.format(detail_rows), '{:,}'.format(len(lines_by_voucher))))
if missing_account:
    print('   account codes not found: %d distinct, %s rows (e.g. %s)'
          % (len(missing_account), '{:,}'.format(sum(missing_account.values())),
             list(missing_account)[:5]))

# ── build the moves ──────────────────────────────────────────────────────
step = Step(env, 'Step 11 — ledger (glheader/gldetail -> account.move)',
            'account.move', 'move')
items = []
n = skipped_deleted = no_lines = unbalanced = 0
for row in load('glheader'):
    n += 1
    if LIMIT and len(items) >= LIMIT:
        break
    voucher = clean(row.get('xvoucher'))
    if clean(row.get('xrecflag')) == 'Deleted':
        skipped_deleted += 1
        continue
    lines = lines_by_voucher.get(voucher)
    if not lines:
        no_lines += 1
        continue
    dr = sum(l['debit'] for l in lines)
    cr = sum(l['credit'] for l in lines)
    if abs(dr - cr) >= 0.02:
        unbalanced += 1
        step.reject(voucher, 'unbalanced in the source: dr %.2f vs cr %.2f' % (dr, cr), row)
        continue
    date = as_date(row.get('xdate'))
    items.append((voucher, {
        'journal_id': jrnl_by_doctype.get(clean(row.get('xdoctype')),
                                          fallback_journal.id),
        'date': date or '2021-01-01',
        'ref': ('%s %s' % (voucher, clean(row.get('xnarration'))))[:180],
        'move_type': 'entry',
        'company_id': company.id,
        'line_ids': [(0, 0, l) for l in lines],
    }))

print('')
print('glheader rows read     : %s' % '{:,}'.format(n))
print('   deleted, skipped    : %s' % '{:,}'.format(skipped_deleted))
print('   no detail lines     : %s' % '{:,}'.format(no_lines))
print('   unbalanced, rejected: %s' % '{:,}'.format(unbalanced))
print('   to import           : %s' % '{:,}'.format(len(items)))

if items:
    step.bulk(items, chunk=500)
step.report(expected=len(items))

print('')
moves = Move.search([('journal_id.code', '=like', 'A2Z%')])
print('A2Z journal entries now: %s' % '{:,}'.format(len(moves)))
if moves:
    print('   all in draft: %s' % all(m.state == 'draft' for m in moves[:200]))
    total_dr = sum(env['account.move.line'].sudo().search(
        [('move_id', 'in', moves.ids[:5000])]).mapped('debit'))
    print('   debits on the first 5,000 moves: %s' % '{:,.0f}'.format(total_dr))
print('CONTROL for the whole file: debits 17,142,484,401 / credits 17,141,755,888')

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
