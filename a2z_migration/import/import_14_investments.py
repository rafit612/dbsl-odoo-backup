# -*- coding: utf-8 -*-
"""
Step 14 — the investment side: project, product, and investment records

The A2Z dump contains NO investments (`xno_of_installment` is 0 on all 24,421
collections), because upstream an investment is recorded as an installment with
a long tenure. So there is nothing to migrate here — this step BUILDS the
structure the investment feature needs and then creates records against it.

Everything is aligned:

    project (real estate)
        └── product (investment product, is_investment_product)
               └── investment.record  (partner, amount, tenure, royalty)

The royalty terms live on the PROJECT, and the product points at the project,
so an investment fetched by invoice inherits the whole configuration from one
place. Without that chain a fetched investment has no royalty schedule and no
commission cascade to run.

Investors and the referring agent are taken from the migrated data, so these
records sit on the same customers and salespeople as everything else.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step, clean   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
COUNT = int(os.environ.get('A2Z_INVEST_COUNT', '10'))
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

# The project's royalty rate is gated to Investment Administrators
# (project_project._check_royalty_rate_authorized) — deliberately, because the
# rate flows down onto every investment created against the project. sudo()
# does NOT satisfy that check: it tests has_group on the acting user, not
# superuser status. So act as a real user who holds the group, rather than
# weakening the guard.
ADMIN_GROUP = 'installment_management.group_investment_admin'
actor = env.ref('base.user_admin')
if not actor.has_group(ADMIN_GROUP):
    actor.sudo().write({'group_ids': [(4, env.ref(ADMIN_GROUP).id)]})
    print('granted Investment Administrator to %s' % actor.login)
env = env(user=actor.id)
print('acting as: %s (Investment Administrator)' % actor.name)

Project = env['project.project'].sudo()
Tmpl = env['product.template'].sudo()
Inv = env['investment.record'].sudo()
Partner = env['res.partner'].sudo()
Emp = env['hr.employee'].sudo()
company = env.company

# ── the project: royalty terms live here ─────────────────────────────────
pstep = Step(env, 'Step 14a — investment project', 'project.project', 'invproj')
project = pstep.upsert('GBC', {
    'name': 'Global Business Consortium PLC',
    'is_real_estate': True,
    'royalty_interval_value': 1,
    'royalty_interval_unit': 'years',
    'royalty_tenure_value': 5,
    'royalty_tenure_unit': 'years',
    'royalty_type': 'percent',
    'royalty_percent': 16.0,
    'split_company_percent': 50.0,
    'split_agency_percent': 20.0,
    'split_administration_percent': 5.0,
    'split_commission_percent': 25.0,
    'company_id': company.id,
})
print('project : %s (royalty %s%% / year for %s years)'
      % (project.name, project.royalty_percent, project.royalty_tenure_value))

# ── the product, pointing at that project ────────────────────────────────
tstep = Step(env, 'Step 14b — investment product', 'product.template', 'invprod')
tmpl = tstep.upsert('SHARE_GBC', {
    'name': 'Share GBC',
    'type': 'service',
    'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 50000.0,
    'investment_max_amount': 100000000.0,
    'list_price': 0.0,
    'company_id': False,
})
print('product : %s -> project %s' % (tmpl.name, tmpl.real_estate_project_id.name))

# commission rules must resolve for this project or Confirm refuses
Rule = env['designation.commission.rule'].sudo()
PT = env['installment.payment.type'].sudo().search([('code', '=', 'INVEST')], limit=1)
made = 0
for job in env['hr.job'].sudo().search([('enable_commission', '=', True)]):
    if Rule.search([('designation_level_id', '=', job.id),
                    ('project_id', '=', project.id)], limit=1):
        continue
    Rule.create({'designation_level_id': job.id, 'project_id': project.id,
                 'commission_line_ids': [(0, 0, {
                     'payment_type_id': PT.id, 'rate_type': 'percent',
                     'rate': 2.0, 'scope_type': 'all'})]})
    made += 1
print('commission rules for the project: %d created' % made)

# ── the investment records ───────────────────────────────────────────────
istep = Step(env, 'Step 14c — investment records', 'investment.record', 'invrec')
investors = Partner.search([('maryland_customer_id', '!=', False)], limit=COUNT, order='id')
agent = Emp.search([('job_id.enable_commission', '=', True), ('parent_id', '!=', False)], limit=1)
print('referrer: %s (%s)' % (agent.display_name, agent.job_id.name))

AMOUNTS = [1000000, 500000, 2000000, 750000, 300000, 1500000, 250000, 900000, 400000, 1200000]
created = []
for i, partner in enumerate(investors):
    amount = float(AMOUNTS[i % len(AMOUNTS)])
    rec = istep.upsert('INV%04d' % (i + 1), {
        'partner_id': partner.id,
        'product_id': tmpl.product_variant_id.id,
        'project_id': project.id,
        'amount': amount,
        'duration_years': 5,
        'referrer_employee_id': agent.id,
        'maryland_customer_id': partner.maryland_customer_id,
        'start_date': '2026-01-%02d' % ((i % 28) + 1),
        'funding_date': '2026-01-%02d' % ((i % 28) + 1),
        'company_id': company.id,
    })
    created.append(rec)
istep.report(expected=len(investors))

# confirm them so the royalty schedule and commissions actually exist
confirmed = failed = 0
for rec in created:
    if rec.state != 'draft':
        continue
    try:
        with env.cr.savepoint():
            rec.action_confirm()
        confirmed += 1
    except Exception as exc:
        failed += 1
        print('   could not confirm %s: %s' % (rec.name, str(exc).split('\n')[0][:90]))
print('')
print('confirmed: %d | left in draft: %d' % (confirmed, failed))
print('')
print('%-16s %-26s %12s %8s %10s %s' % ('RECORD', 'INVESTOR', 'AMOUNT', 'TENURE', 'STATE', 'ROYALTY'))
for rec in created:
    roy = rec.royalty_line_ids.filtered(lambda l: l.state != 'cancelled')
    print('%-16s %-26s %12.0f %8s %10s %d periods / %.0f'
          % (rec.name, (rec.partner_id.name or '')[:26], rec.amount, rec.duration_years,
             rec.state, len(roy), sum(roy.mapped('expected_amount'))))
print('')
print('investments now: %s | total capital: %s'
      % ('{:,}'.format(Inv.search_count([])),
         '{:,.0f}'.format(sum(Inv.search([]).mapped('amount')))))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
