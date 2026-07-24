# Functional test: Special Bonus (SB) — nearest-per-designation dedup +
# skipped-upline SB pool, distribution, unused->company, royalty-driven
# approval (v19.0.2.1.0). Run on the scratch DB via odoo shell; rolls back.
env = env  # noqa
from datetime import date, timedelta
from odoo.exceptions import UserError, ValidationError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

ICP = env['ir.config_parameter'].sudo()
liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
expense = env['account.account'].search([('account_type', '=', 'expense')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
ICP.set_param('installment_management.royalty_expense_account_id', expense.id)
ICP.set_param('installment_management.commission_deduction_percent', '12.5')
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]

invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)

# ── Hierarchy with a DUPLICATE designation (two Marketers) ──
job_mkt = env['hr.job'].create({'name': 'SB Marketer'})
job_dir = env['hr.job'].create({'name': 'SB Director'})
director = env['hr.employee'].create({'name': 'SB Dir', 'job_id': job_dir.id, 'enable_commission': True})
upline_mkt = env['hr.employee'].create({
    'name': 'SB Upline Marketer', 'job_id': job_mkt.id, 'enable_commission': True,
    'parent_id': director.id})
referrer = env['hr.employee'].create({
    'name': 'SB Referrer Marketer', 'job_id': job_mkt.id, 'enable_commission': True,
    'parent_id': upline_mkt.id})
partner = env['res.partner'].create({'name': 'SB Investor'})

project = env['project.project'].create({
    'name': 'SB Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
# Rules must exist before the project's Commission % is validated against them.
env['designation.commission.rule'].create({
    'designation_level_id': job_mkt.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                    'rate_type': 'percent', 'rate': 3.0, 'next_rate': 1.0})]})
env['designation.commission.rule'].create({
    'designation_level_id': job_dir.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                    'rate_type': 'percent', 'rate': 2.0, 'next_rate': 1.0})]})
# This project has no SB/In-charge configured — Commission is a computed
# field (100 - Company - Agency - In-charge - SB), auto-recomputes to 5 here.
project.write({
    'split_company_percent': 90.0, 'split_agency_percent': 5.0,
})
assert project.split_commission_percent == 5.0, project.split_commission_percent
tmpl = env['product.template'].create({
    'name': 'SB Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})

# SB percent is entered ON THE INVESTMENT at sale (not from product/project).
inv = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': referrer.id,
    'sb_percent': 1.0, 'sb_renewal_percent': 1.0,
})

# ── 1. Eligibility in draft ──
elig = inv._get_sb_eligible_employee_ids()
assert elig == {upline_mkt.id}, elig
ok('draft: only the skipped duplicate Marketer (upline) is SB-eligible')

assert inv.sb_rate_preview == 1.0 and inv.sb_pool_preview == 1000.0
assert upline_mkt in inv.sb_eligible_preview_ids
ok('SB entered on the sale: rate 1%%, pool 1000, eligible list shows the skipped upline')

# ── 2. SB line validation ──
guard = False
try:
    with env.cr.savepoint():
        env['investment.sb.line'].create({
            'record_id': inv.id, 'employee_id': referrer.id, 'share_percent': 50.0})
except (ValidationError, UserError):
    guard = True
env.invalidate_all()
assert guard
ok('SB line REJECTS a normal-commission recipient (the referrer)')

sbl = env['investment.sb.line'].create({
    'record_id': inv.id, 'employee_id': upline_mkt.id, 'share_percent': 60.0})
ok('SB line accepts an eligible skipped upline (60%% share)')

guard = False
try:
    with env.cr.savepoint():
        sbl.share_percent = 120.0
except (ValidationError, UserError):
    guard = True
env.invalidate_all()
assert guard
ok('SB share above 100 is blocked')

# ── 3. Confirm: dedup + freeze candidate + SB distribution ──
inv.action_confirm()
Comm = env['commission.record']
normal = Comm.search([('investment_record_id', '=', inv.id), ('stream_type', '=', 'invest_sale')])
assert len(normal) == 2, normal.mapped('employee_id.name')
assert upline_mkt not in normal.mapped('employee_id')
assert referrer in normal.mapped('employee_id') and director in normal.mapped('employee_id')
ok('confirm dedup: duplicate Marketer upline SKIPPED from normal commission (only nearest paid)')

