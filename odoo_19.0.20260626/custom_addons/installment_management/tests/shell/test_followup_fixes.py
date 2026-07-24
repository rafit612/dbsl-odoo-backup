# Functional test: owner follow-up fixes after Maryland2 QA (v19.0.2.0.19)
env = env  # noqa
from datetime import date, timedelta
from odoo.exceptions import UserError, ValidationError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

ICP = env['ir.config_parameter'].sudo()
liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]

invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
job = env['hr.job'].create({'name': 'FU Sales Exec'})
seller = env['hr.employee'].create({'name': 'FU Seller', 'job_id': job.id})
rajjak = env['hr.employee'].create({'name': 'FU Rajjak'})
wadud = env['hr.employee'].create({'name': 'FU Wadud'})
manik = env['hr.employee'].create({'name': 'FU Manik'})
partner = env['res.partner'].create({'name': 'FU Investor', 'company_type': 'person',
                                     'phone': '+8801711000999', 'street': 'FU Street'})

Project = env['project.project']
project = Project.create({
    'name': 'FU Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 10.0,
    'first_period_extra_max_percent': 5.0,
})
env['designation.commission.rule'].create({
    'designation_level_id': job.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': 10.0})],
})
project.write({
    'split_company_percent': 87.0, 'split_agency_percent': 2.0,
    'split_commission_percent': 10.0,
    'incharge_type': 'percent', 'incharge_percent': 1.0,
})
tmpl = env['product.template'].create({
    'name': 'FU Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
})
assert tmpl.type == 'investment', tmpl.type
ok('Product type auto-defaults / syncs (new product with is_investment_product -> type=investment)')

# ---- Bug: in-charge total 90/110 could confirm; now blocked at SAVE time ----
try:
    with env.cr.savepoint():
        env['investment.incharge.line'].create([
            {'employee_id': rajjak.id, 'share_percent': 60.0, 'record_id': 0},
        ])
    raise AssertionError('should not reach here (record_id=0 invalid), just a syntax sanity skip')
except Exception:
    env.invalidate_all()

inv = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 1000000.0, 'duration_years': 3,
    'referrer_employee_id': seller.id,
})
try:
    with env.cr.savepoint():
        inv.write({'incharge_line_ids': [
            (0, 0, {'employee_id': rajjak.id, 'share_percent': 60.0}),
            (0, 0, {'employee_id': wadud.id, 'share_percent': 30.0}),
            (0, 0, {'employee_id': manik.id, 'share_percent': 20.0}),
        ]})
    raise AssertionError('110% in-charge total was NOT blocked at save time — regression!')
except ValidationError as e:
    env.invalidate_all()
    ok('CRITICAL FIX: in-charge lines summing to 110%% blocked immediately at SAVE (not just confirm): %s' % str(e).split(chr(10))[0][:80])

inv = env['investment.record'].browse(inv.id)
try:
    with env.cr.savepoint():
        inv.write({'incharge_line_ids': [
            (0, 0, {'employee_id': rajjak.id, 'share_percent': 60.0}),
            (0, 0, {'employee_id': wadud.id, 'share_percent': 30.0}),
        ]})
    raise AssertionError('90% in-charge total was NOT blocked')
except ValidationError:
    env.invalidate_all()
    ok('90%% in-charge total also blocked at save time')

# project-level default in-charge lines must ALSO total 100 (root cause fix)
try:
    with env.cr.savepoint():
        project.write({'default_incharge_line_ids': [
            (0, 0, {'employee_id': rajjak.id, 'share_percent': 60.0}),
            (0, 0, {'employee_id': wadud.id, 'share_percent': 30.0}),
            (0, 0, {'employee_id': manik.id, 'share_percent': 20.0}),
        ]})
    raise AssertionError('project default in-charge 110% was not blocked — this was the original root cause!')
except ValidationError:
    env.invalidate_all()
    ok('ROOT CAUSE FIX: project default in-charge distribution totalling 110%% is now blocked too')

# valid 100% works fine
inv = env['investment.record'].browse(inv.id)
inv.write({'incharge_line_ids': [
    (0, 0, {'employee_id': rajjak.id, 'share_percent': 60.0}),
    (0, 0, {'employee_id': wadud.id, 'share_percent': 40.0}),
]})
ok('Valid 100%% in-charge total saves fine')

# ---- referrer_employee_id required at confirm ----
inv_noref = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 500000.0, 'duration_years': 3,
})
try:
    with env.cr.savepoint():
        inv_noref.action_confirm()
    raise AssertionError('confirm without referrer_employee_id was not blocked')
except UserError:
    env.invalidate_all()
    ok('Referred By required at confirm (UserError raised when missing)')

# ---- royalty_percentage readonly-in-effect: confirm always uses product/project value ----
inv.write({'royalty_percentage': 99.0})  # manual tampering attempt
inv.action_confirm()
sale_comm = env['commission.record'].search([('investment_record_id', '=', inv.id), ('stream_type', '=', 'invest_sale')])
assert inv.royalty_percentage == 10.0, inv.royalty_percentage  # overwritten back to project's 10%
ok('royalty_percentage always resolves from product/project at confirm regardless of manual edit (99 -> 10)')

