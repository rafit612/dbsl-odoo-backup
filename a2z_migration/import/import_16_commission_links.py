# -*- coding: utf-8 -*-
"""
Step 16 — connect every commission record to the sale, plan and project

Step 13 loaded the money but not the relations, so a commission record could be
read per agent and nowhere else: not from the plan it was earned on, not from
the project, not from the customer. That is the difference between a number and
a traceable record, and it is what the owner asked for.

The link the source actually supports:

    agentcommission.xnum       -> the CUSTOMER code (CUS000001)
    customer                   -> installment.plan   (2,812 plans / 2,817 customers)
    plan                       -> project.project    (step 15)

`xsaleid` is NOT usable as the plan key: it mixes sales-invoice numbers
(`SINV639-000001`) with collection vouchers (`INSV-…`, `CLRC…`), and only
about 62% of them resolve against `installmentcoll.xvoucher` at all.
`xnum` is populated on every row and resolves cleanly, so that is the link.

Schedule-level linking is deliberately NOT attempted. Step 9 applied each
customer's money oldest-due-first because the source has no voucher-to-
installment map, so any commission-to-schedule-line link would be invented
rather than migrated.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import load, clean   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

CR = env['commission.record'].sudo()
Plan = env['installment.plan'].sudo()
Data = env['ir.model.data'].sudo()

# ── customer code -> plan, project ───────────────────────────────────────
env.cr.execute("""
    SELECT upper(p.maryland_customer_id), min(pl.id), min(pl.project_id)
      FROM installment_plan pl
      JOIN res_partner p ON p.id = pl.partner_id
     WHERE p.maryland_customer_id IS NOT NULL
     GROUP BY 1
""")
plan_of = {code: (plan_id, project_id) for code, plan_id, project_id in env.cr.fetchall()}
print('customers with a plan: %s' % '{:,}'.format(len(plan_of)))

env.cr.execute("""
    SELECT count(*) FROM (
        SELECT partner_id FROM installment_plan GROUP BY 1 HAVING count(*) > 1
    ) x
""")
print('customers holding more than one plan: %s' % '{:,}'.format(env.cr.fetchone()[0]))

# ── commission external id -> record id ──────────────────────────────────
env.cr.execute("""
    SELECT substring(name from 6), res_id
      FROM ir_model_data
     WHERE module = 'a2z' AND model = 'commission.record' AND name LIKE 'comm_%'
""")
rec_of = dict(env.cr.fetchall())
print('commission records addressable: %s' % '{:,}'.format(len(rec_of)))

# ── group the records by the plan they belong to ─────────────────────────
by_plan = defaultdict(list)
missing_customer = unknown_customer = 0
for row in load('agentcommission'):
    rec_id = rec_of.get(clean(row.get('xsl')))
    if not rec_id:
        continue
    code = clean(row.get('xnum')).upper()
    if not code:
        missing_customer += 1
        continue
    found = plan_of.get(code) or plan_of.get(code.replace('-', '_'))
    if not found:
        unknown_customer += 1
        continue
    by_plan[found].append(rec_id)

linkable = sum(len(v) for v in by_plan.values())
print('')
print('records to link            : %s' % '{:,}'.format(linkable))
print('   no customer on the row  : %s' % '{:,}'.format(missing_customer))
print('   customer has no plan    : %s' % '{:,}'.format(unknown_customer))
print('plans receiving commission : %s' % '{:,}'.format(len(by_plan)))

# ORM write() is the wrong tool at this volume: 570,480 records, each write
# cascading a recompute, ran for 40 minutes without finishing. The link is two
# plain many2one columns, so it goes in as SQL — and then the ONE stored
# computed field that depends on it, `partner_id`
# (@api.depends('installment_plan_id.partner_id', ...)), is recomputed in a
# single pass instead of 2,800 cascades. Nothing else in commission.record
# depends on installment_plan_id or project_id; that was checked field by
# field, not assumed.
done = 0
for (plan_id, project_id), ids in by_plan.items():
    for i in range(0, len(ids), 5000):
        env.cr.execute(
            "UPDATE commission_record SET installment_plan_id = %s, project_id = %s "
            "WHERE id IN %s",
            (plan_id, project_id or None, tuple(ids[i:i + 5000])))
    done += len(ids)
print('rows updated: %s' % '{:,}'.format(done))

env.invalidate_all()
all_ids = [i for ids in by_plan.values() for i in ids]
print('recomputing partner_id on %s records...' % '{:,}'.format(len(all_ids)))
for i in range(0, len(all_ids), 20000):
    recs = CR.browse(all_ids[i:i + 20000])
    env.add_to_compute(CR._fields['partner_id'], recs)
    env.flush_all()
    env.invalidate_all()
print('partner_id recomputed')

env.invalidate_all()
print('')
print('%-38s %14s' % ('AFTER', 'COUNT'))
for label, domain in (
        ('linked to an installment plan', [('installment_plan_id', '!=', False)]),
        ('linked to a project', [('project_id', '!=', False)]),
        ('linked to an investment', [('investment_record_id', '!=', False)]),
        ('still unlinked', [('installment_plan_id', '=', False),
                            ('investment_record_id', '=', False)])):
    print('%-38s %14s' % (label, '{:,}'.format(CR.search_count(domain))))

print('')
print('spot check — the same money read from the plan side:')
sample = CR.search([('installment_plan_id', '!=', False)], limit=1)
if sample:
    plan = sample.installment_plan_id
    rows = CR.search([('installment_plan_id', '=', plan.id)])
    print('   %s / %s' % (plan.name, plan.partner_id.name))
    print('   project: %s' % (plan.project_id.name or '(none)'))
    print('   %s commission records, %s total, %s to agents'
          % ('{:,}'.format(len(rows)),
             '{:,.0f}'.format(sum(rows.mapped('commission_amount'))),
             '{:,.0f}'.format(sum(rows.filtered(lambda r: r.state != 'cancelled')
                                  .mapped('commission_amount')))))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
