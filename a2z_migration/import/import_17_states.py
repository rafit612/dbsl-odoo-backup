# -*- coding: utf-8 -*-
"""
Step 17 — put every plan into the state its own payment history says it is in

After step 7 all 2,812 plans sat in `draft`, even the ones with 24,715 paid
installments behind them. In the source every sale is `xstatus = 'Confirmed'`
(2,812 of them; the 2 marked Deleted were already rejected), so no plan should
be draft at all.

The state is derived from the schedule, not from a column, because that is what
the module itself does (`installment_schedule._check_plan_completion`):

    every line paid              -> completed
    some paid / partially paid   -> in_progress
    nothing paid yet             -> confirmed

`action_confirm()` is deliberately NOT used. It REGENERATES the schedule
(installment_plan.py ~1500), which would destroy the 392,210 migrated lines and
every paid amount on them. The state is therefore written directly, exactly as
`_check_plan_completion` writes it.

The commission structure IS snapshotted, because a plan that is still
collecting needs a frozen chain for its future payments to pay against. It is
attempted per plan and skipped where it cannot resolve — a 3-year-old plan
whose agent has since left must not block the migration.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
SNAPSHOT = os.environ.get('A2Z_SNAPSHOT', 'YES') == 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Plan = env['installment.plan'].sudo()

env.cr.execute("""
    SELECT pl.id,
           count(s.id)                                          AS lines,
           count(s.id) FILTER (WHERE s.state = 'paid')           AS paid,
           count(s.id) FILTER (WHERE s.state = 'partial')        AS partial,
           coalesce(sum(s.paid_amount), 0)                       AS collected
      FROM installment_plan pl
      LEFT JOIN installment_schedule s ON s.plan_id = pl.id
     GROUP BY pl.id
""")
rows = env.cr.fetchall()
print('plans: %s' % '{:,}'.format(len(rows)))

buckets = {'completed': [], 'in_progress': [], 'confirmed': [], 'no_schedule': []}
for plan_id, lines, paid, partial, collected in rows:
    if not lines:
        buckets['no_schedule'].append(plan_id)
    elif paid == lines:
        buckets['completed'].append(plan_id)
    elif paid or partial:
        buckets['in_progress'].append(plan_id)
    else:
        buckets['confirmed'].append(plan_id)

for state in ('completed', 'in_progress', 'confirmed', 'no_schedule'):
    print('   %-14s %s' % (state, '{:,}'.format(len(buckets[state]))))

# A plan with no schedule at all is still a confirmed sale in the source.
buckets['confirmed'] += buckets.pop('no_schedule')

for state, ids in buckets.items():
    for i in range(0, len(ids), 500):
        Plan.browse(ids[i:i + 500]).write({'state': state})
    env.cr.flush()

snapped = failed = 0
if SNAPSHOT:
    ongoing = Plan.browse(buckets['in_progress'] + buckets['confirmed'])
    for plan in ongoing:
        try:
            with env.cr.savepoint():
                plan._snapshot_commission_structure()
            snapped += 1
        except Exception:
            failed += 1
    print('')
    print('commission structure frozen on %s plans still collecting (%s could not resolve)'
          % ('{:,}'.format(snapped), '{:,}'.format(failed)))

env.invalidate_all()
print('')
print('%-16s %8s %18s' % ('STATE', 'PLANS', 'CONTRACT VALUE'))
for state in ('draft', 'confirmed', 'in_progress', 'completed', 'cancelled'):
    plans = Plan.search([('state', '=', state)])
    if not plans:
        continue
    print('%-16s %8s %18s' % (state, '{:,}'.format(len(plans)),
                              '{:,.0f}'.format(sum(plans.mapped('total_amount')))))

inv = env['investment.record'].sudo()
print('')
print('investments by state:')
for state in ('draft', 'confirmed', 'active', 'matured', 'closed', 'cancelled'):
    if state in dict(inv._fields['state'].selection):
        n = inv.search_count([('state', '=', state)])
        if n:
            print('   %-12s %s' % (state, '{:,}'.format(n)))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