assert inv.sb_candidate_ids.employee_id == upline_mkt
assert inv.sb_candidate_ids.blocker_employee_id == referrer
ok('skipped upline frozen as SB candidate, blocker = the nearer Marketer (referrer)')

sb1 = Comm.search([('investment_record_id', '=', inv.id),
                   ('stream_type', '=', 'special_bonus'), ('renewal_line_id', '=', False)])
assert len(sb1) == 1 and sb1.employee_id == upline_mkt
assert sb1.commission_amount == 600.0, sb1.commission_amount
assert sb1.state == 'pending'
ok('year-1 SB commission = 600 (60%% of the 1000 pool), Pending until royalty paid')

assert sb1.deduction_percent == 12.5 and round(sb1.net_amount, 2) == 525.0
ok('company deduction (12.5%%) applies to SB: net 525 of 600 gross')

# ── 4. Renewal SB frozen + distributed ──
ren2 = inv.renewal_line_ids.filtered(lambda l: l.year_number == 2)
assert ren2.sb_rate == 1.0 and ren2.sb_pool_base == 100000.0
sb2 = Comm.search([('renewal_line_id', '=', ren2.id), ('stream_type', '=', 'special_bonus')])
assert len(sb2) == 1 and sb2.commission_amount == 600.0
ok('renewal year-2 SB frozen (1%%/100000) + distributed (600), Pending')

# ── 5. Funding: undistributed SB -> company ──
inv.action_register_funding()
sb_adj = env['investment.amount.split'].search([
    ('investment_record_id', '=', inv.id), ('split_type', '=', 'sb_adjustment')])
by_year = {s.year_number: s.company_amount for s in sb_adj}
assert by_year.get(1) == 400.0 and by_year.get(2) == 400.0, by_year
ok('funding: undistributed SB (400/year = 40%% of pool) recorded as company adjustment splits')

initial = env['investment.amount.split'].search([
    ('investment_record_id', '=', inv.id), ('split_type', '=', 'initial')])
assert initial.special_bonus_percent == 1.0 and initial.special_bonus_amount == 1000.0
assert initial.company_percent == 89.0 and initial.company_amount == 89000.0
ok('SB is carved from company: initial split company 90%%->89%% (89000), SB 1%% (1000)')

# ── 6. Royalty-driven approval ──
guard = False
try:
    with env.cr.savepoint():
        sb1.action_approve()
except ValidationError:
    guard = True
env.invalidate_all()
assert guard
ok('SB year-1 manual approval blocked until year-1 royalty posted')

roy1 = inv.royalty_line_ids.filtered(lambda l: l.year_number == 1).sorted('due_date')[:1]
roy1.write({'due_date': date.today() - timedelta(days=1)})
roy1.action_create_withdrawal_payment()
sb1.invalidate_recordset()
assert sb1.state == 'approved'
assert sb1.royalty_line_id == roy1
ok('year-1 royalty posted -> year-1 SB approved automatically + linked to the royalty line')

sb2.invalidate_recordset()
assert sb2.state == 'pending'
ok('year-2 SB stays Pending (its own royalty year not paid yet)')

roy2 = inv.royalty_line_ids.filtered(lambda l: l.year_number == 2).sorted('due_date')[:1]
roy2.write({'due_date': date.today() - timedelta(days=1)})
roy2.action_create_withdrawal_payment()
sb2.invalidate_recordset()
assert sb2.state == 'approved'
ok('year-2 royalty posted -> year-2 SB approved automatically')

# ── 7. SB config on project/product: pre-fill + Commission auto-fill + company absorption ──
job_cfg = env['hr.job'].create({'name': 'SB Cfg Marketer'})
seller_cfg = env['hr.employee'].create({
    'name': 'SB Cfg Seller', 'job_id': job_cfg.id, 'enable_commission': True})