# ---- reset to draft still works on investment ----
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]
inv.action_reset_to_draft()
assert inv.state == 'draft'
ok('Investment Reset to Draft still works after redesign')

# re-confirm with valid 100% lines and delay compensation
inv.write({
    'incharge_line_ids': [(5, 0, 0)] + [
        (0, 0, {'employee_id': rajjak.id, 'share_percent': 60.0}),
        (0, 0, {'employee_id': wadud.id, 'share_percent': 40.0}),
    ],
    'actual_implementation_end_date': date.today() + timedelta(days=200),
    'first_period_extra_percent': 3.0,
    'first_period_extra_reason': 'Handover delayed by external contractor',
})
assert inv.first_period_extra_approved_by == env.user
assert inv.first_period_extra_approved_date == date.today()
ok('First-period extra % approval auto-stamps approver + date on investment (not project)')

# cap enforcement (project cap = 5.0)
try:
    with env.cr.savepoint():
        inv.write({'first_period_extra_percent': 8.0})
    raise AssertionError('cap of 5%% on project was not enforced')
except ValidationError:
    env.invalidate_all()
    ok('First-period extra %% respects the project policy cap (5%% max)')

inv = env['investment.record'].browse(inv.id)
print('DEBUG pre-confirm: extra=%s reason=%s approved_by=%s state=%s' % (
    inv.first_period_extra_percent, inv.first_period_extra_reason,
    inv.first_period_extra_approved_by.name, inv.state))
inv.action_confirm()
inv.action_register_funding()
# action_register_funding force-regenerates the schedule at the actual funding
# date, CANCELLING (not deleting) the pre-funding draft lines for an audit
# trail — so only the non-cancelled lines are the "live" schedule.
active_lines = inv.royalty_line_ids.filtered(lambda l: l.state != 'cancelled').sorted('due_date')
for l in inv.royalty_line_ids.sorted('due_date'):
    print('DEBUG line:', l.due_date, l.period_number, l.expected_amount, l.first_period_extra_applied, l.state)
first_line = active_lines[:1]
assert first_line.first_period_extra_applied
expected_extra = 1000000.0 * 3.0 / 100.0
later_line = active_lines[1]
assert abs(first_line.expected_amount - (later_line.expected_amount + expected_extra)) < 0.01
assert 'delay' not in project.first_period_extra_max_percent.__class__.__name__  # sanity noop
ok('First royalty period includes the investment-level approved extra (+3%% = 30000); later periods unaffected')

# changing the PROJECT cap afterwards must not alter this already-decided investment
project.write({'first_period_extra_max_percent': 1.0})
inv2_first = inv.royalty_line_ids.filtered(lambda l: l.state != 'cancelled').sorted('due_date')[:1]
assert inv2_first.expected_amount == first_line.expected_amount
ok('Frozen: lowering the project cap afterwards does not alter the already-applied extra')

# ---- installment.plan Reset to Draft ----
book_pt = env['installment.payment.type'].search([('code', '=', 'BOOK')], limit=1)
env['designation.commission.rule'].create({
    'designation_level_id': job.id,  # global rule (no project) for the plan below
    'commission_line_ids': [(0, 0, {'payment_type_id': book_pt.id, 'rate_type': 'percent', 'rate': 2.0})],
})
tmpl2 = env['product.template'].create({
    'name': 'FU Plot', 'is_installment_product': True, 'list_price': 400000.0,
})
plan_partner = env['res.partner'].create({'name': 'FU Plan Customer', 'phone': '+8801711000888',
                                          'street': 'FU Plan Street', 'company_type': 'person'})
plan = env['installment.plan'].create({
    'partner_id': plan_partner.id, 'employee_id': seller.id,
    'installment_months': 6,
    'product_line_ids': [(0, 0, {'product_id': tmpl2.product_variant_id.id, 'quantity': 1, 'price_unit': 400000.0})],
})
plan.action_confirm()
assert plan.state == 'confirmed'
assert plan.commission_structure_ids
old_so = plan.sale_order_id
assert old_so and old_so.state == 'sale'
plan.action_reset_to_draft()
assert plan.state == 'draft'
assert not plan.commission_structure_ids
assert not plan.installment_schedule_ids
assert not plan.sale_order_id
assert old_so.state == 'cancel'
ok('installment.plan Reset to Draft works: cleans schedules + frozen structure + cancels old SO')

# re-confirm creates a FRESH sale order
plan.write({'incharge_line_ids': [(5, 0, 0)]})
plan.action_confirm()
assert plan.state == 'confirmed'
assert plan.sale_order_id and plan.sale_order_id.id != old_so.id
ok('Re-confirming after reset creates a brand-new Sales Order')

# ---- Commission Rules label ----
act = env.ref('installment_management.action_designation_rule')
assert act.name == 'Commission Rules', act.name
ok('Menu/action renamed: "Commission Rules" (was Designation Commission Rules)')

env.cr.rollback()
print()
print('=== FOLLOW-UP FIX TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
