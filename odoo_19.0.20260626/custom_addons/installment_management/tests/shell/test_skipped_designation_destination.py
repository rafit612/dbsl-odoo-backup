# Functional test: Skipped Designation Destination setting (v19.0.2.1.19).
#
# Admin choice for where a stacked (v19.0.2.1.17) or level-gap-bridged
# (v19.0.2.1.18) designation's commission goes when nobody occupies that
# rank in a sale's actual referral chain: the bridging employee (default,
# unchanged prior behavior) or Company/Administration/Agency instead.
#
# Run on the scratch DB via odoo shell; rolls back.
env = env  # noqa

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

# ── Shared setup: same Chairman/John level-gap scenario as v19.0.2.1.18 ──
job_chairman = env['hr.job'].create({'name': 'Dest Chairman', 'hierarchy_level': 21})
job_mgr_dir = env['hr.job'].create({'name': 'Dest Managing Director', 'hierarchy_level': 22})
job_dep_dir = env['hr.job'].create({'name': 'Dest Deputy Director', 'hierarchy_level': 24})
chairman = env['hr.employee'].create({'name': 'Dest Chairman Emp', 'job_id': job_chairman.id, 'enable_commission': True})
john = env['hr.employee'].create({
    'name': 'Dest John', 'job_id': job_dep_dir.id, 'enable_commission': True, 'parent_id': chairman.id})
partner = env['res.partner'].create({'name': 'Dest Investor'})

project = env['project.project'].create({
    'name': 'Dest Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
for job, rate, next_rate in [(job_chairman, 1.0, 0.5), (job_mgr_dir, 3.0, 1.0), (job_dep_dir, 2.0, 1.0)]:
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': project.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                        'rate_type': 'percent', 'rate': rate, 'next_rate': next_rate})]})
project.write({'split_company_percent': 94.0, 'split_agency_percent': 0.0})
assert project.split_commission_percent == 6.0, project.split_commission_percent  # 1+3+2
tmpl = env['product.template'].create({
    'name': 'Dest Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})

# ── 1. Default ('employee'): unchanged prior behavior ──
inv_default = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': john.id,
})
inv_default.action_confirm()
Comm = env['commission.record']
by_emp = {}
for c in Comm.search([('investment_record_id', '=', inv_default.id), ('stream_type', '=', 'invest_sale')]):
    by_emp[c.employee_id.id] = by_emp.get(c.employee_id.id, 0.0) + c.commission_amount
assert round(by_emp.get(chairman.id, 0.0), 2) == 4000.0, by_emp  # 1000 own + 3000 bridged (unchanged default)
ok('default setting (employee): unchanged v19.0.2.1.18 behavior — Chairman gets 4000 (1000+3000 bridged)')

# ── 2. System default = 'company' ──
ICP.set_param('installment_management.skipped_designation_destination', 'company')
inv_company = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': john.id,
})
inv_company.action_confirm()
by_emp2 = {}
for c in Comm.search([('investment_record_id', '=', inv_company.id), ('stream_type', '=', 'invest_sale')]):
    by_emp2[c.employee_id.id] = by_emp2.get(c.employee_id.id, 0.0) + c.commission_amount
assert round(by_emp2.get(chairman.id, 0.0), 2) == 1000.0, by_emp2  # ONLY his own 1% — the bridged 3% is NOT his
assert round(by_emp2.get(john.id, 0.0), 2) == 2000.0, by_emp2
ok('system default = company: Chairman earns ONLY his own 1000 (bridged 3000 diverted away, not paid to him)')

struct = inv_company.commission_structure_ids.filtered(lambda s: s.payment_type_id == invest_pt)
diverted_row = struct.filtered(lambda s: s.designation_id == job_mgr_dir)
assert not diverted_row.employee_id and diverted_row.destination == 'company'
ok('frozen structure: the bridged Managing Director row has NO employee, destination = company')

inv_company.action_register_funding()
split_adj = env['investment.amount.split'].search([
    ('investment_record_id', '=', inv_company.id), ('split_type', '=', 'skipped_designation_adjustment'),
    ('year_number', '=', 1)])
assert len(split_adj) == 1 and split_adj.company_amount == 3000.0, split_adj.company_amount
assert split_adj.administration_amount == 0.0 and split_adj.agency_amount == 0.0
ok('funding posts a skipped_designation_adjustment split: company_amount = 3000 (the diverted bridged amount)')

