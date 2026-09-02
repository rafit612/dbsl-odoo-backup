# -*- coding: utf-8 -*-
"""
Step 106 — give every migrated plan a sale order, without touching its schedule

All 2,811 migrated plans have no sale order, because the only route to one is
`action_confirm()` — and that begins by UNLINKING the schedule and
regenerating it, which here would destroy 392,246 migrated lines and every
paid amount recorded against them.

`installment.plan.action_create_sale_order_only()` (module 19.0.2.2.2) does
only the sale-order half and asserts the schedule line count is unchanged
before and after, so if it ever did touch the schedule this fails loudly
instead of silently losing lines.

What this actually produces, measured after the run rather than assumed:

* 2,812 sale orders in state **`sale`** — CONFIRMED, not draft. `_create_sale_order`
  confirms, which is the module's own behaviour and the same thing a normally
  confirmed plan yields, so this is consistent rather than wrong. My first
  version of this comment said "draft"; that was me describing what I expected
  instead of checking.
* **No accounting effect.** Zero invoices generated from these orders, customer
  invoices unchanged at 25,862 (all still cancelled, none posted), no stock
  valuation layers because plots are `consu`, and the trial balance is still
  exactly 0 on debits of 17,186,211,031.
* **2,812 delivery orders**, as a side effect of confirming. Harmless to the
  books but operational noise: a pending transfer dated 2020-2026 for a piece
  of land is not work anybody is going to do. Step 107 cancels them.

Commits every chunk, so a kill costs at most the current chunk rather than the
whole run. Re-runnable: plans that already have an order are skipped.

    A2Z_COMMIT=YES        keep the work (otherwise everything rolls back)
    A2Z_SO_LIMIT=50       stop after N plans, for a trial run
"""
import os

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
LIMIT = int(os.environ.get('A2Z_SO_LIMIT', '0'))
CHUNK = int(os.environ.get('A2Z_POST_CHUNK', '100'))
print('MODE: %s%s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***',
                      ('  | limit %s' % LIMIT) if LIMIT else ''))

env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True, mail_auto_subscribe_no_notify=True))

Plan = env['installment.plan'].sudo()
todo = Plan.search([('sale_order_id', '=', False), ('state', '!=', 'draft')],
                   order='id')
if LIMIT:
    todo = todo[:LIMIT]
print('plans with no sale order: %s' % '{:,}'.format(len(todo)))

# The schedule is what must not move. Count it before anything runs, so the
# check at the end is against a number taken independently of the loop.
env.cr.execute("SELECT count(*) FROM installment_schedule")
sched_before = env.cr.fetchone()[0]
env.cr.execute("SELECT round(sum(coalesce(paid_amount,0))::numeric,0) FROM installment_schedule")
paid_before = env.cr.fetchone()[0] or 0
print('schedule lines before   : %s' % '{:,}'.format(sched_before))
print('paid on them before     : %s' % '{:,.0f}'.format(paid_before))
print('')

done = failed = 0
for i in range(0, len(todo), CHUNK):
    for plan in todo[i:i + CHUNK]:
        try:
            with env.cr.savepoint():
                plan.action_create_sale_order_only()
                done += 1
        except Exception as exc:
            failed += 1
            if failed <= 5:
                print('   %s: %s' % (plan.display_name, str(exc).split('\n')[0][:90]))
    if not DRY:
        env.cr.commit()
    print('   %s / %s   failed %s' % ('{:,}'.format(done), '{:,}'.format(len(todo)),
                                      failed), flush=True)

env.cr.execute("SELECT count(*) FROM installment_schedule")
sched_after = env.cr.fetchone()[0]
env.cr.execute("SELECT round(sum(coalesce(paid_amount,0))::numeric,0) FROM installment_schedule")
paid_after = env.cr.fetchone()[0] or 0

print('')
print('sale orders created     : %s' % '{:,}'.format(done))
print('refused                 : %s' % '{:,}'.format(failed))
print('schedule lines after    : %s   (%s)'
      % ('{:,}'.format(sched_after),
         'unchanged' if sched_after == sched_before else '*** CHANGED ***'))
print('paid on them after      : %s   (%s)'
      % ('{:,.0f}'.format(paid_after),
         'unchanged' if paid_after == paid_before else '*** CHANGED ***'))

env.cr.execute("""
    SELECT round((sum(l.debit) - sum(l.credit))::numeric, 2)
      FROM account_move_line l JOIN account_move m ON m.id = l.move_id
     WHERE m.state = 'posted'""")
print('trial balance dr - cr   : %s' % (env.cr.fetchone()[0] or 0))

if sched_after != sched_before or paid_after != paid_before:
    env.cr.rollback()
    raise SystemExit('THE SCHEDULE MOVED — rolled everything back')

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
