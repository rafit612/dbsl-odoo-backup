# Functional test: Direct-sale designation stacking (v19.0.2.1.17).
#
# When a senior employee personally closes a sale instead of a junior team
# member under them doing it, the junior designation's slice of the
# Commission % pool has nobody to pay in THAT sale's referral chain. It is
# folded onto the direct seller instead of going unclaimed — real production
# scenario: an investment referred directly by a Deputy Director whose own
# downline (two Marketing Managers) never appears in the chain.
#
# Run on the scratch DB via odoo shell; rolls back.
env = env  # noqa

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
book_pt = env['installment.payment.type'].search([('code', '=', 'BOOK')], limit=1)

# ── Hierarchy: Deputy Director referrer, own downline = 2x Marketing Manager ──
# hierarchy_level matters since v63: direct-sale stacking is RANK-based, so the
# ladder has to be real here the way it is in production. Existing levels are
# cleared first because the module enforces one designation per level.
env['hr.job'].with_context(active_test=False).search([]).write({'hierarchy_level': 0})
job_jd = env['hr.job'].create({'name': 'Stack Joint Director', 'hierarchy_level': 7, 'enable_commission': True})
job_dd = env['hr.job'].create({'name': 'Stack Deputy Director', 'hierarchy_level': 8, 'enable_commission': True})
job_mm = env['hr.job'].create({'name': 'Stack Marketing Manager', 'hierarchy_level': 10, 'enable_commission': True})

manager = env['hr.employee'].create({'name': 'Stack JD Manager', 'job_id': job_jd.id, 'enable_commission': True})
referrer = env['hr.employee'].create({
    'name': 'Stack DD Referrer', 'job_id': job_dd.id, 'enable_commission': True,
    'parent_id': manager.id})
sub1 = env['hr.employee'].create({
    'name': 'Stack MM Sub 1', 'job_id': job_mm.id, 'enable_commission': True,
    'parent_id': referrer.id})
sub2 = env['hr.employee'].create({
    'name': 'Stack MM Sub 2', 'job_id': job_mm.id, 'enable_commission': True,
    'parent_id': referrer.id})
# A deeper grandchild to confirm the downline walk is recursive, not just
# direct children — different designation, must also be picked up.
job_exec = env['hr.job'].create({'name': 'Stack Executive', 'hierarchy_level': 9, 'enable_commission': True})
subsub = env['hr.employee'].create({
    'name': 'Stack Exec Grandchild', 'job_id': job_exec.id, 'enable_commission': True,
    'parent_id': sub1.id})

partner = env['res.partner'].create({'name': 'Stack Investor'})

project = env['project.project'].create({
    'name': 'Stack Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
for job, rate, next_rate in [(job_mm, 3.0, 1.0), (job_dd, 2.0, 1.0), (job_jd, 2.0, 1.0)]:
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': project.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                        'rate_type': 'percent', 'rate': rate, 'next_rate': next_rate})]})
# job_exec deliberately has NO rule — must never surface as stackable.
project.write({'split_company_percent': 87.0, 'split_agency_percent': 6.0})
assert project.split_commission_percent == 7.0, project.split_commission_percent  # 3+2+2
ok('setup: Commission %% auto-computes to 7 (Marketing Mgr 3 + Deputy Dir 2 + Joint Dir 2)')

tmpl = env['product.template'].create({
    'name': 'Stack Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})

# ── Downline helper directly ──
engine = env['mlm.commission.engine']
downline = engine._get_downline_designations(referrer)
assert downline == (job_mm | job_exec), downline.mapped('name')
ok('_get_downline_designations: recursive walk finds Marketing Manager (2 subs, deduped to 1) '
   'and Executive (grandchild) — own designation (Deputy Director) excluded')

# ── Confirm the investment ──
inv = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': referrer.id,
})
inv.action_confirm()

struct = inv.commission_structure_ids.filtered(lambda s: s.payment_type_id == invest_pt)
by_emp_desig = {(s.employee_id.id, s.designation_id.id): s.rate for s in struct}
assert by_emp_desig.get((referrer.id, job_dd.id)) == 2.0, by_emp_desig
assert by_emp_desig.get((referrer.id, job_mm.id)) == 3.0, by_emp_desig
assert by_emp_desig.get((manager.id, job_jd.id)) == 2.0, by_emp_desig
assert len(struct) == 3, struct.mapped('designation_id.name')
ok('frozen structure: referrer has 2 rows (own Deputy Director 2%% + stacked Marketing Manager 3%%), manager has 1 row (Joint Director 2%%)')

Comm = env['commission.record']
invest_sale = Comm.search([('investment_record_id', '=', inv.id), ('stream_type', '=', 'invest_sale')])
by_emp = {}
for c in invest_sale:
    by_emp.setdefault(c.employee_id, 0.0)
    by_emp[c.employee_id] += c.commission_amount
assert round(by_emp.get(referrer, 0.0), 2) == 5000.0, by_emp  # 2000 own + 3000 stacked
assert round(by_emp.get(manager, 0.0), 2) == 2000.0, by_emp
ok('referrer earns 5000 (2000 own Deputy Director + 3000 stacked Marketing Manager); manager earns 2000 — total 7000 = exactly the 7%% Commission pool')

msgs = inv.message_ids.mapped('body')
assert any('Direct-sale stacking' in (m or '') for m in msgs)
ok('chatter explains the stacking to the admin')

# ── Renewal year 2: stacked next_rate also carries through ──
ren2 = inv.renewal_line_ids.filtered(lambda l: l.year_number == 2)
renewal2 = Comm.search([('renewal_line_id', '=', ren2.id), ('stream_type', '=', 'invest_renewal')])
by_emp_r2 = {}
for c in renewal2:
    by_emp_r2.setdefault(c.employee_id, 0.0)
    by_emp_r2[c.employee_id] += c.commission_amount
assert round(by_emp_r2.get(referrer, 0.0), 2) == 2000.0, by_emp_r2  # 1000 own next_rate + 1000 stacked next_rate
assert round(by_emp_r2.get(manager, 0.0), 2) == 1000.0, by_emp_r2
ok('year-2 renewal: referrer gets 2000 (1000 own + 1000 stacked), manager 1000 — validated against the Year-1 pool without error')

# ── Regression: when the referrer's OWN designation IS the base rank, no stacking happens ──
mm_only_referrer = env['hr.employee'].create({
    'name': 'Stack MM Only Referrer', 'job_id': job_mm.id, 'enable_commission': True})
inv2 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': mm_only_referrer.id,
})
inv2.action_confirm()
struct2 = inv2.commission_structure_ids.filtered(lambda s: s.payment_type_id == invest_pt)
assert len(struct2) == 1 and struct2.rate == 3.0, struct2.mapped('rate')
ok('regression: a Marketing Manager with no downline never gets extra stacked rows (only their own 3%%)')

