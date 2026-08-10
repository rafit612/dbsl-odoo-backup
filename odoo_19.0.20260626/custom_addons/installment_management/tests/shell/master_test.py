# MASTER FUNCTIONAL TEST — installment_management, end-to-end, both sides.
# Runs on the scratch DB and rolls back at the end.
env = env  # noqa
import base64
from datetime import date, timedelta
from odoo.exceptions import UserError, ValidationError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

ICP = env['ir.config_parameter'].sudo()
liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
ICP.set_param('installment_management.commission_deduction_percent', '12.5')
ICP.set_param('installment_management.min_withdrawal_amount', '1.0')
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]

invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
trail_pt = env['installment.payment.type'].search([('code', '=', 'INVEST_TRAIL')], limit=1)
book_pt = env['installment.payment.type'].search([('code', '=', 'BOOK')], limit=1)
install_pt = env['installment.payment.type'].search([('code', '=', 'INSTALL')], limit=1)
assert invest_pt and trail_pt and book_pt and install_pt
ok('payment types INVEST/INVEST_TRAIL/BOOK/INSTALL exist')

# ═══ Shared org: 3-level chain ═══
job_se = env['hr.job'].create({'name': 'MT Sales Exec'})
job_mgr = env['hr.job'].create({'name': 'MT Manager'})
job_dir = env['hr.job'].create({'name': 'MT Director'})
e_dir = env['hr.employee'].create({'name': 'MT Director Emp', 'job_id': job_dir.id})
e_mgr = env['hr.employee'].create({'name': 'MT Manager Emp', 'job_id': job_mgr.id, 'parent_id': e_dir.id})
e_se = env['hr.employee'].create({'name': 'MT Seller Emp', 'job_id': job_se.id, 'parent_id': e_mgr.id, 'enable_commission': True})
e_inch = env['hr.employee'].create({'name': 'MT Incharge Emp'})

partner = env['res.partner'].create({
    'name': 'MT Customer', 'company_type': 'person',
    'phone': '+8801711123456', 'street': 'MT Street 1, Dhaka',
})

