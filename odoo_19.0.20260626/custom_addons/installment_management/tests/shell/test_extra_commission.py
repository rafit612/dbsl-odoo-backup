# Functional test: Extra Commission (v19.0.2.1.22, recipient-only payout
# since v19.0.2.1.32).
#
# A personal, per-employee override on hr.employee — independent of
# designation/project rules. When someone sells an investment or installment
# product, EVERY employee in the referral upline chain is checked (not just
# normal-commission winners); anyone with a percentage set has that
# percentage of the sale amount generated as an ADDITIONAL commission on top
# of whatever else is already earned. Confirmed with the owner: this is a
# genuine extra cost, NOT carved from the 100% split — total payout on a
# sale can exceed 100% of the investment amount when this applies. Scope
# (Initial Sale Only vs Every Renewal/Royalty Year) is a per-employee choice.
#
# v19.0.2.1.32: the percentage is an entitlement SIZE only — it is NEVER
# paid to the employee it's declared on. It only becomes a real payout once
# Recipient lines are added on that employee; the recipients split it. With
# no Recipients, nobody is paid, not even the entitled employee (see
# test_extra_commission_recipient_lines.py for the full recipient-line
# feature coverage; this file covers the base additive-on-top-of-normal-
# commission mechanics using a single recipient per manager for simplicity).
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

# ── Chain: seller(no rule needed) -> manager(has designation + Extra Commission
#    2%%, initial only, split 100%% to a single recipient) ──
job_seller = env['hr.job'].create({'name': 'Extra Seller Job', 'hierarchy_level': 41})
job_manager = env['hr.job'].create({'name': 'Extra Manager Job', 'hierarchy_level': 40})
recip_manager = env['hr.employee'].create({'name': 'Extra Manager Recipient', 'job_id': job_manager.id, 'enable_commission': True})
manager = env['hr.employee'].create({
    'name': 'Extra Manager', 'job_id': job_manager.id, 'enable_commission': True,
    'extra_commission_percent': 2.0, 'extra_commission_scope': 'initial',
    'extra_commission_line_ids': [(0, 0, {'employee_id': recip_manager.id, 'percent': 2.0})]})
seller = env['hr.employee'].create({
    'name': 'Extra Seller', 'job_id': job_seller.id, 'enable_commission': True,
    'parent_id': manager.id})
partner = env['res.partner'].create({'name': 'Extra Investor'})

project = env['project.project'].create({
    'name': 'Extra Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
for job, rate, next_rate in [(job_seller, 3.0, 1.0), (job_manager, 2.0, 1.0)]:
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': project.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                        'rate_type': 'percent', 'rate': rate, 'next_rate': next_rate})]})
project.write({'split_company_percent': 95.0, 'split_agency_percent': 0.0})
assert project.split_commission_percent == 5.0, project.split_commission_percent  # 3+2, Extra Commission not part of this
ok('setup: seller 3%%, manager 2%% (Commission pool = 5%%); manager also has Extra Commission 2%% '
   '(initial only), fully split to one recipient')

tmpl = env['product.template'].create({
    'name': 'Extra Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})
inv = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': seller.id,
})
inv.action_confirm()

struct = inv.commission_structure_ids.filtered(lambda s: s.payment_type_id == invest_pt)
extra_rows = struct.filtered(lambda s: s.is_extra_commission)
assert len(extra_rows) == 1 and extra_rows.employee_id == recip_manager and extra_rows.rate == 2.0, extra_rows
assert extra_rows.source_employee_id == manager, extra_rows.source_employee_id
ok('frozen structure: exactly 1 extra-commission row, paid to the RECIPIENT (2%%), audit-trailed to '
   'manager as source_employee_id — Year-1 only (no scope=every_year)')

Comm = env['commission.record']
invest_sale = Comm.search([('investment_record_id', '=', inv.id), ('stream_type', '=', 'invest_sale')])
extra_comm = Comm.search([('investment_record_id', '=', inv.id), ('stream_type', '=', 'extra_commission')])
by_emp_normal = {}
for c in invest_sale:
    by_emp_normal.setdefault(c.employee_id, 0.0)
    by_emp_normal[c.employee_id] += c.commission_amount
assert round(by_emp_normal.get(seller, 0.0), 2) == 3000.0, by_emp_normal
assert round(by_emp_normal.get(manager, 0.0), 2) == 2000.0, by_emp_normal
assert len(extra_comm) == 1
assert extra_comm.employee_id == recip_manager
assert manager not in extra_comm.mapped('employee_id'), 'manager must NEVER receive Extra Commission directly'
assert round(extra_comm.commission_amount, 2) == 2000.0, extra_comm.commission_amount  # 2% of 100000
assert extra_comm.commission_type == 'extra'
ok('manager earns 2000 (normal Commission pool, unchanged); the SEPARATE 2000 Extra Commission goes to '
   'the recipient, never to the manager — additive, not carved from the pool')

total_paid = sum(invest_sale.mapped('commission_amount')) + sum(extra_comm.mapped('commission_amount'))
assert round(total_paid, 2) == 7000.0, total_paid  # 5% pool (5000) + 2% extra (2000) = 7% of investment, EXCEEDS the 5% pool by design
ok('total payout (7000 = 7%% of 100000) genuinely exceeds the 5%% Commission pool — confirmed as intentional, not carved')

# ── Renewal year 2: Extra Commission (scope=initial) does NOT repeat ──
ren2 = inv.renewal_line_ids.filtered(lambda l: l.year_number == 2)
renewal2_extra = Comm.search([('renewal_line_id', '=', ren2.id), ('stream_type', '=', 'extra_commission')])
assert not renewal2_extra
ok('renewal year-2: Extra Commission (scope=initial) does NOT repeat — paid once only, as configured')

# ── Regression: every_year scope DOES repeat, still only to the recipient ──
recip_manager2 = env['hr.employee'].create({'name': 'Extra Manager EveryYear Recipient', 'job_id': job_manager.id, 'enable_commission': True})
manager2 = env['hr.employee'].create({
    'name': 'Extra Manager EveryYear', 'job_id': job_manager.id, 'enable_commission': True,
    'extra_commission_percent': 1.5, 'extra_commission_scope': 'every_year',
    'extra_commission_line_ids': [(0, 0, {'employee_id': recip_manager2.id, 'percent': 1.5})]})
seller2 = env['hr.employee'].create({
    'name': 'Extra Seller 2', 'job_id': job_seller.id, 'enable_commission': True,
    'parent_id': manager2.id})
inv2 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': seller2.id,
})
inv2.action_confirm()
extra_comm2_y1 = Comm.search([('investment_record_id', '=', inv2.id), ('stream_type', '=', 'extra_commission'),
                              ('renewal_line_id', '=', False)])
