# Functional test: royalty-driven commission approval + in-charge realtime (v19.0.2.0.24)
# Run on the scratch DB via odoo shell; rolls back at the end.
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
trail_pt = env['installment.payment.type'].search([('code', '=', 'INVEST_TRAIL')], limit=1)

job_se = env['hr.job'].create({'name': 'RA Sales Exec'})
e_se = env['hr.employee'].create({'name': 'RA Seller', 'job_id': job_se.id, 'enable_commission': True})
e_inch = env['hr.employee'].create({'name': 'RA Incharge'})
partner = env['res.partner'].create({'name': 'RA Investor'})

project = env['project.project'].create({
    'name': 'RA Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
env['designation.commission.rule'].create({
    'designation_level_id': job_se.id, 'project_id': project.id,
    'commission_line_ids': [
        # First Year Rate 8% / Next Year Rate 2% on the same INVEST line (issue #63 model)
        (0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': 8.0, 'next_rate': 2.0}),
    ]})
project.write({
    'split_company_percent': 85.0, 'split_agency_percent': 5.0,
    'split_commission_percent': 8.0,
    'incharge_type': 'percent', 'incharge_percent': 2.0,
    'renewal_incharge_percent': 1.0,
    'default_incharge_line_ids': [(0, 0, {'employee_id': e_inch.id, 'share_percent': 100.0})],
})
tmpl = env['product.template'].create({
    'name': 'RA Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 100000.0, 'investment_max_amount': 5000000.0,
})

# ── 1. REALTIME: onchange fills in-charge people + live preview ──
draft = env['investment.record'].new({'partner_id': partner.id})
draft.product_id = tmpl.product_variant_id
draft._onchange_product_id()
assert draft.incharge_line_ids and draft.incharge_line_ids[0].employee_id == e_inch
draft.amount = 1000000.0
assert draft.incharge_rate_preview == 2.0 and draft.incharge_renewal_rate_preview == 1.0
assert draft.incharge_pool_preview == 20000.0
ok('onchange shows project default in-charge people + live pool preview (2%% = 20000) before saving')

inv = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 1000000.0, 'duration_years': 3,
    'referrer_employee_id': e_se.id,
})
assert inv.incharge_line_ids.employee_id == e_inch
percents, source = inv._get_amount_split_percents()
config = inv._get_incharge_config()
assert percents['incharge'] == config.incharge_percent == 2.0
ok('split in-charge %% always equals the resolved in-charge config (project overrides product)')

inv.action_confirm()
Comm = env['commission.record']
all_comm = Comm.search([('investment_record_id', '=', inv.id)])
assert all_comm and all(c.state == 'pending' for c in all_comm)
renewal_comm = all_comm.filtered('renewal_line_id')
assert renewal_comm, 'the WHOLE tenure of renewal commissions must exist from confirm'
ok('confirm generates EVERY year of commissions (year-1 + all renewal years) as Pending')

inv.action_register_funding()
all_comm.invalidate_recordset()
assert all(c.state == 'pending' for c in all_comm), all_comm.mapped('state')
y1_only = all_comm.filtered(lambda c: not c.renewal_line_id)
sale_total = sum(y1_only.filtered(lambda c: c.stream_type == 'invest_sale').mapped('commission_amount'))
inch_total = sum(y1_only.filtered(lambda c: c.stream_type == 'incharge').mapped('commission_amount'))
assert (sale_total, inch_total) == (80000.0, 20000.0)
guard = False
try:
    with env.cr.savepoint():
        y1_only.filtered('employee_id')[:1].action_approve()
except ValidationError:
    guard = True
env.invalidate_all()
assert guard
ok('funding approves NOTHING (owner rule) — year-1 manual approval blocked until royalty paid')

# ── 2. GATE: renewal commissions blocked until backing royalty paid ──
# Realistic timeline: the year-1 royalty pays out at the same date the year-2
# renewal matures — both moved to yesterday, royalty still UNPAID.
roy1 = inv.royalty_line_ids.filtered(lambda l: l.active and l.state != 'cancelled').sorted('due_date')[:1]
roy1.write({'due_date': date.today() - timedelta(days=1)})
year2 = inv.renewal_line_ids.sorted('year_number')[:1]
year2.write({'due_date': date.today() - timedelta(days=1)})
env['investment.renewal.line'].cron_process_due_renewals()
y2 = Comm.search([('renewal_line_id', '=', year2.id)])
assert y2 and all(c.state == 'pending' for c in y2)
ok('renewal cron distributes year-2 commissions but they STAY Pending (royalty not paid)')

assert year2.unpaid_backing_count == 1, year2.unpaid_backing_count
assert '0 of 1 paid' in year2.backing_progress, year2.backing_progress
ok('renewal line shows how many royalty payments are left before the year approves (1 left)')

guard = False
try:
    with env.cr.savepoint():
        y2.filtered('employee_id')[:1].action_approve()
except ValidationError:
    guard = True
env.invalidate_all()
assert guard
ok('ISSUE 61: manual approval of a renewal commission is BLOCKED while its royalty is unpaid')

# ── 3. Royalty YEAR-1 payment -> year-1 commissions only ──
roy1.action_create_withdrawal_payment()
assert roy1.state == 'paid' and roy1.payment_move_id.state == 'posted'
y1_only.invalidate_recordset()
emp_y1 = y1_only.filtered('employee_id')
assert all(c.state == 'approved' for c in emp_y1), emp_y1.mapped('state')
assert all(c.royalty_line_id == roy1 for c in emp_y1)
assert emp_y1 <= roy1.commission_record_ids
ok('royalty YEAR-1 paid -> YEAR-1 sale + in-charge commissions approved + linked to that royalty line')

y2.invalidate_recordset()
emp_y2 = y2.filtered('employee_id')
assert all(c.state == 'pending' for c in emp_y2), emp_y2.mapped('state')
year2.invalidate_recordset()
assert year2.unpaid_backing_count == 1 and '0 of 1 paid' in year2.backing_progress
ok('year-2 commissions STAY Pending: they belong to royalty YEAR 2 (counter: 1 left)')

investor_row = roy1.commission_record_ids.filtered(lambda c: not c.employee_id)
assert investor_row and investor_row.commission_amount == roy1.expected_amount
ok('investor royalty record still created for the full expected amount')

assert investor_row.commission_type == 'investor_royalty', investor_row.commission_type
ok('investor royalty record is labeled Investor Royalty, not Direct Sales (v19.0.2.0.32)')

# ── 3b. Royalty Withdraw: posting accrues to the investor balance ──
payable_id = int(ICP.get_param('installment_management.investor_royalty_payable_account_id'))
pay_lines = roy1.payment_move_id.line_ids.filtered(lambda l: l.account_id.id == payable_id)
assert pay_lines and abs(pay_lines.credit - roy1.expected_amount) < 0.01
assert pay_lines.partner_id == partner
ok('royalty posting credits Investor Royalty Payable (partner-tagged) — no direct cash out')

partner.invalidate_recordset()
assert partner.royalty_ready == roy1.expected_amount, partner.royalty_ready
assert partner.royalty_periods_remaining == 2
ok('investor balance page: ready %.2f, 2 royalty periods remaining' % partner.royalty_ready)

wd_guard = False
try:
    with env.cr.savepoint():
        env['investment.royalty.withdrawal'].create({
            'partner_id': partner.id, 'amount': roy1.expected_amount + 1,
        }).action_pay()
except UserError:
    wd_guard = True
env.invalidate_all()
assert wd_guard
ok('withdrawing more than the ready balance is blocked')

roy_wd = env['investment.royalty.withdrawal'].create({
    'partner_id': partner.id, 'amount': roy1.expected_amount,
})
roy_wd.action_pay()
assert roy_wd.state == 'paid' and roy_wd.payment_move_id.state == 'posted'
wd_debit = sum(roy_wd.payment_move_id.line_ids.filtered(
    lambda l: l.account_id.id == payable_id).mapped('debit'))
assert abs(wd_debit - roy1.expected_amount) < 0.01
partner.invalidate_recordset()
assert partner.royalty_ready == 0.0, partner.royalty_ready
ok('Royalty Withdrawal pays out: Dr Investor Royalty Payable / Cr bank; ready balance back to 0')

# ── 4. Idempotency: retry never duplicates ──
count_before = len(roy1.commission_record_ids)
roy1.action_create_withdrawal_payment()
assert len(roy1.commission_record_ids) == count_before
assert len(roy1.accounting_move_ids) == 1
ok('repeated Post Royalty Payment: no duplicate moves or commissions')

# ── 4b. Royalty YEAR-2 payment -> year-2 commissions ──
roy2 = inv.royalty_line_ids.filtered(
    lambda l: l.active and l.state not in ('paid', 'cancelled') and l.year_number == 2)
roy2.action_create_withdrawal_payment()   # manager may post early (due date in the future)
y2.invalidate_recordset()
emp_y2 = y2.filtered('employee_id')
assert all(c.state == 'approved' for c in emp_y2), emp_y2.mapped('state')
assert all(c.royalty_line_id == roy2 for c in emp_y2)
renew_total = sum(emp_y2.filtered(lambda c: c.stream_type == 'invest_renewal').mapped('commission_amount'))
inch2_total = sum(emp_y2.filtered(lambda c: c.stream_type == 'incharge').mapped('commission_amount'))
assert (renew_total, inch2_total) == (20000.0, 10000.0), (renew_total, inch2_total)
year2.invalidate_recordset()
assert year2.unpaid_backing_count == 0 and '1 of 1 paid' in year2.backing_progress
ok('royalty YEAR-2 paid (manager early-post) -> YEAR-2 employee (20000) + in-charge (10000) approved, linked to that line')

# ── 5. Later years: generated up front but still gated ──
year3 = inv.renewal_line_ids.filtered(lambda l: l.year_number == 3)
y3_comm = Comm.search([('renewal_line_id', '=', year3.id), ('employee_id', '!=', False)])
assert y3_comm and all(c.state == 'pending' for c in y3_comm), y3_comm.mapped('state')
future_royalties = inv.royalty_line_ids.filtered(lambda l: l.active and l.state not in ('paid', 'cancelled'))
assert future_royalties, 'expected unpaid future royalty periods'
ok('year-3 commissions already exist (generated at confirm) but stay Pending until their royalties pay')

# ── 6. Context pollution: confirm/fund from a create-form action ──
# The dashboard "Investment Plan" button (and any act_window with
# default_state='draft') leaks default_* into the confirmation cascade;
# royalty/renewal lines have no 'draft' state and used to crash (RPC_ERROR
# ValueError: Wrong value for investment.royalty.line.state: 'draft').
inv2 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 200000.0, 'duration_years': 3,
    'referrer_employee_id': e_se.id,
})
inv2.with_context(default_state='draft').action_confirm()
assert inv2.state == 'confirmed' and inv2.royalty_line_ids
inv2.with_context(default_state='draft').action_register_funding()
assert inv2.state == 'active'
ok('confirm + funding survive a polluted default_state context (dashboard create button)')

