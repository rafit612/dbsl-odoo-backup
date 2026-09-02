# -*- coding: utf-8 -*-
"""
Step 22 — split each agent's commission into what was PAID and what is OWED

The fault this fixes, found by verify_full.py: every employee's commission
balance read **zero**, even though ৳67,530,645 is still owed.

Why. The module counts as available only commission records in state
`approved` with no withdrawal attached
(`commission_record._read_balance_totals`, ~line 745). Step 13 imported all
570,480 historical records as `paid`, because upstream they were all
"processed". So:

    earned    (approved + paid)   ৳400,750,882   correct
    withdrawn (paid withdrawals)  ৳333,220,237   correct
    available (approved, unpaid)  ৳0             WRONG — should be ৳67.5m

The money is right in every total and wrong in the one number an agent
actually looks at.

The fix, per agent: walk their commission records oldest first, mark them
`paid` until the cumulative amount reaches what that agent actually withdrew
(from `commission.withdrawal`, state paid), and mark everything after that
`approved`. Oldest-first because the earliest earnings are the ones a payout
settles — the same FIFO the collections step already uses on the schedule.

Company accounts (AG-000001/2/4) keep `cancelled`: that is retained margin,
never payable, and it must stay out of every balance.

Done in SQL. The state column has no stored computed field depending on it
(checked: partner_id, is_withdrawn, maturity_date, maturity_year and
investment_year_number depend on the plan, the withdrawal link and the
investment — not on state), and `hr_employee.commission_balance` is a
non-stored compute that re-reads on demand.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

CR = env['commission.record'].sudo()
CW = env['commission.withdrawal'].sudo()
Emp = env['hr.employee'].sudo()

# what each agent actually took out
env.cr.execute("""
    SELECT employee_id, coalesce(sum(withdrawal_amount), 0)
      FROM commission_withdrawal
     WHERE state = 'paid' AND employee_id IS NOT NULL
     GROUP BY employee_id
""")
withdrawn = dict(env.cr.fetchall())
print('agents with paid withdrawals : %s' % '{:,}'.format(len(withdrawn)))
print('total withdrawn              : %s' % '{:,.0f}'.format(sum(withdrawn.values())))

# every payable historical record, oldest first
env.cr.execute("""
    SELECT cr.employee_id, cr.id, cr.commission_amount, cr.date
      FROM commission_record cr
     WHERE cr.state <> 'cancelled'
       AND cr.investment_record_id IS NULL
     ORDER BY cr.employee_id, cr.date NULLS LAST, cr.id
""")
rows = env.cr.fetchall()
print('payable historical records   : %s' % '{:,}'.format(len(rows)))

by_employee = defaultdict(list)
for employee_id, rec_id, amount, date in rows:
    by_employee[employee_id].append((rec_id, amount or 0.0))

to_paid, to_approved = [], []
short_paid = 0
for employee_id, records in by_employee.items():
    budget = withdrawn.get(employee_id, 0.0)
    used = 0.0
    for rec_id, amount in records:
        if used + amount <= budget + 0.01:
            to_paid.append(rec_id)
            used += amount
        else:
            to_approved.append(rec_id)
    if budget - used > 1.0:
        # the agent was paid MORE than their records account for — the 291-agent
        # finding from step 12. Leave it visible rather than inventing records.
        short_paid += 1

print('')
print('records to mark paid     : %s' % '{:,}'.format(len(to_paid)))
print('records to mark approved : %s (this becomes the payable balance)'
      % '{:,}'.format(len(to_approved)))
print('agents withdrawing MORE than their records total: %s' % '{:,}'.format(short_paid))

if DRY:
    print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    for state, ids in (('paid', to_paid), ('approved', to_approved)):
        for i in range(0, len(ids), 10000):
            env.cr.execute("UPDATE commission_record SET state = %s WHERE id IN %s",
                           (state, tuple(ids[i:i + 10000])))
    env.cr.commit()
    env.invalidate_all()
    print('updated')

print('')
print('%-42s %18s' % ('AFTER', 'AMOUNT'))
for label, domain in (('pending', [('state', '=', 'pending')]),
                      ('approved (owed to agents)', [('state', '=', 'approved')]),
                      ('paid', [('state', '=', 'paid')]),
                      ('cancelled (company margin)', [('state', '=', 'cancelled')])):
    records = CR.search(domain)
    print('%-42s %18s   %s records'
          % (label, '{:,.0f}'.format(sum(records.mapped('commission_amount'))),
             '{:,}'.format(len(records))))

emps = Emp.search([('legacy_agent_code', '!=', False)])
print('')
print('%-42s %18s' % ('EMPLOYEE TOTALS', ''))
print('%-42s %18s' % ('   earned', '{:,.0f}'.format(sum(emps.mapped('total_commission_earned')))))
print('%-42s %18s' % ('   withdrawn', '{:,.0f}'.format(sum(emps.mapped('total_commission_withdrawn')))))
print('%-42s %18s' % ('   balance (was 0 before this step)',
                      '{:,.0f}'.format(sum(emps.mapped('commission_balance')))))
print('%-42s %18s' % ('   control: earned - withdrawn', '{:,.0f}'.format(67530645)))
negative = emps.filtered(lambda e: e.commission_balance < -0.5)
print('%-42s %18s' % ('   employees with a negative balance', '{:,}'.format(len(negative))))
print('')
print('five agents with the largest balance owed:')
for emp in emps.sorted(lambda e: -e.commission_balance)[:5]:
    print('   %-30s earned %14s  withdrawn %14s  owed %14s'
          % (emp.name[:30], '{:,.0f}'.format(emp.total_commission_earned),
             '{:,.0f}'.format(emp.total_commission_withdrawn),
             '{:,.0f}'.format(emp.commission_balance)))

if DRY:
    env.cr.rollback()
