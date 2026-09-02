# -*- coding: utf-8 -*-
"""
Step 94 — the three live vouchers step 11 had to reject

Step 11 refuses any voucher whose debits and credits disagree, and it is right
to: Odoo enforces double entry in the database, and forcing a plug through
without saying so would put a number in the books that nobody chose. Fifty-six
vouchers never made it across. Fifty-three carry `xrecflag = 'Deleted'` and
belong nowhere. Three are live, and the mother software's own data is what does
not balance:

  JV--68300087  2021-08-25  Dr 614,275  and no credit line whatsoever
  JV--68300130  2021-11-23  Dr 164,003  and no credit line whatsoever
  PAY-68807601  2024-11-16  Dr   3,000  against 6,000 of credit

The three are NOT the same problem and must not get the same treatment.

**PAY-68807601 is a duplicate, and the dump proves it.** Its two credit lines
are byte-identical apart from the primary key: `sl` 59868 written at 11:14:04,
`sl` 59871 written at 11:17:00 — the same operator, three minutes later, same
account 1029, same 3,000. The `payment` table records the transaction as 3,000
and `agsalary` agrees. So the second credit is a mis-click, dropping it leaves
Dr 3,000 / Cr 3,000, and the entry is imported complete and correct.

**The other two have no credit side anywhere in the dump.** Both were checked
against every table: `JV--68300087` and `JV--68300130` each appear exactly
twice in the whole file — once in `glheader`, once in `gldetail`. The narration
of the second even names the cheque ("cheque no 0503976"), but the cheque
register has no row for it. The counter-account was never recorded.

Guessing it would be inventing a fact. Leaving the money out of Odoo would be
losing one. So the imbalance is posted to an account that says exactly what it
is — **A2Z Migration Suspense** — and the entries are left in DRAFT alongside
the rest of the legacy history. An accountant can see BDT 778,278 sitting in
suspense, identify the real bank or cash account from the cheque stubs, correct
the line and post. That is the standard treatment for a one-sided legacy entry,
and the only one that neither invents nor loses.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import load, clean, as_float, as_date  # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

# The one row the dump duplicated. Keyed by gldetail primary key, so it can
# only ever drop that exact line and never a legitimate second credit.
DUPLICATE_DETAIL_SL = '59871'

env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True))

Move = env['account.move'].sudo()
Account = env['account.account'].sudo()
Journal = env['account.journal'].sudo()
IMD = env['ir.model.data'].sudo()
company = env.company

acc_by_code = {}
for acc in Account.search([]):
    code = acc.with_company(company).code
    if code:
        acc_by_code[code] = acc.id

# ── the suspense account ─────────────────────────────────────────────────
suspense = Account.search([('code', '=', '9999')], limit=1)
if not suspense:
    suspense = Account.create({
        'code': '9999',
        'name': 'A2Z Migration Suspense',
        'account_type': 'asset_current',
        'company_ids': [(4, company.id)],
        'reconcile': False,
    })
    print('created account 9999 A2Z Migration Suspense')
else:
    print('suspense account: %s' % suspense.display_name)

# ── the lines, per voucher, with the duplicate dropped ───────────────────
WANT = {'JV--68300087', 'JV--68300130', 'PAY-68807601'}
lines_by_voucher = defaultdict(list)
dropped = 0
for row in load('gldetail'):
    voucher = clean(row.get('xvoucher'))
    if voucher not in WANT:
        continue
    if clean(row.get('sl')) == DUPLICATE_DETAIL_SL:
        dropped += 1
        print('dropping duplicate gldetail row sl=%s on %s (written 3 minutes '
              'after the identical line above it)' % (DUPLICATE_DETAIL_SL, voucher))
        continue
    acc_id = acc_by_code.get(clean(row.get('xacc')).replace('-', '.'))
    if not acc_id:
        raise SystemExit('account %s not in Odoo — cannot build %s'
                         % (clean(row.get('xacc')), voucher))
    amount = abs(as_float(row.get('xprime')))
    is_debit = clean(row.get('xflag')) == 'Debit'
    lines_by_voucher[voucher].append({
        'account_id': acc_id,
        'name': clean(row.get('xremarks'))[:120] or '/',
        'debit': amount if is_debit else 0.0,
        'credit': 0.0 if is_debit else amount,
    })

fallback = Journal.search([('code', '=like', 'A2Z%')], limit=1)
jrnl_by_doctype = {}
for journal in Journal.search([('code', '=like', 'A2Z%')]):
    jrnl_by_doctype[journal.name] = journal

created = skipped = 0
suspense_total = 0.0
for row in load('glheader'):
    voucher = clean(row.get('xvoucher'))
    if voucher not in WANT:
        continue
    key = 'move_%s' % voucher
    if IMD.search_count([('module', '=', 'a2z'), ('model', '=', 'account.move'),
                         ('name', '=', key)]):
        skipped += 1
        continue
    lines = list(lines_by_voucher.get(voucher, []))
    if not lines:
        continue
    dr = sum(l['debit'] for l in lines)
    cr = sum(l['credit'] for l in lines)
    gap = round(dr - cr, 2)
    if abs(gap) >= 0.01:
        # The source never recorded this side. Name it rather than guess it.
        lines.append({
            'account_id': suspense.id,
            'name': 'Counter-entry missing in the mother software',
            'debit': 0.0 if gap > 0 else -gap,
            'credit': gap if gap > 0 else 0.0,
        })
        suspense_total += abs(gap)
        print('%s: dr %s vs cr %s -> %s to suspense'
              % (voucher, '{:,.2f}'.format(dr), '{:,.2f}'.format(cr),
                 '{:,.2f}'.format(abs(gap))))
    else:
        print('%s: balances at %s once the duplicate is dropped'
              % (voucher, '{:,.2f}'.format(dr)))

    move = Move.create({
        'journal_id': (fallback and fallback.id) or False,
        'date': as_date(row.get('xdate')) or '2021-01-01',
        'ref': ('%s %s' % (voucher, clean(row.get('xnarration'))))[:180],
        'move_type': 'entry',
        'company_id': company.id,
        'line_ids': [(0, 0, l) for l in lines],
    })
    IMD.create({'module': 'a2z', 'name': key,
                'model': 'account.move', 'res_id': move.id})
    created += 1

print('')
print('entries created        : %s' % created)
print('already present, kept  : %s' % skipped)
print('duplicate lines dropped: %s' % dropped)
print('parked in suspense     : %s' % '{:,.2f}'.format(suspense_total))
print('all three are left in DRAFT, like the rest of the legacy history')

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
