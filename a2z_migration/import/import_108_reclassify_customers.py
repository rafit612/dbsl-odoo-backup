# -*- coding: utf-8 -*-
"""
Step 108 — recompute customer payment classification

`res_partner.payment_classification` is a STORED computed field, and its
source query counted `installment_schedule.state = 'overdue'`. The cron that
writes that state was never registered (fixed in 19.0.2.2.6), so when these
values were last computed NO row carried it. Every customer came out
`overdue_count = 0` and was stored as `paying_on_time`:

    paying_on_time      2,785
    chronic_late           22
    fully_paid_on_time      5
    defaulter               0
    non_payer               0

against a book where 2,655 of those "on time" customers had installments past
due and 1,147 had never paid a taka. The Defaulters KPI read zero while
2,587,452,900 was overdue.

The source query now reads the DUE DATE instead of the state (19.0.2.3.7), so
this recomputes what is stored. Touches only the classification fields; no
money, no schedule, no ledger.
"""
import os

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
CHUNK = int(os.environ.get('A2Z_POST_CHUNK', '400'))
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Partner = env['res.partner'].sudo()
customers = Partner.search([('customer_rank', '>', 0)])
print('customers to reclassify: %s' % '{:,}'.format(len(customers)))

env.cr.execute("""
    SELECT coalesce(payment_classification, '(none)'), count(*)
      FROM res_partner WHERE customer_rank > 0 GROUP BY 1 ORDER BY 2 DESC""")
print('')
print('before:')
for cls, n in env.cr.fetchall():
    print('   %-22s %s' % (cls, '{:,}'.format(n)))

field = Partner._fields['payment_classification']
done = 0
for i in range(0, len(customers), CHUNK):
    chunk = customers[i:i + CHUNK]
    # Invalidate then read: the stored value is what we are replacing, so it
    # must not be served from cache.
    env.invalidate_all()
    chunk.modified(['payment_classification'])
    env.add_to_compute(field, chunk)
    env.flush_all()
    done += len(chunk)
    if not DRY:
        env.cr.commit()
    print('   %s / %s' % ('{:,}'.format(done), '{:,}'.format(len(customers))), flush=True)

env.cr.execute("""
    SELECT coalesce(payment_classification, '(none)'), count(*)
      FROM res_partner WHERE customer_rank > 0 GROUP BY 1 ORDER BY 2 DESC""")
print('')
print('after:')
for cls, n in env.cr.fetchall():
    print('   %-22s %s' % (cls, '{:,}'.format(n)))

# Does it now agree with the schedule?
env.cr.execute("""
    SELECT count(*) FROM res_partner p
     WHERE p.customer_rank > 0
       AND p.payment_classification = 'paying_on_time'
       AND EXISTS (SELECT 1 FROM installment_schedule s
                     JOIN installment_plan pl ON pl.id = s.plan_id
                    WHERE pl.partner_id = p.id
                      AND s.state NOT IN ('paid', 'cancelled')
                      AND s.due_date < CURRENT_DATE)""")
print('')
print('still called "paying_on_time" while holding a past-due installment: %s   (want 0)'
      % '{:,}'.format(env.cr.fetchone()[0]))

env.cr.execute("""
    SELECT round((sum(l.debit) - sum(l.credit))::numeric, 2)
      FROM account_move_line l JOIN account_move m ON m.id = l.move_id
     WHERE m.state = 'posted'""")
print('trial balance dr - cr: %s   (must be unchanged at 0)' % (env.cr.fetchone()[0] or 0))

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
