# -*- coding: utf-8 -*-
"""
Step 92 — schedule rows step 08 did not import

Step 08 links a schedule row to a plan through the CUSTOMER, using a map built
from `salesdt`. If a plan is created after that map is built — which happens on
a re-run, where step 07 adds a sale that a previous step 08 never saw — the
rows for that customer land in "no plan match" and are never retried. Nobody
notices, because the plan still shows a schedule: Odoo generated one of its own
when the plan was created.

That is the worst shape a migration gap can take. `INS00079` carried 12
Odoo-invented lines of BDT 437,500 starting 2026-09-20, while the mother
software's real schedule is 144 lines of BDT 36,111.11 running 2024-04-20 to
2036-03-20. A schedule that looks plausible and is not the customer's is worse
than a missing one.

This step is the sweep step 08 lacks. It reads `installmentmst` again, keeps
only rows whose external ID does not already exist, and imports them. On any
plan it touches it first removes Odoo-generated lines — rows with no `a2z`
external ID — but only when they carry no money, because a generated line that
has been paid against is a real event and is not this step's to delete.

Idempotent: a second run finds every key present and does nothing.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import load, clean, as_float, as_date  # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
BAD_PLAN = 'INS-002278'          # 50,000 lines to year 6191 — excluded as in step 08
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True))

Plan = env['installment.plan'].sudo()
Sched = env['installment.schedule'].sudo()
IMD = env['ir.model.data'].sudo()

# plan by customer, exactly as step 08 builds it — but from the plans that
# exist NOW, which is the whole point of running this afterwards.
plan_by_key = {}
for d in IMD.search([('module', '=', 'a2z'), ('model', '=', 'installment.plan'),
                     ('name', '=like', 'sale_%')]):
    plan_by_key[d.name[5:]] = d.res_id
plan_by_customer = {}
for row in load('salesdt'):
    cus, sale_key = clean(row.get('xcus')), clean(row.get('salesdtsl'))
    pid = plan_by_key.get(sale_key)
    if cus and pid:
        plan_by_customer.setdefault(cus, pid)
print('plans reachable by customer: %s' % '{:,}'.format(len(plan_by_customer)))

existing = set(IMD.search([('module', '=', 'a2z'),
                           ('model', '=', 'installment.schedule')]).mapped('name'))
print('schedule rows already imported: %s' % '{:,}'.format(len(existing)))

missing = []
skipped_bad = no_plan = 0
for row in load('installmentmst'):
    if clean(row.get('xinsnum')) == BAD_PLAN:
        skipped_bad += 1
        continue
    key = 'sched_%s' % clean(row.get('xsl'))
    if key in existing:
        continue
    plan_id = plan_by_customer.get(clean(row.get('xcus')))
    if not plan_id:
        no_plan += 1
        continue
    seq = clean(row.get('xinssl')) or '0'
    missing.append((key, plan_id, {
        'plan_id': plan_id,
        'installment_number': int(seq) if seq.isdigit() else 0,
        'due_date': as_date(row.get('xdate')) or False,
        'amount': as_float(row.get('xamount')),
        'state': 'pending',
    }))

print('rows still missing        : %s' % '{:,}'.format(len(missing)))
print('   skipped, corrupt plan  : %s' % '{:,}'.format(skipped_bad))
print('   no sale in the source  : %s' % '{:,}'.format(no_plan))

if not missing:
    print('nothing to do')
else:
    plans = sorted({pid for _, pid, _ in missing})
    print('plans affected            : %s' % ', '.join(
        Plan.browse(plans).mapped('name')))

    # Odoo's own invented lines go first, and only if untouched by money.
    invented = Sched.search([('plan_id', 'in', plans)]).filtered(
        lambda s: not IMD.search_count([
            ('module', '=', 'a2z'), ('model', '=', 'installment.schedule'),
            ('res_id', '=', s.id)]))
    keep = invented.filtered(lambda s: (s.paid_amount or 0) > 0)
    drop = invented - keep
    print('Odoo-generated lines found: %s (removing %s, keeping %s that hold money)'
          % (len(invented), len(drop), len(keep)))
    if drop:
        drop.unlink()

    created = 0
    for i in range(0, len(missing), 500):
        chunk = missing[i:i + 500]
        records = Sched.create([vals for _, _, vals in chunk])
        IMD.create([{'module': 'a2z', 'name': key,
                     'model': 'installment.schedule', 'res_id': rec.id}
                    for (key, _, _), rec in zip(chunk, records)])
        created += len(records)
    print('schedule rows created     : %s' % '{:,}'.format(created))

    for plan in Plan.browse(plans):
        lines = Sched.search([('plan_id', '=', plan.id)])
        print('   %-12s %s lines, %s' % (
            plan.name, len(lines),
            '{:,.0f}'.format(sum(lines.mapped('amount')))))

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