# ── 3. Renewal year also diverts to company ──
ren2 = inv_company.renewal_line_ids.filtered(lambda l: l.year_number == 2)
renewal2 = Comm.search([('renewal_line_id', '=', ren2.id), ('stream_type', '=', 'invest_renewal')])
by_emp_r2 = {}
for c in renewal2:
    by_emp_r2[c.employee_id.id] = by_emp_r2.get(c.employee_id.id, 0.0) + c.commission_amount
assert round(by_emp_r2.get(chairman.id, 0.0), 2) == 500.0, by_emp_r2  # only his own next_rate 0.5%
assert john.id not in by_emp_r2 or round(by_emp_r2.get(john.id), 2) == 1000.0
split_adj_y2 = env['investment.amount.split'].search([
    ('investment_record_id', '=', inv_company.id), ('split_type', '=', 'skipped_designation_adjustment'),
    ('year_number', '=', 2)])
assert len(split_adj_y2) == 1 and split_adj_y2.company_amount == 1000.0, split_adj_y2.company_amount  # 1% of 100000
ok('renewal year-2: diverted amount (1000) also posted as a skipped_designation_adjustment split')

# ── 4. System default = 'administration' ──
ICP.set_param('installment_management.skipped_designation_destination', 'administration')
inv_admin = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': john.id,
})
inv_admin.action_confirm()
inv_admin.action_register_funding()
split_admin = env['investment.amount.split'].search([
    ('investment_record_id', '=', inv_admin.id), ('split_type', '=', 'skipped_designation_adjustment'),
    ('year_number', '=', 1)])
assert split_admin.administration_amount == 3000.0 and split_admin.company_amount == 0.0
ok('system default = administration: diverted 3000 posted to administration_amount, not company')

# ── 5. Project override beats system default ──
ICP.set_param('installment_management.skipped_designation_destination', 'company')
project.write({'skipped_designation_destination': 'agency'})
inv_agency = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': john.id,
})
inv_agency.action_confirm()
inv_agency.action_register_funding()
split_agency = env['investment.amount.split'].search([
    ('investment_record_id', '=', inv_agency.id), ('split_type', '=', 'skipped_designation_adjustment'),
    ('year_number', '=', 1)])
assert split_agency.agency_amount == 3000.0 and split_agency.company_amount == 0.0
ok('project override (agency) beats system default (company): diverted 3000 posted to agency_amount')
project.write({'skipped_designation_destination': 'system'})
ICP.set_param('installment_management.skipped_designation_destination', 'employee')

# ── 6. Installment plan side: destination != employee simply pays nothing ──
partner.write({'phone': '01700000003', 'street': 'Dest Street'})
for job, rate in [(job_chairman, 1.0), (job_mgr_dir, 3.0), (job_dep_dir, 2.0)]:
    rule = env['designation.commission.rule'].search([
        ('designation_level_id', '=', job.id), ('project_id', '=', project.id)], limit=1)
    rule.write({'commission_line_ids': [
        (0, 0, {'payment_type_id': book_pt.id, 'rate_type': 'percent', 'rate': rate})]})
project.write({'skipped_designation_destination': 'company'})
tmpl_plan = env['product.template'].create({
    'name': 'Dest Plot', 'is_installment_product': True, 'list_price': 600000.0,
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
# John's own row + Chairman's own row — but NO bridged Managing Director row
assert len(plan_struct) == 2, plan_struct.mapped('designation_id.name')
assert not plan_struct.filtered(lambda s: s.designation_id == job_mgr_dir)
ok('installment plan, destination = company: only the two designations\' OWN rows are frozen — no row at all for the bridged designation')

booked = env['mlm.commission.engine'].cascade_for_sale(plan, 'BOOK', 100000.0)
by_emp_plan = {}
for c in booked:
    by_emp_plan[c.employee_id.id] = by_emp_plan.get(c.employee_id.id, 0.0) + c.commission_amount
assert round(by_emp_plan.get(chairman.id, 0.0), 2) == 1000.0, by_emp_plan  # only his own 1%, no bridged 3%
assert round(by_emp_plan.get(john.id, 0.0), 2) == 2000.0, by_emp_plan
ok('installment plan BOOK payment: Chairman gets only his own 1000, John gets 2000 — bridged 3000 simply unpaid')

env.cr.rollback()
print()
print('=== SKIPPED DESIGNATION DESTINATION TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