project_cfg = env['project.project'].create({
    'name': 'SB Cfg Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 1, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
env['designation.commission.rule'].create({
    'designation_level_id': job_cfg.id, 'project_id': project_cfg.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                    'rate_type': 'percent', 'rate': 12.0})]})
# Commission % is a real computed field (v19.0.2.1.4) — it recomputes from a
# plain ORM write() with NO onchange/UI round-trip needed. This is the fix for
# the bug where a readonly onchange-only value looked right on the form but
# silently failed to persist on save.
project_cfg.write({
    'split_company_percent': 81.0, 'split_agency_percent': 6.0,
    'split_special_bonus_percent': 1.0, 'renewal_special_bonus_percent': 1.0,
})
assert project_cfg.split_commission_percent == 12.0, project_cfg.split_commission_percent
ok('project Commission % auto-COMPUTES (not just onchange-suggests) from a plain write(): 100-81-6-0-1=12')

tmpl_cfg = env['product.template'].create({
    'name': 'SB Cfg Share', 'is_investment_product': True,
    'real_estate_project_id': project_cfg.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})

draft_cfg = env['investment.record'].new({'partner_id': partner.id})
draft_cfg.product_id = tmpl_cfg.product_variant_id
draft_cfg._onchange_product_id()
assert draft_cfg.sb_percent == 1.0 and draft_cfg.sb_renewal_percent == 1.0
ok('new investment: SB %% pre-fills from the project default (1%%) on product selection')

inv_cfg = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl_cfg.product_variant_id.id,
    'project_id': project_cfg.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': seller_cfg.id, 'sb_percent': 1.0,
})
percents_cfg, _src = inv_cfg._get_amount_split_percents()
assert percents_cfg['special_bonus'] == 1.0 and percents_cfg['company'] == 81.0
ok('sale SB %% == config default (1%%): company stays at the configured 81%%')

inv_cfg2 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl_cfg.product_variant_id.id,
    'project_id': project_cfg.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': seller_cfg.id, 'sb_percent': 3.0,
})
percents_cfg2, _src2 = inv_cfg2._get_amount_split_percents()
assert percents_cfg2['special_bonus'] == 3.0
assert percents_cfg2['company'] == 79.0, percents_cfg2  # 81 + 1(config) - 3(sale) = 79
total_cfg2 = (percents_cfg2['company'] + percents_cfg2['agency'] + percents_cfg2['commission']
             + percents_cfg2.get('incharge', 0.0) + percents_cfg2['special_bonus'])
assert abs(total_cfg2 - 100.0) < 0.01, total_cfg2
ok('sale SB %% overridden to 3%% (config was 1%%): company absorbs the +2%% difference, split still totals 100')

# ══════════════════ INSTALLMENT PLAN SIDE ══════════════════
partner.write({'phone': '01700000000', 'street': 'SB Street'})
book_pt = env['installment.payment.type'].search([('code', '=', 'BOOK')], limit=1)
# Give the two designations a BOOK rate so the plan produces normal commission.
for job, rate in [(job_mkt, 3.0), (job_dir, 2.0)]:
    rule = env['designation.commission.rule'].search([
        ('designation_level_id', '=', job.id), ('project_id', '=', project.id)], limit=1)
    rule.write({'commission_line_ids': [
        (0, 0, {'payment_type_id': book_pt.id, 'rate_type': 'percent', 'rate': rate})]})

tmpl_plan = env['product.template'].create({
    'name': 'SB Plot', 'is_installment_product': True, 'list_price': 600000.0,
    'real_estate_project_id': project.id,
})
plan = env['installment.plan'].create({
    'partner_id': partner.id, 'employee_id': referrer.id, 'project_id': project.id,
    'installment_months': 12, 'billing_date': 5,
    'product_line_ids': [(0, 0, {'product_id': tmpl_plan.product_variant_id.id,
                                 'quantity': 1, 'price_unit': 600000.0})],
    'sb_percent': 1.0,
})
assert plan._get_plan_sb_eligible_employee_ids() == {upline_mkt.id}
ok('plan draft: only the skipped duplicate Marketer is SB-eligible')

