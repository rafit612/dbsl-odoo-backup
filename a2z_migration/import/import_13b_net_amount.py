# -*- coding: utf-8 -*-
"""
Step 93 — net_amount on the migrated commission rows

`commission.record.create()` fills `deduction_amount`,
`administration_deduction_amount` and `net_amount` inside one block guarded by
`if vals.get('deduction_percent') is None:`. Step 13 passes
`deduction_percent = 0.0` explicitly — a deliberate decision, because the
source's `xcomm` is already what the agent earned and the 12.5% service charge
is recorded in the notes rather than deducted a second time.

0.0 is not None, so the guard skipped, and all 570,480 migrated rows were left
with those three fields NULL.

`net_amount` is what the balance formula sums
(`commission_record._read_balance_totals`, and the withdrawal screen), so every
agent's balance read BDT 0 instead of the BDT 67.5m actually outstanding. The
money was migrated correctly; it was simply invisible.

With both deduction percents at zero the arithmetic is exact:
`net_amount = commission_amount`. Written straight through SQL because
`net_amount` is a plain stored Monetary with no compute and no inverse — 570k
ORM writes would take hours to produce a column-for-column copy.

Idempotent: only rows where `net_amount IS NULL` are touched.
"""
import os

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

cr = env.cr

cr.execute("SELECT count(*), round(sum(commission_amount)::numeric, 0) "
           "  FROM commission_record WHERE net_amount IS NULL")
count, gross = cr.fetchone()
print('rows with no net_amount : %s' % '{:,}'.format(count or 0))
print('their gross commission  : %s' % '{:,.0f}'.format(gross or 0))

cr.execute("SELECT count(*) FROM commission_record "
           " WHERE net_amount IS NULL "
           "   AND (coalesce(deduction_percent, 0) <> 0 "
           "     OR coalesce(administration_deduction_percent, 0) <> 0)")
withheld = cr.fetchone()[0]
print('of those, carrying a deduction percent: %s' % '{:,}'.format(withheld))
if withheld:
    # Never guess at a deduction. If a row claims a percent, the arithmetic is
    # no longer "net equals gross" and this step is the wrong tool for it.
    raise SystemExit(
        'STOP: %s rows carry a non-zero deduction percent. This step only '
        'handles rows where nothing was deducted.' % withheld)

cr.execute("""
    UPDATE commission_record
       SET deduction_amount = 0.0,
           administration_deduction_amount = 0.0,
           net_amount = commission_amount
     WHERE net_amount IS NULL
""")
print('rows updated            : %s' % '{:,}'.format(cr.rowcount))

env.invalidate_all()

cr.execute("SELECT round(sum(net_amount)::numeric, 0) FROM commission_record "
           " WHERE state = 'approved' AND withdrawal_id IS NULL")
print('approved and unwithdrawn: %s' % '{:,.0f}'.format(cr.fetchone()[0] or 0))
cr.execute("SELECT round(sum(net_amount)::numeric, 0) FROM commission_record "
           " WHERE state = 'paid'")
print('already paid out        : %s' % '{:,.0f}'.format(cr.fetchone()[0] or 0))

if DRY:
    cr.rollback()
    print('DRY RUN — rolled back')
else:
    cr.commit()
    print('committed')