assert extra_comm2_y1.employee_id == recip_manager2, extra_comm2_y1.employee_id
assert round(extra_comm2_y1.commission_amount, 2) == 1500.0, extra_comm2_y1.commission_amount
ren2_v2 = inv2.renewal_line_ids.filtered(lambda l: l.year_number == 2)
extra_comm2_y2 = Comm.search([('renewal_line_id', '=', ren2_v2.id), ('stream_type', '=', 'extra_commission')])
assert len(extra_comm2_y2) == 1 and extra_comm2_y2.employee_id == recip_manager2
assert round(extra_comm2_y2.commission_amount, 2) == 1500.0, extra_comm2_y2.commission_amount
ok('scope=every_year: Extra Commission (1500) repeats at year 2 too — same rate, both years, always to the recipient')

# ── v19.0.2.1.35 fix: Year 2+ can use a DIFFERENT rate than Year 1 (real bug:
# Year 2 used to silently repeat the exact Year-1 rate forever, with no way
# to configure otherwise) ──
recip_manager_diff = env['hr.employee'].create({'name': 'Extra Manager DiffYear Recipient', 'job_id': job_manager.id, 'enable_commission': True})
manager_diff = env['hr.employee'].create({
    'name': 'Extra Manager DiffYear', 'job_id': job_manager.id, 'enable_commission': True,
    'extra_commission_percent': 2.0, 'extra_commission_renewal_percent': 5.0,
    'extra_commission_scope': 'every_year',
    'extra_commission_line_ids': [(0, 0, {'employee_id': recip_manager_diff.id, 'percent': 2.0, 'renewal_percent': 5.0})]})
seller_diff = env['hr.employee'].create({
    'name': 'Extra Seller DiffYear', 'job_id': job_seller.id, 'enable_commission': True,
    'parent_id': manager_diff.id})
inv_diff = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': seller_diff.id,
})
inv_diff.action_confirm()
diff_y1 = Comm.search([('investment_record_id', '=', inv_diff.id), ('stream_type', '=', 'extra_commission'),
                       ('renewal_line_id', '=', False)])
ren2_diff = inv_diff.renewal_line_ids.filtered(lambda l: l.year_number == 2)
diff_y2 = Comm.search([('renewal_line_id', '=', ren2_diff.id), ('stream_type', '=', 'extra_commission')])
assert round(diff_y1.commission_amount, 2) == 2000.0, diff_y1.commission_amount  # 2%% of 100000
assert round(diff_y2.commission_amount, 2) == 5000.0, diff_y2.commission_amount  # 5%% of 100000 — GENUINELY DIFFERENT
ok('FIX: Year 1 (2000 = 2%%) and Year 2 (5000 = 5%%) are genuinely different amounts now, not a silent '
   'copy of Year 1 — matches how Special Bonus and designation commission already work (rate vs next_rate). '
   'Zero-migration proof: manager2 just above (renewal_percent left unset) still repeated the exact Year-1 '
   'rate (1500 both years) — the fix only changes behavior for employees who explicitly configure a '
   'different Year 2+ rate.')

