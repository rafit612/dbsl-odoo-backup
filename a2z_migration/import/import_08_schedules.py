# -*- coding: utf-8 -*-
"""
Step 8 — installmentmst (442,220) -> installment.schedule

The schedule lines for each plan: typically 144 monthly instalments over
twelve years. This is the first step large enough to need the batched path —
one create per row would be ~442,000 round trips.

`INS-002278` is excluded by default: it carries 50,000 lines running to
6191-03-08 and holds every out-of-range due date in the file. Every other plan
ends by 2038. Set A2Z_INCLUDE_BAD_PLAN=YES to load it anyway.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step, load, clean, as_float, as_date   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
BAD_PLAN = 'INS-002278'
INCLUDE_BAD = os.environ.get('A2Z_INCLUDE_BAD_PLAN') == 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))
print('plan %s: %s' % (BAD_PLAN, 'INCLUDED' if INCLUDE_BAD else 'excluded (50,000 lines to year 6191)'))

Sched = env['installment.schedule'].sudo()
step = Step(env, 'Step 8 — schedules (installmentmst -> installment.schedule)',
            'installment.schedule', 'sched')

# plans, by the A2Z sale id they were imported under
plan_by_key = {}
for d in env['ir.model.data'].sudo().search(
        [('module', '=', 'a2z'), ('name', '=like', 'sale_%')]):
    plan_by_key[d.name[5:]] = d.res_id
print('installment plans available: %s' % '{:,}'.format(len(plan_by_key)))

# installmentmst does NOT reference the sale. salesdt.xquotnum is empty on every
# row, and no column of salesdt matches xinsnum. The link is the CUSTOMER:
# 2,778 of 2,783 schedule customers also appear in salesdt, and each customer
# has one sale. Some xinsnum values are blank too, so the stable per-row key is
# xsl, the table's own primary key.
plan_by_customer = {}
for row in load('salesdt'):
    cus = clean(row.get('xcus'))
    sale_key = clean(row.get('salesdtsl'))
    pid = plan_by_key.get(sale_key)
    if cus and pid:
        plan_by_customer.setdefault(cus, pid)
print('customers with an imported plan: %s' % '{:,}'.format(len(plan_by_customer)))

items, n, skipped_bad, no_plan = [], 0, 0, 0
missing_customers = set()
for row in load('installmentmst'):
    n += 1
    insnum = clean(row.get('xinsnum'))
    if insnum == BAD_PLAN and not INCLUDE_BAD:
        skipped_bad += 1
        continue
    cus = clean(row.get('xcus'))
    plan_id = plan_by_customer.get(cus)
    if not plan_id:
        no_plan += 1
        missing_customers.add(cus)
        continue
    seq = clean(row.get('xinssl')) or '0'
    key = clean(row.get('xsl'))          # the row's own primary key
    vals = {
        'plan_id': plan_id,
        'installment_number': int(seq) if seq.isdigit() else 0,
        'due_date': as_date(row.get('xdate')) or False,
        'amount': as_float(row.get('xamount')),
        'state': 'pending',
    }
    items.append((key, {k: v for k, v in vals.items() if v is not False}))

print('installmentmst rows read : %s' % '{:,}'.format(n))
print('   skipped, bad plan     : %s' % '{:,}'.format(skipped_bad))
print('   skipped, no plan match: %s  (%s customers)'
      % ('{:,}'.format(no_plan), '{:,}'.format(len(missing_customers))))
print('   to import             : %s' % '{:,}'.format(len(items)))

if items:
    step.bulk(items, chunk=2000)
step.report(expected=len(items))
print('')
print('schedule lines now: %s' % '{:,}'.format(Sched.search_count([])))
total = sum(Sched.search([]).mapped('amount'))
print('scheduled value    : %s' % '{:,.0f}'.format(total))
print('control total for the whole file (all plans): 14,510,029,244')

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