# ── A lower-ranked "manager" is a RANK INVERSION, not a normal claimant ──
# referrer2 (Deputy Director, level 8) reports to a Marketing Manager (level 10).
# A manager who ranks BELOW their own report cannot claim that designation's
# commission — the module marks them skipped/rank-inversion and pays them
# Special Bonus instead, leaving the Marketing Manager rate unclaimed in the
# chain, which direct-sale stacking then folds onto the person who actually
# sold it.
#
# NOTE: before v63 this block asserted the opposite, but only because the test
# fixture created its job positions with NO hierarchy_level — with every level
# at 0 the inversion check (which needs both levels) silently never fired. With
# a realistic ladder it does, and this is the behaviour production shows.
mm_manager = env['hr.employee'].create({
    'name': 'Stack MM As Manager', 'job_id': job_mm.id, 'enable_commission': True})
referrer2 = env['hr.employee'].create({
    'name': 'Stack DD Referrer 2', 'job_id': job_dd.id, 'enable_commission': True,
    'parent_id': mm_manager.id})
mm_sub3 = env['hr.employee'].create({
    'name': 'Stack MM Sub 3', 'job_id': job_mm.id, 'enable_commission': True,
    'parent_id': referrer2.id})
inv3 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': referrer2.id,
})
inv3.action_confirm()
struct3 = inv3.commission_structure_ids.filtered(lambda s: s.payment_type_id == invest_pt)
mm_rows = struct3.filtered(lambda s: s.designation_id == job_mm)
assert len(mm_rows) == 1, mm_rows.mapped('employee_id.name')
assert mm_rows.employee_id == referrer2, mm_rows.mapped('employee_id.name')
# ...and the inverted manager is not simply ignored: they become SB-eligible.
assert mm_manager in inv3.sb_candidate_ids.mapped('employee_id'), \
    inv3.sb_candidate_ids.mapped('employee_id.name')
ok('rank inversion: the Marketing Manager rate is paid ONCE, to the Deputy Director who '
   'actually sold it, and the lower-ranked "manager" is made Special Bonus eligible '
   'instead of silently losing out')


# ══════════════════ INSTALLMENT PLAN SIDE ══════════════════
partner.write({'phone': '01700000001', 'street': 'Stack Street'})
for job, rate in [(job_mm, 3.0), (job_dd, 2.0), (job_jd, 2.0)]:
    rule = env['designation.commission.rule'].search([
        ('designation_level_id', '=', job.id), ('project_id', '=', project.id)], limit=1)
    rule.write({'commission_line_ids': [
        (0, 0, {'payment_type_id': book_pt.id, 'rate_type': 'percent', 'rate': rate})]})

tmpl_plan = env['product.template'].create({
    'name': 'Stack Plot', 'is_installment_product': True, 'list_price': 600000.0,
    'real_estate_project_id': project.id,
})
plan = env['installment.plan'].create({
    'partner_id': partner.id, 'employee_id': referrer.id, 'project_id': project.id,
    'installment_months': 12, 'billing_date': 5,
    'product_line_ids': [(0, 0, {'product_id': tmpl_plan.product_variant_id.id,
                                 'quantity': 1, 'price_unit': 600000.0})],
})
plan.action_confirm()
plan_struct = plan.commission_structure_ids.filtered(lambda s: s.payment_type_id == book_pt)
by_emp_desig_plan = {(s.employee_id.id, s.designation_id.id): s.rate for s in plan_struct}
assert by_emp_desig_plan.get((referrer.id, job_dd.id)) == 2.0, by_emp_desig_plan
assert by_emp_desig_plan.get((referrer.id, job_mm.id)) == 3.0, by_emp_desig_plan
assert by_emp_desig_plan.get((manager.id, job_jd.id)) == 2.0, by_emp_desig_plan
ok('installment plan: same stacking on the frozen BOOK structure (referrer 2%%+3%%, manager 2%%)')

booked = env['mlm.commission.engine'].cascade_for_sale(plan, 'BOOK', 100000.0)
by_emp_plan = {}
for c in booked:
    by_emp_plan.setdefault(c.employee_id, 0.0)
    by_emp_plan[c.employee_id] += c.commission_amount
assert round(by_emp_plan.get(referrer, 0.0), 2) == 5000.0, by_emp_plan
assert round(by_emp_plan.get(manager, 0.0), 2) == 2000.0, by_emp_plan
ok('installment plan BOOK payment 100000: referrer earns 5000 (2000+3000 stacked), manager 2000')

env.cr.rollback()
print()
print('=== DIRECT-SALE DESIGNATION STACKING TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