# ── Regression: employee with 0%% extra commission gets no extra row at all ──
manager3 = env['hr.employee'].create({
    'name': 'Extra Manager None', 'job_id': job_manager.id, 'enable_commission': True})
seller3 = env['hr.employee'].create({
    'name': 'Extra Seller 3', 'job_id': job_seller.id, 'enable_commission': True,
    'parent_id': manager3.id})
inv3 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': seller3.id,
})
inv3.action_confirm()
struct3 = inv3.commission_structure_ids.filtered(lambda s: s.is_extra_commission)
assert not struct3
ok('regression: employee with 0%% (default) Extra Commission gets no extra row at all')

# ── Core rule (v19.0.2.1.32): Extra Commission %% set but NO recipients ──
# means nobody is paid, not even this employee.
manager4 = env['hr.employee'].create({
    'name': 'Extra Manager No Recipients', 'job_id': job_manager.id, 'enable_commission': True,
    'extra_commission_percent': 3.0, 'extra_commission_scope': 'initial'})
seller4 = env['hr.employee'].create({
    'name': 'Extra Seller 4', 'job_id': job_seller.id, 'enable_commission': True,
    'parent_id': manager4.id})
assert 'NOT being paid' in manager4.extra_commission_lines_status, manager4.extra_commission_lines_status
inv4 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': seller4.id,
})
inv4.action_confirm()
struct4 = inv4.commission_structure_ids.filtered(lambda s: s.is_extra_commission)
extra_comm4 = Comm.search([('investment_record_id', '=', inv4.id), ('stream_type', '=', 'extra_commission')])
assert not struct4, struct4
assert not extra_comm4, extra_comm4
assert manager4.commission_balance == 0.0
ok('core rule: Extra Commission %% set (3%%) but no Recipients configured -> NO row created, '
   'manager4 receives NOTHING (not paid to self as a fallback)')

# ══════════════════ INSTALLMENT PLAN SIDE ══════════════════
partner.write({'phone': '01700000005', 'street': 'Extra Street'})
for job, rate in [(job_seller, 3.0), (job_manager, 2.0)]:
    rule = env['designation.commission.rule'].search([
        ('designation_level_id', '=', job.id), ('project_id', '=', project.id)], limit=1)
    rule.write({'commission_line_ids': [
        (0, 0, {'payment_type_id': book_pt.id, 'rate_type': 'percent', 'rate': rate})]})
tmpl_plan = env['product.template'].create({
    'name': 'Extra Plot', 'is_installment_product': True, 'list_price': 600000.0,
    'real_estate_project_id': project.id,
})
plan = env['installment.plan'].create({
    'partner_id': partner.id, 'employee_id': seller.id, 'project_id': project.id,
    'installment_months': 12, 'billing_date': 5,
    'product_line_ids': [(0, 0, {'product_id': tmpl_plan.product_variant_id.id,
                                 'quantity': 1, 'price_unit': 600000.0})],
})
plan.action_confirm()
plan_struct = plan.commission_structure_ids.filtered(lambda s: s.payment_type_id == book_pt and s.is_extra_commission)
assert len(plan_struct) == 1 and plan_struct.employee_id == recip_manager and plan_struct.rate == 2.0
assert plan_struct.source_employee_id == manager
ok('installment plan: same Extra Commission row frozen for the recipient (not manager) on the BOOK stream')

booked = env['mlm.commission.engine'].cascade_for_sale(plan, 'BOOK', 100000.0)
extra_plan_comm = booked.filtered(lambda c: c.stream_type == 'extra_commission')
assert len(extra_plan_comm) == 1 and extra_plan_comm.employee_id == recip_manager
assert round(extra_plan_comm.commission_amount, 2) == 2000.0, extra_plan_comm.commission_amount
normal_plan_comm = booked.filtered(lambda c: c.stream_type == 'booking')
assert round(sum(normal_plan_comm.mapped('commission_amount')), 2) == 5000.0  # 3%+2% of 100000
ok('installment plan BOOK payment: manager earns normal 2000 PLUS a separate 2000 Extra Commission paid '
   'to the recipient — additive, never to manager, both sides consistent')

env.cr.rollback()
print()
print('=== EXTRA COMMISSION TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
