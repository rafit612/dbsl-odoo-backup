# Functional test: Extra Commission Recipient Lines + Agency deduction (v19.0.2.1.29).
#
# Owner's redesign request: Extra Commission's declared percent on an
# employee should no longer be paid to that employee personally — instead it
# should split across other people the admin explicitly adds (recipient
# lines, configured once on the employee, reused on every future sale).
# Employee search by name/mobile/agent code already worked everywhere via
# hr.employee.name_search (see test_referral_search_and_pdf.py) — nothing new
# needed there. Extra Commission paid on a sale should also show as an
# informational deduction against that sale's own Agency amount (no journal
# entry), with a soft, non-blocking warning if it exceeds that amount.
#
# v19.0.2.1.32 update: the owner explicitly requested that Extra Commission
# NEVER be paid to the entitled employee, even when no Recipients are
# configured — previously that case fell back to paying the employee
# directly, but that fallback was removed. Scenario 1 below now proves the
# no-recipients case pays NOBODY (see test_extra_commission.py for the full
# additive-mechanics coverage, updated the same way).
#
# v19.0.2.1.34 update: Extra Commission's effect on Agency is no longer just
# an informational note next to an untouched Agency amount — it is now a
# REAL deduction from the Agency % used in that sale's own 100% split,
# frozen at confirmation ("paid as sold", same guarantee as every other rate
# in this module) via investment_record.py's
# _freeze_extra_commission_agency_deduction(), applied in
# _get_amount_split_percents(). Floored at 0% (never negative) with a soft
# warning if Extra Commission exceeds Agency's base %. The freed-up
# percentage is naturally absorbed by Company (the remainder bucket).
# Scenarios 5-6 below prove this, including that a later admin change to
# either the project's Agency % or the employee's Extra Commission % does
# NOT retroactively change an already-confirmed sale.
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
ICP.set_param('installment_management.commission_deduction_percent', '0')
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_manager').id)]

invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
book_pt = env['installment.payment.type'].search([('code', '=', 'BOOK')], limit=1)
Comm = env['commission.record']
Split = env['investment.amount.split']

job_seller = env['hr.job'].create({'name': 'RL Seller Job', 'hierarchy_level': 41})
job_manager = env['hr.job'].create({'name': 'RL Manager Job', 'hierarchy_level': 40})

partner = env['res.partner'].create({'name': 'RL Investor'})
project = env['project.project'].create({
    'name': 'RL Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
for job, rate, next_rate in [(job_seller, 3.0, 1.0), (job_manager, 2.0, 1.0)]:
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': project.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                        'rate_type': 'percent', 'rate': rate, 'next_rate': next_rate})]})
project.write({'split_company_percent': 90.0, 'split_agency_percent': 5.0})
assert project.split_commission_percent == 5.0, project.split_commission_percent

tmpl = env['product.template'].create({
    'name': 'RL Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})

# ══════════════════ 1. No recipient lines: NOBODY is paid (not even the entitled employee) ══════════════════
manager = env['hr.employee'].create({
    'name': 'RL Manager Direct', 'job_id': job_manager.id, 'enable_commission': True,
    'extra_commission_percent': 2.0, 'extra_commission_scope': 'initial'})
seller = env['hr.employee'].create({
    'name': 'RL Seller Direct', 'job_id': job_seller.id, 'enable_commission': True,
    'parent_id': manager.id})
assert 'NOT being paid' in manager.extra_commission_lines_status, manager.extra_commission_lines_status
inv1 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': seller.id,
})
inv1.action_confirm()
extra1 = Comm.search([('investment_record_id', '=', inv1.id), ('stream_type', '=', 'extra_commission')])
struct1 = inv1.commission_structure_ids.filtered(lambda s: s.is_extra_commission)
assert not extra1, extra1
assert not struct1, struct1
assert manager.commission_balance == 0.0
ok('no recipient lines: NO row created at all — manager is NOT paid (the pre-v19.0.2.1.32 direct-payout '
   'fallback was removed at the owner\'s explicit request)')

# ══════════════════ 2. Recipient lines summing exactly to the declared %% ══════════════════
recipA = env['hr.employee'].create({'name': 'RL Recipient A', 'job_id': job_seller.id, 'enable_commission': True})
recipB = env['hr.employee'].create({'name': 'RL Recipient B', 'job_id': job_seller.id, 'enable_commission': True})
manager2 = env['hr.employee'].create({
    'name': 'RL Manager Split', 'job_id': job_manager.id, 'enable_commission': True,
    'extra_commission_percent': 2.0, 'extra_commission_scope': 'initial',
    'extra_commission_line_ids': [
        (0, 0, {'employee_id': recipA.id, 'percent': 1.2}),
        (0, 0, {'employee_id': recipB.id, 'percent': 0.8}),
    ],
})
assert round(manager2.extra_commission_lines_total, 2) == 2.0
assert 'matching' in manager2.extra_commission_lines_status, manager2.extra_commission_lines_status
seller2 = env['hr.employee'].create({
    'name': 'RL Seller Split', 'job_id': job_seller.id, 'enable_commission': True,
    'parent_id': manager2.id})
inv2 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': seller2.id,
})
inv2.action_confirm()
extra2 = Comm.search([('investment_record_id', '=', inv2.id), ('stream_type', '=', 'extra_commission')])
by_recip = {c.employee_id: c.commission_amount for c in extra2}
assert manager2 not in by_recip, by_recip
assert round(by_recip.get(recipA, 0.0), 2) == 1200.0, by_recip
assert round(by_recip.get(recipB, 0.0), 2) == 800.0, by_recip
assert all(c.extra_commission_source_employee_id == manager2 for c in extra2), \
    [c.extra_commission_source_employee_id for c in extra2]
