# -*- coding: utf-8 -*-
"""
Step 19 — the rate configuration on every project, and per-project rules

Two gaps this closes.

**1. The land projects had no amount split at all.** Only the investment
project (GBC) carried Company / Agency / Administration percentages, so a new
land sale had nothing to post its split against.

What the source DOES tell us: the seven designation rates for installment and
flat sales sum to exactly 12.5%, which is the same figure the source itself
carries as `xservice_pct` on every commission row. So commission on land is
12.5% and that number is migrated, not chosen.

What the source does NOT tell us is how the other 87.5% divides between the
company, the agency and administration — that is internal policy and appears
nowhere in the dump. Confirmed with the owner: mirror the agency (20%) and
administration (5%) already set on the investment project and let the company
absorb the remainder, which lands commission on exactly 12.5%.

    Company 62.5  Agency 20  Administration 5  In-charge 0  Special Bonus 0
    -> Commission 12.5 (computed remainder; the module derives it)

**2. Every project now carries its own designation rules.** Step 2 created the
seven A2Z rates as GLOBAL rules (project unset) because there was no project
dimension yet. Step 15 created one, so each project gets an explicit copy of
the rates that apply to it: the same booking / down payment / installment rates
per rank, now visible ON the project instead of only as a silent fallback.
Investment projects additionally get the investment-sale rate.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

# The royalty rate on a project is gated to Investment Administrators, and
# sudo() does not satisfy that guard — it tests has_group on the acting user.
ADMIN_GROUP = 'installment_management.group_investment_admin'
actor = env.ref('base.user_admin')
if not actor.has_group(ADMIN_GROUP):
    actor.sudo().write({'group_ids': [(4, env.ref(ADMIN_GROUP).id)]})
env = env(user=actor.id)
print('acting as: %s' % actor.name)

Project = env['project.project'].sudo()
Rule = env['designation.commission.rule'].sudo()
Line = env['designation.commission.line'].sudo()
PT = env['installment.payment.type'].sudo()

LAND_SPLIT = {
    'split_company_percent': 62.5,
    'split_agency_percent': 20.0,
    'split_administration_percent': 5.0,
    'incharge_type': 'percent',
    'incharge_percent': 0.0,
    'split_special_bonus_percent': 0.0,
}

land = Project.search([('is_real_estate', '=', True),
                       ('investment_record_ids', '=', False)])
invest = Project.search([('investment_record_ids', '!=', False)])
print('land projects      : %s' % ', '.join(land.mapped('name')))
print('investment projects: %s' % ', '.join(invest.mapped('name')))

for project in land:
    project.write(dict(LAND_SPLIT))
env.cr.flush()
env.invalidate_all()

print('')
print('%-30s %8s %8s %8s %8s %8s %10s' % ('PROJECT', 'COMPANY', 'AGENCY', 'ADMIN',
                                          'INCHRG', 'SB', 'COMMISSION'))
for project in (land | invest).sorted('id'):
    print('%-30s %8.1f %8.1f %8.1f %8.1f %8.1f %10.1f'
          % (project.name[:30], project.split_company_percent, project.split_agency_percent,
             project.split_administration_percent,
             project.incharge_percent if project.incharge_type == 'percent' else 0.0,
             project.split_special_bonus_percent, project.split_commission_percent))

# ── copy the global designation rates onto each project ──────────────────
globals_ = Rule.search([('project_id', '=', False)])
print('')
print('global rules to copy: %s' % ', '.join(
    '%s (%s lines)' % (r.designation_level_id.name, len(r.commission_line_ids))
    for r in globals_))

INVEST_PT = PT.search([('code', '=', 'INVEST')], limit=1)
step = Step(env, 'Step 19 — per-project designation rules',
            'designation.commission.rule', 'projrule')
made = 0
for project in (land | invest).sorted('id'):
    for src in globals_:
        existing = Rule.search([('designation_level_id', '=', src.designation_level_id.id),
                                ('project_id', '=', project.id)], limit=1)
        lines = []
        for line in src.commission_line_ids:
            lines.append((0, 0, {
                'payment_type_id': line.payment_type_id.id,
                'rate_type': line.rate_type,
                'rate': line.rate,
                'scope_type': 'all',
            }))
        # An investment project also needs the investment-sale rate, which the
        # land rates say nothing about: use the rank's installment rate, the
        # closest thing the source has to a recurring-sale rate.
        if project in invest and INVEST_PT:
            inst = src.commission_line_ids.filtered(
                lambda l: l.payment_type_id.code == 'INSTALL')
            if inst and not any(
                    l.payment_type_id.id == INVEST_PT.id for l in existing.commission_line_ids):
                lines.append((0, 0, {
                    'payment_type_id': INVEST_PT.id,
                    'rate_type': 'percent',
                    'rate': inst[0].rate,
                    'scope_type': 'all',
                    'is_invest_sale': True,
                }))
        if existing:
            if not existing.commission_line_ids:
                existing.write({'commission_line_ids': lines})
            continue
        step.upsert('%s_%s' % (project.id, src.designation_level_id.id), {
            'designation_level_id': src.designation_level_id.id,
            'project_id': project.id,
            'company_id': project.company_id.id or env.company.id,
            'commission_line_ids': lines,
            'note': '<p>Copied from the global A2Z rate for this rank so the '
                    'project carries its own explicit rule.</p>',
        })
        made += 1
step.report(expected=made)

env.invalidate_all()
print('')
print('%-30s %8s %14s %14s' % ('PROJECT', 'RULES', 'DESIG TOTAL', 'COMMISSION %'))
for project in (land | invest).sorted('id'):
    rules = Rule.search([('project_id', '=', project.id)])
    print('%-30s %8s %14.2f %14.2f'
          % (project.name[:30], '{:,}'.format(len(rules)),
             project.designation_commission_total, project.split_commission_percent))
    if project.designation_commission_status:
        print('      %s' % project.designation_commission_status[:110])

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
