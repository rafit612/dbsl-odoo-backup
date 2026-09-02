# -*- coding: utf-8 -*-
"""
Step 15 — the project dimension for the land inventory

`salesdt.xproj` is unusable (checked: it is null or a single repeated value),
and `seitem` has no site or project column at all — the only geography in the
source is block and sector, which the import already put on each product as
`re_block_sector`. So the project dimension has to be DERIVED, and sector is
the only level that behaves like a project: 2,777 of the 2,791 plots are in
Sector 1, split across blocks A-D, with 14 strays in Sectors A and B.

    sector  ->  project.project        (the site being sold)
    block   ->  stays on the product   (re_block_sector, already imported)
    flats   ->  their own project      (apartments, not plotted land)

Names are derived from the data and are meant to be renamed by the owner —
the source simply does not say what these sites are called.

The link is made the way the module itself makes it: set
`product_template.real_estate_project_id`, which
`installment.plan._onchange_product_lines_set_project` reads to fill
`plan.project_id`. Doing it through the product rather than writing plans
directly means a plan sold tomorrow is classified the same way as the history.

Commission is unaffected: the 7 migrated designation rules are global
(`project_id` unset), and `designation.commission.rule.find_rule` falls back to
the global rule whenever a project has none of its own.
"""
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Tmpl = env['product.template'].sudo()
Plan = env['installment.plan'].sudo()
company = env.company

products = Tmpl.search(['|', ('default_code', '=like', 'PN-%'),
                        ('default_code', '=like', 'FN-%')])
print('installment products: %s' % '{:,}'.format(len(products)))


def sector_of(tmpl):
    """'Block-D / Sector-1' -> 'Sector-1'. Flats carry no block/sector."""
    if (tmpl.default_code or '').startswith('FN-'):
        return 'FLATS'
    text = tmpl.re_block_sector or ''
    found = re.search(r'Sector[\s#-]*([A-Za-z0-9]+)', text)
    return ('Sector-%s' % found.group(1)) if found else 'UNSECTORED'


groups = defaultdict(list)
for tmpl in products:
    groups[sector_of(tmpl)].append(tmpl.id)
print('groups found:')
for key in sorted(groups):
    print('   %-12s %s products' % (key, '{:,}'.format(len(groups[key]))))

NAMES = {
    'FLATS': 'A2Z Apartments (Flats)',
    'UNSECTORED': 'A2Z Land — Unsectored',
}
step = Step(env, 'Step 15 — projects derived from sector', 'project.project', 'landproj')
project_of = {}
for key in sorted(groups):
    project_of[key] = step.upsert(key, {
        'name': NAMES.get(key, 'A2Z Land — %s' % key),
        'is_real_estate': True,
        'company_id': company.id,
    })
step.report(expected=len(groups))

for key, ids in groups.items():
    Tmpl.browse(ids).write({'real_estate_project_id': project_of[key].id})

# Backfill the plans through the module's own product -> project resolution,
# so nothing here second-guesses how a plan picks its project.
plans = Plan.search([('project_id', '=', False)])
print('')
print('plans with no project: %s' % '{:,}'.format(len(plans)))
done = 0
for i in range(0, len(plans), 500):
    chunk = plans[i:i + 500]
    chunk._onchange_product_lines_set_project()
    done += len(chunk.filtered('project_id'))
    env.cr.flush()
print('plans now classified : %s' % '{:,}'.format(done))

print('')
print('%-26s %10s %10s %16s' % ('PROJECT', 'PRODUCTS', 'PLANS', 'CONTRACT VALUE'))
for key in sorted(groups):
    proj = project_of[key]
    proj.invalidate_recordset()
    plan_ids = Plan.search([('project_id', '=', proj.id)])
    print('%-26s %10s %10s %16s'
          % (proj.name[:26], '{:,}'.format(len(groups[key])),
             '{:,}'.format(len(plan_ids)),
             '{:,.0f}'.format(sum(plan_ids.mapped('total_amount')))))
left = Plan.search_count([('project_id', '=', False)])
print('')
print('plans still without a project: %s' % '{:,}'.format(left))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
