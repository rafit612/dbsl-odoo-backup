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
# SB is NOT on product/project — company+agency+commission+incharge = 100.
project.write({
    'split_company_percent': 90.0, 'split_agency_percent': 5.0,
    'split_commission_percent': 5.0,
})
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

env.cr.rollback()
print()
print('=== SPECIAL BONUS TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