# ── 7. PARTIAL year: several royalty periods per year ──
# Owner rule: "2 royalty in a year, employee gets the TOTAL year commission —
# partial status before approve". 6-month interval → 2 periods per year.
project.write({'royalty_interval_value': 6, 'royalty_interval_unit': 'months'})
inv3 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 500000.0, 'duration_years': 3,
    'referrer_employee_id': e_se.id,
})
inv3.action_confirm()
inv3.action_register_funding()
year2_3 = inv3.renewal_line_ids.sorted('year_number')[:1]
own = year2_3._get_backing_royalty_lines(own_only=True).sorted('due_date')
prior = (year2_3._get_backing_royalty_lines() - own).sorted('due_date')
assert len(own) == 2 and len(prior) == 2, (len(own), len(prior))
assert year2_3.backing_status == 'waiting' and year2_3.unpaid_backing_count == 2
ok('6-month royalty: commission year 2 waits for its OWN two year-2 periods (year-1 periods are separate)')

for p in prior:
    p.action_create_withdrawal_payment()   # pay both year-1 periods (manager early-post)
year2_3.invalidate_recordset()
assert year2_3.backing_status == 'waiting' and year2_3.unpaid_backing_count == 2
y1_inv3 = Comm.search([
    ('investment_record_id', '=', inv3.id), ('renewal_line_id', '=', False),
    ('employee_id', '!=', False)])