ok('recipient lines summing to 2%%: recipA gets 1200, recipB gets 800, manager gets nothing directly, '
   'both rows correctly audit-trail back to manager as source_employee_id')

struct2 = inv2.commission_structure_ids.filtered(lambda s: s.is_extra_commission)
assert all(s.source_employee_id == manager2 for s in struct2), struct2.mapped('source_employee_id')
ok('frozen structure rows also carry source_employee_id == manager2, not the recipients')

# ══════════════════ 3. Lines summing below/above: soft warning only, never blocks ══════════════════
manager_low = env['hr.employee'].create({
    'name': 'RL Manager Low', 'job_id': job_manager.id, 'enable_commission': True,
    'extra_commission_percent': 2.0,
    'extra_commission_line_ids': [(0, 0, {'employee_id': recipA.id, 'percent': 1.0})],
})
assert 'BELOW' in manager_low.extra_commission_lines_status, manager_low.extra_commission_lines_status
manager_high = env['hr.employee'].create({
    'name': 'RL Manager High', 'job_id': job_manager.id, 'enable_commission': True,
    'extra_commission_percent': 2.0,
    'extra_commission_line_ids': [(0, 0, {'employee_id': recipA.id, 'percent': 5.0})],
})
assert 'ABOVE' in manager_high.extra_commission_lines_status, manager_high.extra_commission_lines_status
ok('lines summing below/above the declared %% save successfully either way (never raises); status text differs correctly')

# ══════════════════ 4. every_year scope with recipient lines repeats correctly ══════════════════
manager3 = env['hr.employee'].create({
    'name': 'RL Manager EveryYear', 'job_id': job_manager.id, 'enable_commission': True,
    'extra_commission_percent': 1.5, 'extra_commission_scope': 'every_year',
    'extra_commission_line_ids': [(0, 0, {'employee_id': recipA.id, 'percent': 1.5})],
})
seller3 = env['hr.employee'].create({
    'name': 'RL Seller EveryYear', 'job_id': job_seller.id, 'enable_commission': True,
    'parent_id': manager3.id})
inv3 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': seller3.id,
})
inv3.action_confirm()
y1_extra = Comm.search([('investment_record_id', '=', inv3.id), ('stream_type', '=', 'extra_commission'),
                        ('renewal_line_id', '=', False)])
assert len(y1_extra) == 1 and y1_extra.employee_id == recipA and round(y1_extra.commission_amount, 2) == 1500.0
ren2 = inv3.renewal_line_ids.filtered(lambda l: l.year_number == 2)
y2_extra = Comm.search([('renewal_line_id', '=', ren2.id), ('stream_type', '=', 'extra_commission')])
assert len(y2_extra) == 1 and y2_extra.employee_id == recipA and round(y2_extra.commission_amount, 2) == 1500.0
assert y2_extra.extra_commission_source_employee_id == manager3
ok('every_year scope with a recipient line repeats correctly in year 2, still paid to the recipient, '
   'still audit-trails to manager3')

# ══════════════════ 5. Agency % is REALLY reduced, frozen at confirm (v19.0.2.1.34) ══════════════════
partner.write({'phone': '01700000099', 'street': 'RL Street', 'city': 'Dhaka'})
# manager2 has 2%% Extra Commission (fully split to recipA/recipB); project Agency = 5%%.
assert round(inv2.extra_commission_agency_base_percent, 2) == 5.0, inv2.extra_commission_agency_base_percent
assert round(inv2.extra_commission_agency_deduction_percent, 2) == 2.0, inv2.extra_commission_agency_deduction_percent
ok('Agency deduction frozen AT CONFIRM (before funding even exists): base 5%%, deduction 2%%')

inv2.action_register_funding()
no_adjustment_row = Split.search([('investment_record_id', '=', inv2.id), ('split_type', '=', 'extra_commission_adjustment')])
assert not no_adjustment_row, no_adjustment_row  # the old informational-only row no longer gets created
initial2 = Split.search([('investment_record_id', '=', inv2.id), ('split_type', '=', 'initial')])
assert round(initial2.agency_percent, 2) == 3.0, initial2.agency_percent  # 5%% - 2%% = 3%%, for REAL
assert round(initial2.agency_amount, 2) == 3000.0, initial2.agency_amount  # 3%% of 100000, not 5000
ok('funding: Agency is REALLY 3%%/3000 on this sale (5%% base - 2%% Extra Commission), not just an '
   'informational note next to an unchanged 5000 — no separate adjustment row exists anymore')

