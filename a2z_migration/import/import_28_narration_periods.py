# -*- coding: utf-8 -*-
"""
Step 28 — the voucher narration, and the fiscal years

Two gaps the accounting audit found.

**Narration.** Every one of the 48,606 source vouchers carries a description —
"Received from customer: CUS000042-Mosharaf Hussain Bhuyan, Md. Osman G..." —
and NOT ONE reached Odoo. Step 11 put the voucher number plus a 180-character
slice of it into `ref`, which is the reference field, not the narration. So the
entries read as bare numbers: an auditor opening a journal entry sees an amount
and an account and no statement of what happened. `account.move.narration` is
the field the form shows and the reports print.

**Fiscal years.** `om_fiscal_year` is installed and zero years are defined. The
ledger spans 2021 to 2026, so every period-based report — closing, year
comparison, the fiscal-year filters — has nothing to work with.

Not done here, and deliberately: **cost centres.** `gldetail.xdiv`, `xsec` and
`xproj` are blank on all 102,763 lines — A2Z never used them. Analytic accounts
could be invented per project, but they would be an invention, not a migration.
Say the word and it becomes a one-line change; it should be a decision, not a
side effect.
"""
import os
import sys
from collections import defaultdict
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import load, clean   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

# ── 1. narration ─────────────────────────────────────────────────────────
narration_of = {}
for row in load('glheader'):
    voucher = clean(row.get('xvoucher'))
    text = clean(row.get('xnarration'))
    if voucher and text:
        narration_of[voucher] = text
print('vouchers with narration in the source: %s' % '{:,}'.format(len(narration_of)))

env.cr.execute("""
    SELECT id, split_part(ref, ' ', 1) FROM account_move
     WHERE move_type = 'entry' AND ref IS NOT NULL
       AND (narration IS NULL OR narration = '')
""")
rows = env.cr.fetchall()
print('entries with no narration: %s' % '{:,}'.format(len(rows)))

updates = []
missing = 0
for move_id, voucher in rows:
    text = narration_of.get(voucher)
    if not text:
        missing += 1
        continue
    updates.append((move_id, '<p>%s</p>' % escape(text)))
print('   can be filled : %s' % '{:,}'.format(len(updates)))
print('   voucher not in glheader: %s' % '{:,}'.format(missing))

if not DRY and updates:
    # narration is an Html field; the text is escaped and wrapped so a stray
    # ampersand in a customer name cannot break the rendering
    for i in range(0, len(updates), 2000):
        chunk = updates[i:i + 2000]
        env.cr.execute(
            "UPDATE account_move AS m SET narration = v.text "
            "FROM (VALUES %s) AS v(id, text) WHERE m.id = v.id"
            % ','.join(env.cr.mogrify('(%s,%s)', row).decode() for row in chunk))
    env.cr.commit()

env.cr.execute("SELECT count(*) FROM account_move WHERE narration IS NOT NULL AND narration <> ''")
print('entries carrying a narration now: %s' % '{:,}'.format(env.cr.fetchone()[0]))

# ── 2. fiscal years ──────────────────────────────────────────────────────
print('')
FY = env['account.fiscal.year'].sudo() if 'account.fiscal.year' in env else None
if FY is None:
    print('account.fiscal.year is not installed — skipping')
else:
    env.cr.execute("SELECT min(date), max(date) FROM account_move WHERE move_type = 'entry'")
    first, last = env.cr.fetchone()
    print('ledger spans %s to %s' % (first, last))
    made = 0
    # Cap at next year. The ledger's max date is 2034 because a handful of
    # entries carry future dates; creating fifteen fiscal years — most of them
    # for years that have not happened — clutters every period filter. Years
    # beyond this are made when they are reached.
    import datetime
    last_year = min(last.year, datetime.date.today().year + 1)
    if first and last:
        for year in range(first.year, last_year + 1):
            name = 'FY %s' % year
            if FY.search_count([('name', '=', name),
                                ('company_id', '=', env.company.id)]):
                continue
            if not DRY:
                FY.create({
                    'name': name,
                    'date_from': '%s-01-01' % year,
                    'date_to': '%s-12-31' % year,
                    'company_id': env.company.id,
                })
            made += 1
    print('fiscal years created: %s' % made)
    if not DRY:
        env.cr.commit()
    for fy in FY.search([], order='date_from'):
        print('   %-10s %s -> %s' % (fy.name, fy.date_from, fy.date_to))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    print('\nCOMMITTED')
