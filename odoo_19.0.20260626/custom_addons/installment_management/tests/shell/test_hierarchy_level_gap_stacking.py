# Functional test: hierarchy-level-gap stacking (v19.0.2.1.18).
#
# hr.job.hierarchy_level ranks every designation (1 = most senior). When two
# people directly linked by parent_id (an immediate manager relationship)
# have a level gap bigger than 1, the rank(s) numerically between them have
# nobody occupying that exact link in this sale's actual chain. Real example
# from the owner: a Deputy Director (level 4) reporting straight to the
# Chairman (level 1) — Managing Director (level 2) and Executive Director
# (level 3) are skipped entirely. Their commission is now folded onto the
# Chairman, on top of his own commission.
#
# Also covers the hr.job hierarchy_level uniqueness constraint added
# alongside this (each level must map to exactly one designation, or the gap
# can't be resolved unambiguously).
#
# Run on the scratch DB via odoo shell; rolls back.
env = env  # noqa
from odoo.exceptions import ValidationError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

ICP = env['ir.config_parameter'].sudo()
liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
ICP.set_param('installment_management.commission_deduction_percent', '12.5')
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]

invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
book_pt = env['installment.payment.type'].search([('code', '=', 'BOOK')], limit=1)

# ── hr.job.hierarchy_level uniqueness ──
job_a = env['hr.job'].create({'name': 'Gap Test Level 9 A', 'hierarchy_level': 19})
guard = False
try:
    with env.cr.savepoint():
        env['hr.job'].create({'name': 'Gap Test Level 9 B', 'hierarchy_level': 19})
except ValidationError:
    guard = True
env.invalidate_all()
assert guard
ok('hr.job: creating a second job at an already-used hierarchy_level is BLOCKED')

job_zero_1 = env['hr.job'].create({'name': 'Gap Test No Hierarchy A', 'hierarchy_level': 0})
job_zero_2 = env['hr.job'].create({'name': 'Gap Test No Hierarchy B', 'hierarchy_level': 0})
ok('hr.job: level 0 ("not in the sales hierarchy") is EXEMPT from uniqueness — multiple jobs may share it')

# ── The Chairman / John scenario ──
job_chairman = env['hr.job'].create({'name': 'Gap Chairman', 'hierarchy_level': 21})
job_mgr_dir = env['hr.job'].create({'name': 'Gap Managing Director', 'hierarchy_level': 22})  # skipped in the chain
job_exec_dir = env['hr.job'].create({'name': 'Gap Executive Director', 'hierarchy_level': 23})  # skipped in the chain
job_dep_dir = env['hr.job'].create({'name': 'Gap Deputy Director', 'hierarchy_level': 24})

chairman = env['hr.employee'].create({'name': 'Gap Hasan Chairman', 'job_id': job_chairman.id, 'enable_commission': True})
john = env['hr.employee'].create({
    'name': 'Gap John Deputy Director', 'job_id': job_dep_dir.id, 'enable_commission': True,
    'parent_id': chairman.id})  # DIRECTLY under the Chairman — levels 102/103 skipped
partner = env['res.partner'].create({'name': 'Gap Investor'})