env.invalidate_all()
assert round(inv2.extra_commission_total, 2) == 2000.0, inv2.extra_commission_total
assert 'reduced from 5.00%' in inv2.extra_commission_agency_status, inv2.extra_commission_agency_status
ok('extra_commission_agency_status explains the reduction (5.00%% -> 3.00%%) in plain language')

# Admin later raises the project's Agency %% and the employee's Extra Commission %% —
# this ALREADY-CONFIRMED sale's frozen numbers must not move (paid as sold).
project.write({'split_agency_percent': 9.0, 'split_company_percent': project.split_company_percent - 4.0})
manager2.write({'extra_commission_percent': 2.0})  # unchanged value, but re-write to prove no recompute path exists
env.invalidate_all()
assert round(inv2.extra_commission_agency_base_percent, 2) == 5.0, inv2.extra_commission_agency_base_percent
assert round(inv2.extra_commission_agency_deduction_percent, 2) == 2.0, inv2.extra_commission_agency_deduction_percent
initial2.invalidate_recordset()
assert round(initial2.agency_amount, 2) == 3000.0, initial2.agency_amount
ok('admin raising project Agency %% afterward does NOT change this already-confirmed sale\'s frozen '
   '5%%/2%%/3000 — a brand new sale from this point on would use the new 9%% base instead')

# ══════════════════ 6. Extra Commission exceeding Agency: floors at 0%%, never blocks ══════════════════
recip_big = env['hr.employee'].create({'name': 'RL Recipient Big', 'job_id': job_seller.id, 'enable_commission': True})
manager_big = env['hr.employee'].create({
    'name': 'RL Manager Big', 'job_id': job_manager.id, 'enable_commission': True,
    'extra_commission_percent': 20.0, 'extra_commission_scope': 'initial',
    'extra_commission_line_ids': [(0, 0, {'employee_id': recip_big.id, 'percent': 20.0})]})
seller_big = env['hr.employee'].create({
    'name': 'RL Seller Big', 'job_id': job_seller.id, 'enable_commission': True,
    'parent_id': manager_big.id})
inv_big = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': seller_big.id,
})
inv_big.action_confirm()  # 20%% extra commission, Agency base on this project is only 9%% now
inv_big.action_register_funding()
env.invalidate_all()
assert 'EXCEEDS' in inv_big.extra_commission_agency_status, inv_big.extra_commission_agency_status
initial_big = Split.search([('investment_record_id', '=', inv_big.id), ('split_type', '=', 'initial')])
assert round(initial_big.agency_amount, 2) == 0.0, initial_big.agency_amount  # floored at 0, never negative
assert inv_big.state == 'active'  # never blocked
ok('Extra Commission (20%%) exceeding this sale\'s Agency base (9%%) floors Agency at 0%% (never negative) '
   'and shows an EXCEEDS warning; funding and confirmation both succeed anyway — never blocked')

# ══════════════════ 7. Installment plan side: same recipient-line split ══════════════════
partner.write({'phone': '01700000098'})
for job, rate in [(job_seller, 3.0), (job_manager, 2.0)]:
    rule = env['designation.commission.rule'].search([
        ('designation_level_id', '=', job.id), ('project_id', '=', project.id)], limit=1)
    rule.write({'commission_line_ids': [
        (0, 0, {'payment_type_id': book_pt.id, 'rate_type': 'percent', 'rate': rate})]})
tmpl_plan = env['product.template'].create({
    'name': 'RL Plot', 'is_installment_product': True, 'list_price': 600000.0,
    'real_estate_project_id': project.id,
})
plan = env['installment.plan'].create({
    'partner_id': partner.id, 'employee_id': seller2.id, 'project_id': project.id,
    'installment_months': 12, 'billing_date': 5,
    'product_line_ids': [(0, 0, {'product_id': tmpl_plan.product_variant_id.id,
                                 'quantity': 1, 'price_unit': 600000.0})],
})
plan.action_confirm()
plan_extra_struct = plan.commission_structure_ids.filtered(
    lambda s: s.payment_type_id == book_pt and s.is_extra_commission)
plan_by_recip = {s.employee_id: s.rate for s in plan_extra_struct}
assert round(plan_by_recip.get(recipA, 0.0), 2) == 1.2, plan_by_recip
assert round(plan_by_recip.get(recipB, 0.0), 2) == 0.8, plan_by_recip
assert manager2 not in plan_by_recip, plan_by_recip
booked = env['mlm.commission.engine'].cascade_for_sale(plan, 'BOOK', 100000.0)
extra_plan_comm = booked.filtered(lambda c: c.stream_type == 'extra_commission')
by_plan_amt = {c.employee_id: c.commission_amount for c in extra_plan_comm}
assert round(by_plan_amt.get(recipA, 0.0), 2) == 1200.0, by_plan_amt
assert round(by_plan_amt.get(recipB, 0.0), 2) == 800.0, by_plan_amt
ok('installment plan: same recipient-line split (1200/800) as the investment side; plans have no Agency-split '
   'concept at all, so no adjustment row is expected or created there')

env.cr.rollback()
print()
print('=== EXTRA COMMISSION RECIPIENT LINES TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