assert all(c.state == 'approved' for c in y1_inv3), y1_inv3.mapped('state')
ok('both year-1 periods paid -> inv3 year-1 commissions approved; year-2 still Waiting (its own periods unpaid)')

own[0].action_create_withdrawal_payment()
year2_3.invalidate_recordset()
assert year2_3.backing_status == 'partial' and year2_3.unpaid_backing_count == 1
y2_3 = Comm.search([('renewal_line_id', '=', year2_3.id)])
emp_partial = y2_3.filtered('employee_id')
assert emp_partial and all(c.state == 'partial' for c in emp_partial), emp_partial.mapped('state')
ok('first YEAR-2 period paid -> year-2 commissions show PARTIAL (1 of 2), not approved yet')

guard = False
try:
    with env.cr.savepoint():
        emp_partial[:1].action_approve()
except ValidationError:
    guard = True
env.invalidate_all()
assert guard
ok('a Partial commission still cannot be approved manually before the year completes')

own[1].action_create_withdrawal_payment()
year2_3.invalidate_recordset()
assert year2_3.backing_status == 'complete' and year2_3.unpaid_backing_count == 0
y2_3 = Comm.search([('renewal_line_id', '=', year2_3.id)])
emp_y2_3 = y2_3.filtered('employee_id')
assert emp_y2_3 and all(c.state == 'approved' for c in emp_y2_3)
renew_amt = sum(emp_y2_3.filtered(lambda c: c.stream_type == 'invest_renewal').mapped('commission_amount'))
assert renew_amt == 10000.0, renew_amt  # FULL year 2% of 500000, not a per-period fraction
assert all(c.royalty_line_id in own for c in emp_y2_3)
ok('second YEAR-2 period paid -> Year Paid: FULL-year commission (10000, not half) approved + linked to a year-2 royalty line')

