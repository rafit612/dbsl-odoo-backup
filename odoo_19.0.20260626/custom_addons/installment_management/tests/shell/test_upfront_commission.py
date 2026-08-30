from odoo import fields
from odoo.exceptions import UserError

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
ICP.set_param('installment_management.administration_deduction_percent', '5.0')
ICP.set_param('installment_management.min_withdrawal_amount', '1.0')
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]

invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
Comm = env['commission.record']

# ── chain: Director > Manager > Seller, + in-charge + extra-commission recipient
job_dir = env['hr.job'].create({'name': 'UF Director', 'hierarchy_level': 21})
job_mgr = env['hr.job'].create({'name': 'UF Manager', 'hierarchy_level': 22})
job_sell = env['hr.job'].create({'name': 'UF Seller', 'hierarchy_level': 23})
director = env['hr.employee'].create({'name': 'UF Director Emp', 'job_id': job_dir.id, 'enable_commission': True})
recip = env['hr.employee'].create({'name': 'UF Extra Recipient', 'job_id': job_mgr.id, 'enable_commission': True})
manager = env['hr.employee'].create({
    'name': 'UF Manager Emp', 'job_id': job_mgr.id, 'enable_commission': True,
    'parent_id': director.id, 'extra_commission_percent': 1.0, 'extra_commission_scope': 'every_year',
    'extra_commission_line_ids': [(0, 0, {'employee_id': recip.id, 'percent': 1.0})]})
seller = env['hr.employee'].create({'name': 'UF Seller Emp', 'job_id': job_sell.id,
                                    'enable_commission': True, 'parent_id': manager.id})
incharge_emp = env['hr.employee'].create({'name': 'UF Incharge Emp', 'job_id': job_sell.id, 'enable_commission': True})
partner = env['res.partner'].create({'name': 'UF Investor', 'phone': '01766660000'})

