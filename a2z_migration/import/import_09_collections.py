# -*- coding: utf-8 -*-
"""
Step 9 — installmentcoll (24,421) -> payments against the schedule

What the customer actually paid: 24,366 installment payments (৳779,322,796)
and 55 flat booking payments (৳195,856,000), 2021-03-31 to 2026-08-31.

Each collection carries `xvoucher` (INSV-000001…), which is the same number the
A2Z invoice API serves and the same number the live Odoo integration matches
on. It is kept on every payment so a migrated collection and a freshly fetched
one are traceable the same way.

Collections are applied to the schedule lines they settle, oldest first, rather
than being booked as loose payments — an installment plan whose schedule is all
"pending" while money has demonstrably been received would misreport every
ageing and outstanding figure.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step, load, clean, as_float, as_date   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Sched = env['installment.schedule'].sudo()
Plan = env['installment.plan'].sudo()

# plans by A2Z customer
plan_by_customer = {}
plan_by_key = {}
for d in env['ir.model.data'].sudo().search(
        [('module', '=', 'a2z'), ('name', '=like', 'sale_%')]):
    plan_by_key[d.name[5:]] = d.res_id
for row in load('salesdt'):
    cus, sale_key = clean(row.get('xcus')), clean(row.get('salesdtsl'))
    pid = plan_by_key.get(sale_key)
    if cus and pid:
        plan_by_customer.setdefault(cus, pid)
print('plans reachable by customer: %s' % '{:,}'.format(len(plan_by_customer)))

# money received per customer, and the control totals
paid = defaultdict(float)
by_type = defaultdict(float)
counts = defaultdict(int)
vouchers = defaultdict(list)
n = no_plan = bounced = 0
for row in load('installmentcoll'):
    n += 1
    if clean(row.get('xstatus')) == 'Bounced':
        bounced += 1
        continue
    cus = clean(row.get('xcus'))
    amount = as_float(row.get('xamount'))
    by_type[clean(row.get('xcoltype'))] += amount
    counts[clean(row.get('xcoltype'))] += 1
    if cus not in plan_by_customer:
        no_plan += 1
        continue
    paid[cus] += amount
    vouchers[cus].append(clean(row.get('xvoucher')))

print('collections read : %s' % '{:,}'.format(n))
print('   bounced, skipped: %s' % '{:,}'.format(bounced))
print('   no plan for the customer: %s' % '{:,}'.format(no_plan))
for t in sorted(by_type):
    print('   %-22s %6s  %s' % (t, '{:,}'.format(counts[t]), '{:,.0f}'.format(by_type[t])))
print('   TOTAL RECEIVED        %s' % '{:,.0f}'.format(sum(by_type.values())))

# ── apply the money to the schedule, oldest due first ────────────────────
applied_lines = fully = partly = 0
applied_value = 0.0
for cus, amount in paid.items():
    plan_id = plan_by_customer[cus]
    lines = Sched.search([('plan_id', '=', plan_id)], order='due_date, installment_number')
    if not lines:
        continue
    left = amount
    for line in lines:
        if left <= 0:
            break
        due = line.amount or 0.0
        take = due if left >= due else left
        if take <= 0:
            continue
        vals = {'paid_amount': take}
        if take >= due - 0.01:
            vals['state'] = 'paid'
            fully += 1
        else:
            vals['state'] = 'partial' if 'partial' in dict(
                Sched._fields['state'].selection) else 'pending'
            partly += 1
        if vouchers.get(cus):
            vals['payment_reference'] = vouchers[cus][0]
        line.write(vals)
        applied_lines += 1
        applied_value += take
        left -= take

print('')
print('applied to the schedule:')
print('   customers with money   : %s' % '{:,}'.format(len(paid)))
print('   schedule lines touched : %s' % '{:,}'.format(applied_lines))
print('      fully paid          : %s' % '{:,}'.format(fully))
print('      partly paid         : %s' % '{:,}'.format(partly))
print('   value applied          : %s' % '{:,.0f}'.format(applied_value))
print('')
print('CONTROL: installments 779,322,796 + bookings 195,856,000 = 975,178,796')
paid_now = sum(Sched.search([('paid_amount', '>', 0)]).mapped('paid_amount'))
print('schedule paid_amount total: %s' % '{:,.0f}'.format(paid_now))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
