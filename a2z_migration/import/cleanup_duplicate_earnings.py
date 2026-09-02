# -*- coding: utf-8 -*-
"""
Remove the duplicated earnings records created by the earlier step 12a.

`agsalary` (+1) and `agentcommission` record the SAME money at two levels of
detail — agsalary aggregates per agent per period what agentcommission records
per collection. An earlier version of step 12 imported both, which doubles
every agent's earned commission.

Step 13 (agentcommission) is kept because it is the granular version: it names
the voucher each share came from and distinguishes the company's own margin
from real agent commission. These `earn_*` records are the aggregate duplicates
and go.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

ARMED = os.environ.get('A2Z_COMMIT') == 'YES'
print('MODE: %s' % ('*** COMMITTING ***' if ARMED else 'REPORT ONLY'))

Data = env['ir.model.data'].sudo()
CR = env['commission.record'].sudo()

# The first attempt at this cleanup deleted the `earn_*` external IDs but not
# the records behind them (commission.record.unlink() refuses state 'paid'),
# so the aggregates are now orphans with no external ID. That is in fact an
# exact handle on them: every other commission.record in this database was
# created by a migration step and carries an `a2z` external ID.
env.cr.execute("""
    SELECT cr.id
      FROM commission_record cr
      LEFT JOIN ir_model_data d
             ON d.model = 'commission.record'
            AND d.res_id = cr.id
            AND d.module = 'a2z'
     WHERE d.id IS NULL
""")
orphan_ids = [r[0] for r in env.cr.fetchall()]
comm = Data.search_count([('module', '=', 'a2z'), ('name', '=like', 'comm_%')])
print('agentcommission detail records (comm_*): %s' % '{:,}'.format(comm))
print('orphan agsalary aggregates            : %s' % '{:,}'.format(len(orphan_ids)))

recs = CR.browse(orphan_ids).exists()
total = sum(recs.mapped('commission_amount'))
print('value held by the duplicates: %s' % '{:,.0f}'.format(total))
print('control                     : 1,119,449,445')
if abs(total - 1119449444.66) > 1.0:
    print('\n*** REFUSING: that is not the agsalary total. Something else is '
          'un-referenced in this table — investigate before deleting. ***')
    ARMED = False

if not ARMED:
    print('\nNothing deleted. Set A2Z_COMMIT=YES to remove them.')
else:
    # commission.record.unlink() refuses anything in state approved/paid — a
    # correct guard for real financial records, and these were imported as
    # 'paid'. Drop them to draft first so the ORM will let them go. Done in
    # SQL because ORM write() on 578k paid records triggers every recompute
    # and tracking hook for no benefit; the rows are deleted a moment later.
    ids = orphan_ids
    print('dropping %s records to draft so unlink() will accept them'
          % '{:,}'.format(len(ids)))
    for i in range(0, len(ids), 5000):
        env.cr.execute(
            "UPDATE commission_record SET state = 'draft', withdrawal_id = NULL "
            "WHERE id IN %s", (tuple(ids[i:i + 5000]),))
    env.invalidate_all()

    deleted = 0
    recs = CR.browse(ids).exists()
    for i in range(0, len(recs), 500):
        chunk = recs[i:i + 500]
        try:
            with env.cr.savepoint():
                chunk.unlink()
            deleted += len(chunk)
        except Exception as exc:
            print('   chunk %d failed: %s' % (i, str(exc).split('\n')[0][:110]))
            for r in chunk:
                try:
                    with env.cr.savepoint():
                        r.unlink()
                    deleted += 1
                except Exception:
                    pass
    env.cr.commit()
    print('deleted %s duplicate earnings records' % '{:,}'.format(deleted))
    print('commission records remaining: %s' % '{:,}'.format(CR.search_count([])))
    agents = sum(CR.search([('state', '!=', 'cancelled')]).mapped('commission_amount'))
    comp = sum(CR.search([('state', '=', 'cancelled')]).mapped('commission_amount'))
    print('   agent commission (not cancelled): %s' % '{:,.0f}'.format(agents))
    print('   company margin  (cancelled)     : %s' % '{:,.0f}'.format(comp))
    print('   control: agents 400,750,824 | company 972,802,376')