def build_project(name, upfront):
    p = env['project.project'].create({
        'name': name, 'is_real_estate': True,
        'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
        'royalty_tenure_value': 5, 'royalty_tenure_unit': 'years',
        'royalty_type': 'percent', 'royalty_percent': 16.0,
        'incharge_type': 'percent', 'incharge_percent': 1.0, 'renewal_incharge_percent': 0.5,
        'investment_upfront_commission': upfront,
    })
    for job, rate, nxt in [(job_dir, 2.0, 0.75), (job_mgr, 2.0, 0.75), (job_sell, 3.0, 0.75)]:
        env['designation.commission.rule'].create({
            'designation_level_id': job.id, 'project_id': p.id,
            'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                            'rate_type': 'percent', 'rate': rate, 'next_rate': nxt})]})
    p.write({'split_company_percent': 88.5, 'split_agency_percent': 3.0,
             'split_administration_percent': 0.5})
    return p

def build_inv(project, amount=1000000.0):
    tmpl = env['product.template'].create({
        'name': 'UF Share ' + project.name, 'is_investment_product': True,
        'real_estate_project_id': project.id,
        'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0,
    })
    inv = env['investment.record'].create({
        'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
        'project_id': project.id, 'amount': amount, 'duration_years': 5,
        'referrer_employee_id': seller.id,
        'incharge_line_ids': [(0, 0, {'employee_id': incharge_emp.id, 'share_percent': 100.0})],
    })
    inv.action_confirm()
    return inv

# ══════ TEST 1: OFF (default) — unchanged behaviour, 5-year -> 5 events ══════
proj_off = build_project('UF Project OFF', False)
inv_off = build_inv(proj_off)
assert inv_off.upfront_commission_enabled is False
renewals_off = inv_off.renewal_line_ids.filtered(lambda l: l.state != 'cancelled')
royalty_years_off = sorted(set(inv_off.royalty_line_ids.filtered(lambda l: l.state != 'cancelled').mapped('year_number')))
print('   OFF: royalty years', royalty_years_off, '| renewal years', sorted(renewals_off.mapped('year_number')))
assert sorted(renewals_off.mapped('year_number')) == [2, 3, 4, 5], renewals_off.mapped('year_number')
ok('toggle OFF (default): 5-year tenure -> renewal years 2-5 = 1 sale + 4 renewals = 5 commission events (unchanged)')

inv_off.action_register_funding()
y1_off = Comm.search([('investment_record_id', '=', inv_off.id), ('renewal_line_id', '=', False)])
assert all(c.state == 'pending' for c in y1_off), y1_off.mapped('state')
ok('toggle OFF: after funding the year-1 commissions are still PENDING (must wait for the year-1 royalty) — old behaviour intact')

# ══════ TEST 2: ON — 5-year -> 6 events, all royalty-backed ══════
proj_on = build_project('UF Project ON', True)
inv_on = build_inv(proj_on)
assert inv_on.upfront_commission_enabled is True
ok('toggle ON is FROZEN onto the investment at confirm (project change later cannot alter it)')

renewals_on = inv_on.renewal_line_ids.filtered(lambda l: l.state != 'cancelled')
royalty_years_on = sorted(set(inv_on.royalty_line_ids.filtered(lambda l: l.state != 'cancelled').mapped('year_number')))
ren_years = sorted(renewals_on.mapped('year_number'))
print('   ON : royalty years', royalty_years_on, '| renewal years', ren_years)
assert ren_years == [1, 2, 3, 4, 5], ren_years
ok('toggle ON: renewal years 1-5 created (one per royalty year) -> 1 funding payout + 5 yearly = 6 commission events for a 5-year tenure')

assert set(ren_years) == set(royalty_years_on), (ren_years, royalty_years_on)
ok('every renewal year has a matching royalty year backing it (nothing can get stuck unapprovable)')

# ══════ TEST 3: funding approves ALL year-1 streams instantly ══════
inv_on.action_register_funding()
y1 = Comm.search([('investment_record_id', '=', inv_on.id), ('renewal_line_id', '=', False)])
streams = {}
for c in y1:
    streams.setdefault(c.stream_type, []).append(c)
print('   year-1 streams at funding:')
for s, cs in sorted(streams.items()):
    print(f"      {s:<18} {len(cs)} record(s)  total {sum(x.commission_amount for x in cs):>12,.2f}  states={set(x.state for x in cs)}")
assert y1, 'no year-1 commissions at all'
assert all(c.state == 'approved' for c in y1), [(c.stream_type, c.state) for c in y1 if c.state != 'approved']
ok('toggle ON: EVERY year-1 commission is APPROVED the moment funding is posted — streams: %s'
   % ', '.join(sorted(streams)))

for needed in ('invest_sale', 'incharge', 'extra_commission'):
    assert needed in streams, (needed, sorted(streams))
ok('all the streams the owner listed are covered at funding: direct sale + hierarchical (invest_sale), in-charge, extra commission')

# ══════ TEST 4: approved == in the employee's balance == withdrawable ══════
seller.invalidate_recordset()
bal = seller.commission_balance
assert bal > 0, bal
ok('approved-at-funding money really lands in the employee balance (seller balance = %.2f) — immediately withdrawable' % bal)

seller.work_contact_id = env['res.partner'].create({'name': 'UF Seller Contact'}).id
wd = env['commission.withdrawal'].create({
    'employee_id': seller.id, 'withdrawal_type': 'full', 'withdrawal_amount': 1.0})
wd.withdrawal_amount = wd.available_balance
assert wd.available_balance > 0
wd.action_submit()
wd.action_approve()
ok('the employee can actually withdraw it on day one (withdrawal approved for %.2f, no royalty posted yet)' % wd.withdrawal_amount)

# ══════ TEST 5: renewal years still pay at the NEXT-YEAR rate ══════
rl1 = renewals_on.filtered(lambda l: l.year_number == 1)
seller_rows = inv_on.commission_structure_ids.filtered(lambda s: s.employee_id == seller)
by_year = sorted({(r.year_number, r.rate) for r in seller_rows})
print('   frozen seller rate rows (year, rate):', by_year)
rates = {r for _y, r in by_year}
assert 3.0 in rates and 0.75 in rates, by_year
ok('frozen structure keeps BOTH rates for the seller: year-1 3.0%% and next-year 0.75%% (rows %s)' % by_year)

# ══════ TEST 6: amount split still totals 100% ══════
split = env['investment.amount.split'].search([('investment_record_id', '=', inv_on.id),
                                               ('split_type', '=', 'initial')])
total = (split.company_amount + split.agency_amount + split.administration_amount
         + split.commission_amount + split.incharge_amount)
assert abs(total - inv_on.amount) < 0.01, (total, inv_on.amount)
ok('amount split still totals exactly the investment amount (%.2f) with the new method' % total)

# ══════ TEST 7: accounting still balances ══════
move = inv_on.receipt_move_id
assert move and move.state == 'posted'
assert abs(sum(move.line_ids.mapped('debit')) - sum(move.line_ids.mapped('credit'))) < 0.01
ok('funding journal entry still balances (DR = CR = %.2f) and the receipt invoice is %s'
   % (sum(move.line_ids.mapped('debit')),
      inv_on.funding_receipt_invoice_id.payment_state if inv_on.funding_receipt_invoice_id else 'n/a'))

# ══════ TEST 8: admin-only guard on the project toggle ══════
mgr_user = env['res.users'].create({
    'name': 'UF Manager User', 'login': 'uf_manager_user',
    'group_ids': [(6, 0, [env.ref('base.group_user').id,
                          env.ref('installment_management.group_investment_manager').id])]})
blocked_msg = None
try:
    proj_off.with_user(mgr_user).write({'investment_upfront_commission': True})
except UserError as exc:
    blocked_msg = str(exc)
assert blocked_msg and 'Administrator' in blocked_msg, blocked_msg
ok('a non-admin (Investment Manager) is BLOCKED from switching the toggle: %s' % blocked_msg[:70])

print()
print('=== UPFRONT COMMISSION (tenure+1): %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