guard = False
try:
    with env.cr.savepoint():
        env['installment.plan.sb.line'].create({
            'plan_id': plan.id, 'employee_id': referrer.id, 'share_percent': 50.0})
except (ValidationError, UserError):
    guard = True
env.invalidate_all()
assert guard
ok('plan SB line REJECTS a normal-commission recipient')

env['installment.plan.sb.line'].create({
    'plan_id': plan.id, 'employee_id': upline_mkt.id, 'share_percent': 60.0})
plan.action_confirm()
assert plan.state == 'confirmed'
assert plan.sb_candidate_ids.employee_id == upline_mkt
ok('plan confirm: dedup freezes the skipped Marketer as SB candidate')

booked = env['mlm.commission.engine'].cascade_for_sale(plan, 'BOOK', 100000.0)
emps = booked.mapped('employee_id')
assert referrer in emps and director in emps and upline_mkt not in emps
ok('plan BOOK cascade: duplicate Marketer upline skipped from normal commission (only nearest paid)')

sb_pay = plan._cascade_sb_for_payment(50000.0)
assert len(sb_pay) == 1 and sb_pay.employee_id == upline_mkt
assert sb_pay.commission_amount == 300.0, sb_pay.commission_amount  # 60% of 1% of 50000
assert sb_pay.stream_type == 'special_bonus' and sb_pay.commission_type == 'sb_bonus'
ok('plan payment 50000: SB pool 500, 60%% = 300 to the skipped upline (undistributed 200 stays with company)')

# ── Plan SB %% pre-fill from project/product default ──
plan_draft = env['installment.plan'].new({'partner_id': partner.id})
plan_draft.product_line_ids = [(0, 0, {'product_id': tmpl_cfg.product_variant_id.id,
                                        'quantity': 1, 'price_unit': 100000.0})]
plan_draft._onchange_product_lines_set_project()
plan_draft._onchange_prefill_sb_percent()
assert plan_draft.sb_percent == 1.0, plan_draft.sb_percent
ok('new plan: SB %% pre-fills from the project default (1%%) when a product is added')

# ── Regression: real-user "Project Alpha" bug (v19.0.2.1.4) ──
# The old onchange-only Commission % looked correct on screen (10.00) but
# silently failed to persist, so the constraint saw only 90% and blocked the
# save. Commission % must be a REAL computed field so a single write() (what
# the form's Save button actually sends) always recomputes it correctly.
job_dir_r = env['hr.job'].create({'name': 'Director Regr'})
job_ad_r = env['hr.job'].create({'name': 'Asst Director Regr'})
job_exec_r = env['hr.job'].create({'name': 'Executive Regr'})
job_mkt_r = env['hr.job'].create({'name': 'Marketer Regr'})
project_alpha = env['project.project'].create({'name': 'Project Alpha Regr', 'is_real_estate': True})
# Scoped to project_alpha (NOT global) — global rules would leak into every
# other project created earlier in this same test run.
for job_r, rate_r in [(job_dir_r, 3.0), (job_ad_r, 2.0), (job_exec_r, 2.0), (job_mkt_r, 3.0)]:
    env['designation.commission.rule'].create({
        'designation_level_id': job_r.id, 'project_id': project_alpha.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                        'rate_type': 'percent', 'rate': rate_r})]})
project_alpha.write({
    'split_company_percent': 82.0, 'split_agency_percent': 6.0,
    'incharge_type': 'percent', 'incharge_percent': 1.0, 'renewal_incharge_percent': 0.5,
    'split_special_bonus_percent': 1.0, 'renewal_special_bonus_percent': 0.5,
})
assert project_alpha.split_commission_percent == 10.0, project_alpha.split_commission_percent
total_alpha = (project_alpha.split_company_percent + project_alpha.split_agency_percent
              + project_alpha.split_commission_percent + project_alpha.incharge_percent
              + project_alpha.split_special_bonus_percent)
assert abs(total_alpha - 100.0) < 0.01, total_alpha
ok('regression: Project Alpha (82+6+incharge1+SB1) saves with Commission auto-computed to 10, total exactly 100')

env.cr.rollback()
print()
print('=== SPECIAL BONUS TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