# ═══ INVESTMENT SIDE ═══
project = env['project.project'].create({
    'name': 'MT Invest Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
Rule = env['designation.commission.rule']
rule_se = Rule.create({'designation_level_id': job_se.id, 'project_id': project.id,
    'commission_line_ids': [
        # First Year 6% / Next Year 2% on the same INVEST line (issue #63 model)
        (0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': 6.0, 'next_rate': 2.0}),
        (0, 0, {'payment_type_id': book_pt.id, 'rate_type': 'percent', 'rate': 3.0}),
        (0, 0, {'payment_type_id': install_pt.id, 'rate_type': 'percent', 'rate': 1.0}),
    ]})
Rule.create({'designation_level_id': job_mgr.id, 'project_id': project.id,
    'commission_line_ids': [
        (0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': 2.0}),
        (0, 0, {'payment_type_id': book_pt.id, 'rate_type': 'percent', 'rate': 1.0}),
    ]})
se_invest_line = rule_se.commission_line_ids.filtered(lambda l: l.payment_type_id.id == invest_pt.id)
ok('designation rules created (SE 6% + MGR 2% = 8% INVEST)')

project.write({
    'split_company_percent': 85.0, 'split_agency_percent': 5.0,
    'split_commission_percent': 8.0,
    'incharge_type': 'percent', 'incharge_percent': 2.0,
    'renewal_incharge_percent': 1.0,
})
ok('100% equation accepted: 85+5+8+2=100')

# v19.0.2.1.5: the designation-rule-vs-Commission% match is NO LONGER checked
# from the project/product side at all (Commission % is a computed field that
# always self-rebalances the 100% total, and blocking project saves on a
# DIFFERENT screen's state forced a specific edit order the owner didn't want).
# Editing Company alone therefore now succeeds outright — Commission silently
# rebalances to 3 (100-90-5-2-0), and the mismatch against the still-8%
# designation rules only shows as an INFORMATIONAL status, never blocking.
project.write({'split_company_percent': 90.0})
assert project.split_commission_percent == 3.0, project.split_commission_percent
assert project.designation_commission_total == 8.0, project.designation_commission_total
assert '8.0' in project.designation_commission_status and 'ABOVE' in project.designation_commission_status
ok('project save NEVER blocks on designation mismatch anymore (90+5+3+2=100 accepted); '
   'shown only as an informational status (rules 8%% vs Commission 3%%)')
project.write({'split_company_percent': 85.0})  # restore 85+5+8+2=100 for the rest of the test
assert project.split_commission_percent == 8.0

# guard: buckets over-committed (before Commission) still breaks the 100% total
# — this is the ONE case that still blocks a project/product save: the other
# four buckets alone already exceed 100 (Commission floors at 0).
try:
    with env.cr.savepoint():
        project.write({'split_company_percent': 95.0, 'split_agency_percent': 5.0,
                       'incharge_percent': 2.0})
    raise AssertionError('over-committed guard failed')
except ValidationError:
    env.invalidate_all()
    ok('equation guard blocks over-committed buckets (95+5+2=102, Commission clamped to 0, total 102 != 100)')

# v19.0.2.1.28: the designation-rule-vs-Commission% match is NEVER blocking
# anywhere anymore, on EITHER side (owner's explicit instruction: "remove
# flag option... don't block them, just softwarning"). Editing a designation
# commission line that desyncs an affected project's total now succeeds too
# — the mismatch only shows up in the informational status, same as the
# project-side case above.
se_invest_line.write({'rate': 7.0})
assert project.designation_commission_total == 9.0, project.designation_commission_total
assert '9.0' in project.designation_commission_status and 'ABOVE' in project.designation_commission_status
ok('editing a DESIGNATION RULE line that desyncs a project (SE 6->7, total 9 vs Commission 8) '
   'is NEVER blocked anymore — informational status only')
se_invest_line.write({'rate': 6.0})  # restore for the rest of the test

tmpl = env['product.template'].create({
    'name': 'MT Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 100000.0, 'investment_max_amount': 5000000.0,
})

# guard: min/max investment
try:
    with env.cr.savepoint():
        env['investment.record'].create({
            'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
            'project_id': project.id, 'amount': 50000.0, 'duration_years': 3})
    raise AssertionError('min amount guard failed')
except (UserError, ValidationError):
    env.invalidate_all()
    ok('investment min-amount guard blocks 50000 < 100000')

inv = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 1000000.0, 'duration_years': 3,
    'referrer_employee_id': e_se.id,
    'incharge_line_ids': [(0, 0, {'employee_id': e_inch.id, 'share_percent': 100.0})],
})
inv.action_confirm()
assert inv.state == 'confirmed'
snap = inv.commission_structure_ids
assert snap, 'no snapshot'
trail_snap = snap.filtered(lambda row: row.payment_type_id == trail_pt)
assert trail_snap and all(row.year_number == 2 and row.repeat_from_year for row in trail_snap)
ok('investment confirmed; static Year-2-onward commission structure frozen (%d rows)' % len(snap))

Comm = env['commission.record']
sale = Comm.search([('investment_record_id', '=', inv.id), ('stream_type', '=', 'invest_sale')])
assert sum(sale.mapped('commission_amount')) == 80000.0, sale.mapped('commission_amount')
assert all(c.deduction_percent == 12.5 for c in sale)
ok('sale commission 80000 (6%+2%), 12.5% deduction frozen on every record')

inc = Comm.search([('investment_record_id', '=', inv.id), ('stream_type', '=', 'incharge'),
                   ('renewal_line_id', '=', False)])
assert sum(inc.mapped('commission_amount')) == 20000.0 and inc.employee_id == e_inch
ok('in-charge 20000 (2%) to the single 100% in-charge line')

# idempotency: confirm-time generators (incl. full-tenure renewal records) do not duplicate
before_count = Comm.search_count([('investment_record_id', '=', inv.id)])
inv._cascade_investment_sale_commission()
inv._cascade_incharge_commission()
inv._generate_renewal_schedule()
inv._distribute_all_renewal_commissions()
assert Comm.search_count([('investment_record_id', '=', inv.id)]) == before_count
ok('idempotency: re-running cascades creates nothing new')

inv.action_register_funding()
assert inv.receipt_move_id and inv.receipt_move_id.state == 'posted'
split = env['investment.amount.split'].search([
    ('investment_record_id', '=', inv.id), ('split_type', '=', 'initial')])
assert (split.company_amount, split.agency_amount, split.commission_amount,
        split.incharge_amount) == (850000.0, 50000.0, 80000.0, 20000.0)
ok('funding posted; initial split 850000/50000/80000/20000')

# guard: double funding blocked
try:
    with env.cr.savepoint():
        inv.action_register_funding()
    raise AssertionError('double funding allowed')
except UserError:
    env.invalidate_all()
    ok('double funding blocked')

assert inv.state == 'active'

# royalty: force a line due and run the cron path
roy = inv.royalty_line_ids.sorted('due_date')[:1]
roy.write({'due_date': date.today() - timedelta(days=1)})
env['investment.royalty.line'].cron_process_due_royalties()
roy_comm = Comm.search([('royalty_line_id', '=', roy.id)])
assert roy_comm and roy.state == 'paid'
assert roy.payment_move_id and roy.payment_move_id.state == 'posted'
investor_row = roy_comm.filtered(lambda c: not c.employee_id)
assert investor_row.commission_amount == roy.expected_amount
ok('royalty cron posted payment and distributed line; investor gets full expected_amount %.2f' % roy.expected_amount)

# renewal: force year-2 due and run cron
year2 = inv.renewal_line_ids.sorted('year_number')[:1]
year2.write({'due_date': date.today() - timedelta(days=1)})
env['investment.renewal.line'].cron_process_due_renewals()
y2 = Comm.search([('renewal_line_id', '=', year2.id)])
assert year2.state == 'due'
assert sum(y2.filtered(lambda c: c.stream_type == 'invest_renewal').mapped('commission_amount')) == 20000.0
assert sum(y2.filtered(lambda c: c.stream_type == 'incharge').mapped('commission_amount')) == 10000.0
adj = env['investment.amount.split'].search([
    ('investment_record_id', '=', inv.id), ('split_type', '=', 'renewal_adjustment'),
    ('year_number', '=', 2)])
assert adj.company_amount == 70000.0, adj.company_amount  # (80000+20000)-(20000+10000)
assert (adj.renewal_designation_paid, adj.renewal_incharge_paid) == (20000.0, 10000.0)
assert (adj.renewal_designation_saved, adj.renewal_incharge_saved) == (60000.0, 10000.0)
ok('renewal cron: year-2 paid 30000; 70000 retained by company with structured breakdown')

# Year 3 must repeat the SAME frozen Year-2 structure even after live changes.
invest_line = env['designation.commission.line'].search([
    ('rule_id.designation_level_id', '=', job_se.id),
    ('payment_type_id', '=', invest_pt.id),
], limit=1)
invest_line.next_rate = 0.25
project.renewal_incharge_percent = 0.25
e_se.job_id = job_dir.id
year3 = inv.renewal_line_ids.filtered(lambda line: line.year_number == 3)
year3.write({'due_date': date.today() - timedelta(days=1)})
env['investment.renewal.line'].cron_process_due_renewals()
y3 = Comm.search([('renewal_line_id', '=', year3.id)])
assert sum(y3.filtered(lambda c: c.stream_type == 'invest_renewal').mapped('commission_amount')) == 20000.0
assert sum(y3.filtered(lambda c: c.stream_type == 'incharge').mapped('commission_amount')) == 10000.0
adj3 = env['investment.amount.split'].search([
    ('investment_record_id', '=', inv.id), ('split_type', '=', 'renewal_adjustment'),
    ('year_number', '=', 3)])
assert adj3.company_amount == 70000.0
ok('year-3 repeats frozen Year-2 structure despite promotion and live rule changes')
e_se.job_id = job_se.id  # restore for the installment-side tests below

# ═══ WITHDRAWAL + ACCOUNTING ═══
# Year-1 commissions approve only when the year-1 royalty payment is posted
# (v19.0.2.0.29 owner rule) — that happened in the royalty-cron step above.
sale_l0 = sale.filtered(lambda c: c.cascade_level == 0)
assert all(c.state == 'approved' for c in sale | inc), (sale | inc).mapped('state')
ok('year-1 sale + in-charge commissions approved by the year-1 royalty payment (not funding)')
# Owner mapping: royalty year N payment releases the year-N commissions.
# Pay royalty years 2 and 3, then y2 + y3 renewals must be approved and the
# SE balance is 60000 sale + 20000 + 20000 renewals = 100000 gross, 87500 net.
for yr in (2, 3):
    royN = inv.royalty_line_ids.filtered(
        lambda l: l.active and l.state not in ('paid', 'cancelled') and l.year_number == yr)
    royN.write({'due_date': date.today() - timedelta(days=1)})
    royN.action_create_withdrawal_payment()
assert all(c.state == 'approved' for c in (y2 | y3).filtered('employee_id')), (y2 | y3).mapped('state')
ok('royalty years 2 and 3 paid -> year-2 and year-3 renewal commissions approved')
wd = env['commission.withdrawal'].create({
    'employee_id': e_se.id, 'withdrawal_type': 'full', 'withdrawal_amount': 1.0})
assert wd.available_balance == 87500.0, wd.available_balance  # 100000 gross - 12.5%
wd.withdrawal_amount = wd.available_balance
wd.action_submit()
e_se.work_contact_id = env['res.partner'].create({'name': 'MT Seller Contact'}).id
wd.action_approve()
move = wd.invoice_id
gross = sum(move.line_ids.filtered(lambda l: l.debit > 0).mapped('debit'))
ret = sum(move.line_ids.filtered(lambda l: 'Retention' in (l.account_id.name or '')).mapped('credit'))
assert (gross, ret) == (100000.0, 12500.0), (gross, ret)
ok('withdrawal invoice: Dr 100000 gross / Cr 12500 retention / net 87500')

pdf, _t = env.ref('installment_management.action_report_commission_withdrawal')._render_qweb_pdf(
    'installment_management.report_commission_withdrawal', wd.ids)
assert pdf[:4] == b'%PDF'
ok('withdrawal slip PDF renders')

# ═══ INSTALLMENT SIDE ═══
tmpl2 = env['product.template'].create({
    'name': 'MT Plot', 'is_installment_product': True, 'list_price': 600000.0,
    'incharge_type': 'percent', 'incharge_percent': 1.0,
})
plan = env['installment.plan'].create({
    'partner_id': partner.id, 'employee_id': e_se.id,
    'project_id': project.id,
    'installment_months': 12, 'billing_date': 5,
    'product_line_ids': [(0, 0, {'product_id': tmpl2.product_variant_id.id,
                                 'quantity': 1, 'price_unit': 600000.0})],
    'incharge_line_ids': [(0, 0, {'employee_id': e_inch.id, 'share_percent': 100.0})],
})
plan.action_confirm()
assert plan.state == 'confirmed'
assert plan.installment_schedule_ids, 'no schedules generated'
assert plan.incharge_rate == 2.0, plan.incharge_rate  # project 2% overrides product 1%
assert plan.commission_structure_ids, 'plan snapshot missing'
ok('plan confirmed: %d schedules, incharge frozen 2%% (project beats product), structure frozen (%d rows)' % (
    len(plan.installment_schedule_ids), len(plan.commission_structure_ids)))

# booking-stream cascade from frozen snapshot
booked = env['mlm.commission.engine'].cascade_for_sale(plan, 'BOOK', 100000.0)
assert sum(booked.mapped('commission_amount')) == 4000.0  # SE 3% + MGR 1%
assert all(c.net_amount == c.commission_amount * 0.875 for c in booked)
ok('BOOK cascade on 100000: 4000 total (3%+1%), deduction applied')

# promotion after sale must not change payout (paid as sold)
e_se.job_id = job_dir.id
booked2 = env['mlm.commission.engine'].cascade_for_sale(plan, 'BOOK', 100000.0)
assert sum(booked2.mapped('commission_amount')) == 4000.0
ok('paid-as-sold: promotion after confirm does not change plan cascade')

inch_pay = plan._cascade_incharge_for_payment(50000.0)
assert sum(inch_pay.mapped('commission_amount')) == 1000.0
ok('plan payment 50000: in-charge 1000 (2% frozen)')

# ═══ REPORT WIZARDS ═══
wiz1 = env['investment.split.report.wizard'].create({
    'date_from': date.today() - timedelta(days=40), 'date_to': date.today() + timedelta(days=400),
    'report_format': 'xlsx'})
wiz1.action_generate()
assert base64.b64decode(wiz1.xlsx_file)[:2] == b'PK'
wiz2 = env['incharge.report.wizard'].create({
    'date_from': date.today() - timedelta(days=40), 'date_to': date.today() + timedelta(days=400),
    'report_format': 'xlsx'})
wiz2.action_generate()
assert base64.b64decode(wiz2.xlsx_file)[:2] == b'PK'
ok('both report wizards produce valid xlsx')

for report, recs in [
    ('action_report_investment_amount_split', split),
    ('action_report_incharge_commission', inc),
    ('action_report_installment_plan', plan),
]:
    action = env.ref('installment_management.%s' % report)
    pdf, _t = action._render_qweb_pdf(action.report_name, recs.ids)
    assert pdf[:4] == b'%PDF', report
ok('split / incharge / plan PDFs all render')

# ═══ TERMINATE ═══
inv.action_terminate()
assert inv.state == 'terminated'
assert not inv.renewal_line_ids.filtered(lambda l: l.state == 'pending')
assert not inv.royalty_line_ids.filtered(lambda l: l.state in ('pending', 'due'))
ok('terminate cancels pending royalty + renewal lines')

# ═══ VIEW SMOKE (get_views on key models) ═══
for model in ['investment.record', 'installment.plan', 'commission.record',
              'commission.withdrawal', 'investment.amount.split', 'project.project',
              'product.template', 'designation.commission.rule']:
    env[model].get_views([(False, 'list'), (False, 'form')])
ok('get_views smoke on 8 key models')

env.cr.rollback()
print()
print('=== MASTER TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
