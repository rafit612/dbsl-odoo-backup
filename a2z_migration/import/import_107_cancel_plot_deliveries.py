# -*- coding: utf-8 -*-
"""
Step 107 — cancel the delivery orders that step 106 brought with it

Confirming a sale order makes Odoo raise a delivery order for its lines. Step
106 confirmed 2,812 of them, so 2,812 transfers now sit in `confirmed` state.

They are harmless to the books — plots and flats are `consu`, so there is no
stock valuation layer and the trial balance is untouched — but they are wrong
as operations. Every one is a pending transfer for a piece of land sold
between 2020 and 2026. Nobody is going to pick it, and leaving them makes the
Inventory dashboard claim 2,812 outstanding jobs that do not exist.

Cancelling rather than deleting keeps each transfer readable and attached to
its sale order, and `action_cancel` is reversible.

Scoped to transfers whose sale order belongs to a MIGRATED plan (one carrying
an `a2z` external ID), so a delivery raised by real trading tomorrow cannot be
reached by this.
"""
import os

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
CHUNK = int(os.environ.get('A2Z_POST_CHUNK', '500'))
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True, mail_auto_subscribe_no_notify=True))

# Which sale orders came from a migrated plan?
env.cr.execute("""
    SELECT so.id
      FROM sale_order so
      JOIN installment_plan p ON p.sale_order_id = so.id
      JOIN ir_model_data d ON d.model = 'installment.plan'
                          AND d.res_id = p.id AND d.module = 'a2z'
""")
migrated_so = [r[0] for r in env.cr.fetchall()]
print('sale orders from a migrated plan: %s' % '{:,}'.format(len(migrated_so)))

Picking = env['stock.picking'].sudo()
pickings = Picking.search([('sale_id', 'in', migrated_so),
                           ('state', 'not in', ('done', 'cancel'))])
print('open transfers on them          : %s' % '{:,}'.format(len(pickings)))

env.cr.execute("SELECT count(*) FROM stock_picking WHERE state NOT IN ('done','cancel')")
open_before = env.cr.fetchone()[0]
print('open transfers in the whole db  : %s' % '{:,}'.format(open_before))
if len(pickings) != open_before:
    print('   (%s belong to something else and are left alone)'
          % '{:,}'.format(open_before - len(pickings)))

done = failed = 0
for i in range(0, len(pickings), CHUNK):
    chunk = pickings[i:i + CHUNK]
    try:
        with env.cr.savepoint():
            chunk.action_cancel()
            env.flush_all()
        done += len(chunk)
    except Exception:
        for pick in chunk:
            try:
                with env.cr.savepoint():
                    pick.action_cancel()
                    env.flush_all()
                done += 1
            except Exception as exc:
                failed += 1
                if failed <= 5:
                    print('   %s: %s' % (pick.name, str(exc).split('\n')[0][:80]))
    if not DRY:
        env.cr.commit()
    print('   %s / %s' % ('{:,}'.format(done), '{:,}'.format(len(pickings))), flush=True)

print('')
print('cancelled: %s   refused: %s' % ('{:,}'.format(done), '{:,}'.format(failed)))
env.cr.execute("SELECT state, count(*) FROM stock_picking GROUP BY 1 ORDER BY 2 DESC")
for st, n in env.cr.fetchall():
    print('   transfers now %-10s %s' % (st, '{:,}'.format(n)))

env.cr.execute("""
    SELECT round((sum(l.debit) - sum(l.credit))::numeric, 2)
      FROM account_move_line l JOIN account_move m ON m.id = l.move_id
     WHERE m.state = 'posted'""")
print('trial balance dr - cr: %s' % (env.cr.fetchone()[0] or 0))
env.cr.execute("SELECT count(*) FROM installment_schedule")
print('schedule lines still : %s' % '{:,}'.format(env.cr.fetchone()[0]))

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