project = env['project.project'].create({
    'name': 'Gap Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
for job, rate, next_rate in [
    (job_chairman, 1.0, 0.5), (job_mgr_dir, 3.0, 1.0),
    (job_exec_dir, 2.0, 1.0), (job_dep_dir, 2.0, 1.0),
]:
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': project.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                        'rate_type': 'percent', 'rate': rate, 'next_rate': next_rate})]})
project.write({'split_company_percent': 92.0, 'split_agency_percent': 0.0})
assert project.split_commission_percent == 8.0, project.split_commission_percent  # 1+3+2+2
ok('setup: 4 designations (Chairman 1%%, Managing Director 3%%, Executive Director 2%%, Deputy Director 2%%), Commission %% = 8')

tmpl = env['product.template'].create({
    'name': 'Gap Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})
inv = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': john.id,
})
inv.action_confirm()

struct = inv.commission_structure_ids.filtered(lambda s: s.payment_type_id == invest_pt)
by_emp_desig = {(s.employee_id.id, s.designation_id.id): s.rate for s in struct}
assert by_emp_desig.get((john.id, job_dep_dir.id)) == 2.0, by_emp_desig
assert by_emp_desig.get((chairman.id, job_chairman.id)) == 1.0, by_emp_desig
assert by_emp_desig.get((chairman.id, job_mgr_dir.id)) == 3.0, by_emp_desig
assert by_emp_desig.get((chairman.id, job_exec_dir.id)) == 2.0, by_emp_desig
assert len(struct) == 4, struct.mapped('designation_id.name')
ok('frozen structure: John has 1 row (own Deputy Director 2%%), Chairman has 3 rows '
   '(own Chairman 1%% + bridged Managing Director 3%% + bridged Executive Director 2%%)')

Comm = env['commission.record']
invest_sale = Comm.search([('investment_record_id', '=', inv.id), ('stream_type', '=', 'invest_sale')])
by_emp = {}
for c in invest_sale:
    by_emp.setdefault(c.employee_id, 0.0)
    by_emp[c.employee_id] += c.commission_amount
assert round(by_emp.get(john, 0.0), 2) == 2000.0, by_emp
assert round(by_emp.get(chairman, 0.0), 2) == 6000.0, by_emp  # 1000 + 3000 + 2000
assert round(sum(by_emp.values()), 2) == 8000.0  # exactly the 8% pool
ok('John earns 2000 (his own 2%%); Chairman earns 6000 (1000 own + 3000 + 2000 bridged) — total 8000 = exactly the 8%% pool')

msgs = inv.message_ids.mapped('body')
assert any('Hierarchy-level-gap stacking' in (m or '') for m in msgs)
ok('chatter explains the level-gap stacking to the admin')

# ── Renewal year 2: bridged next_rate also carries through ──
ren2 = inv.renewal_line_ids.filtered(lambda l: l.year_number == 2)
renewal2 = Comm.search([('renewal_line_id', '=', ren2.id), ('stream_type', '=', 'invest_renewal')])
by_emp_r2 = {}
for c in renewal2:
    by_emp_r2.setdefault(c.employee_id, 0.0)
    by_emp_r2[c.employee_id] += c.commission_amount
assert round(by_emp_r2.get(john, 0.0), 2) == 1000.0, by_emp_r2
assert round(by_emp_r2.get(chairman, 0.0), 2) == 2500.0, by_emp_r2  # 500 + 1000 + 1000
ok('year-2 renewal: John 1000 (own next_rate), Chairman 2500 (500 own + 1000 + 1000 bridged) — pool guard did not block it')

# ── Regression: adjacent ranks (no gap) never stack anything extra ──
# (own project so its Commission % pool doesn't have to reconcile against
# Gap Project's unrelated designations)
project_adj = env['project.project'].create({
    'name': 'Gap Adjacent Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 1, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
tmpl_adj = env['product.template'].create({
    'name': 'Gap Adjacent Share', 'is_investment_product': True,
    'real_estate_project_id': project_adj.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})
job_adjacent_senior = env['hr.job'].create({'name': 'Gap Adjacent Senior', 'hierarchy_level': 31})
job_adjacent_junior = env['hr.job'].create({'name': 'Gap Adjacent Junior', 'hierarchy_level': 32})
senior_emp = env['hr.employee'].create({'name': 'Gap Adjacent Senior Emp', 'job_id': job_adjacent_senior.id, 'enable_commission': True})
junior_emp = env['hr.employee'].create({
    'name': 'Gap Adjacent Junior Emp', 'job_id': job_adjacent_junior.id, 'enable_commission': True,
    'parent_id': senior_emp.id})
for job, rate in [(job_adjacent_senior, 2.0), (job_adjacent_junior, 3.0)]:
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': project_adj.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': rate})]})
project_adj.write({'split_company_percent': 95.0, 'split_agency_percent': 0.0})
assert project_adj.split_commission_percent == 5.0, project_adj.split_commission_percent
inv2 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl_adj.product_variant_id.id,
    'project_id': project_adj.id, 'amount': 50000.0, 'duration_years': 1,
    'referrer_employee_id': junior_emp.id,
})
inv2.action_confirm()
struct2 = inv2.commission_structure_ids.filtered(lambda s: s.payment_type_id == invest_pt)
assert len(struct2) == 2, struct2.mapped('designation_id.name')  # only their own two rows, nothing bridged
ok('regression: adjacent hierarchy levels (no gap) never trigger any extra stacked row')