# ── 7. EXTRA-YEAR REGRESSION (v31): implementation delay must NOT add a renewal year ──
# Pritom's export: 15-day implementation delay pushed end_date past the last
# funding-anchored due date, generating a year-4 renewal on a 3-year royalty
# tenure — commissions no royalty payment could ever approve.
inv4 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 3,
    'referrer_employee_id': e_se.id,
    'implementation_duration': 15, 'implementation_duration_unit': 'days',
})
inv4.action_confirm()
roy_years4 = sorted(set(inv4.royalty_line_ids.filtered(
    lambda l: l.state != 'cancelled').mapped('year_number')))
ren_years4 = sorted(inv4.renewal_line_ids.filtered(
    lambda l: l.state != 'cancelled').mapped('year_number'))
assert roy_years4 == [1, 2, 3], roy_years4
assert ren_years4 == [2, 3], ren_years4
ok('15-day implementation delay: renewal years == [2, 3] on a 3-year tenure (no phantom year 4)')
orphans = Comm.search([('investment_record_id', '=', inv4.id), ('renewal_line_id', '!=', False)]).filtered(
    lambda c: c.renewal_line_id.year_number > 3)
assert not orphans
ok('no commission record exists for a year beyond the royalty schedule')

env.cr.rollback()
print()
print('=== ROYALTY APPROVAL TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