# ── Regression: an unconfigured gap level (no designation at all) is left unclaimed, not guessed ──
project_far = env['project.project'].create({
    'name': 'Gap Far Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 1, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
tmpl_far = env['product.template'].create({
    'name': 'Gap Far Share', 'is_investment_product': True,
    'real_estate_project_id': project_far.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})
job_far_senior = env['hr.job'].create({'name': 'Gap Far Senior', 'hierarchy_level': 41})
job_far_junior = env['hr.job'].create({'name': 'Gap Far Junior', 'hierarchy_level': 45})  # levels 42-44 unconfigured
far_senior_emp = env['hr.employee'].create({'name': 'Gap Far Senior Emp', 'job_id': job_far_senior.id, 'enable_commission': True})
far_junior_emp = env['hr.employee'].create({
    'name': 'Gap Far Junior Emp', 'job_id': job_far_junior.id, 'enable_commission': True,
    'parent_id': far_senior_emp.id})
for job, rate in [(job_far_senior, 2.0), (job_far_junior, 3.0)]:
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': project_far.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': rate})]})
project_far.write({'split_company_percent': 95.0, 'split_agency_percent': 0.0})
inv3 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl_far.product_variant_id.id,
    'project_id': project_far.id, 'amount': 50000.0, 'duration_years': 1,
    'referrer_employee_id': far_junior_emp.id,
})
inv3.action_confirm()
struct3 = inv3.commission_structure_ids.filtered(lambda s: s.payment_type_id == invest_pt)
assert len(struct3) == 2, struct3.mapped('designation_id.name')  # only their own two rows — levels 42-44 have no designation to guess
ok('regression: unconfigured gap levels (no designation exists there) are silently left unclaimed, never guessed')

# ══════════════════ INSTALLMENT PLAN SIDE ══════════════════
partner.write({'phone': '01700000002', 'street': 'Gap Street'})
for job, rate in [(job_chairman, 1.0), (job_mgr_dir, 3.0), (job_exec_dir, 2.0), (job_dep_dir, 2.0)]:
    rule = env['designation.commission.rule'].search([
        ('designation_level_id', '=', job.id), ('project_id', '=', project.id)], limit=1)
    rule.write({'commission_line_ids': [
        (0, 0, {'payment_type_id': book_pt.id, 'rate_type': 'percent', 'rate': rate})]})
tmpl_plan = env['product.template'].create({
    'name': 'Gap Plot', 'is_installment_product': True, 'list_price': 600000.0,
    'real_estate_project_id': project.id,
})
plan = env['installment.plan'].create({
    'partner_id': partner.id, 'employee_id': john.id, 'project_id': project.id,
    'installment_months': 12, 'billing_date': 5,
    'product_line_ids': [(0, 0, {'product_id': tmpl_plan.product_variant_id.id,
                                 'quantity': 1, 'price_unit': 600000.0})],
})
plan.action_confirm()
plan_struct = plan.commission_structure_ids.filtered(lambda s: s.payment_type_id == book_pt)
by_emp_desig_plan = {(s.employee_id.id, s.designation_id.id): s.rate for s in plan_struct}
assert by_emp_desig_plan.get((chairman.id, job_mgr_dir.id)) == 3.0, by_emp_desig_plan
assert by_emp_desig_plan.get((chairman.id, job_exec_dir.id)) == 2.0, by_emp_desig_plan
ok('installment plan: same level-gap bridging on the frozen BOOK structure')

booked = env['mlm.commission.engine'].cascade_for_sale(plan, 'BOOK', 100000.0)
by_emp_plan = {}
for c in booked:
    by_emp_plan.setdefault(c.employee_id, 0.0)
    by_emp_plan[c.employee_id] += c.commission_amount
assert round(by_emp_plan.get(chairman, 0.0), 2) == 6000.0, by_emp_plan
ok('installment plan BOOK payment 100000: Chairman earns 6000 (1000 own + 3000 + 2000 bridged)')

env.cr.rollback()
print()
print('=== HIERARCHY LEVEL-GAP STACKING TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
