# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.82 — month-end funding must not create a phantom royalty period
#
#  Found by test_royalty_approval failing only because the calendar reached
#  the 30th. Royalty due dates were stepped CUMULATIVELY (each from the
#  previous one), so the first short month clamped the day and it stuck:
#
#     funded 30 Aug -> 28 Feb (clamped) -> 28 Aug -> 28 Feb -> ...
#
#  The schedule then never lands on its own end date, and the leftover days
#  become an EXTRA royalty period — real money paid to the investor, plus the
#  commissions riding on it. Due dates are now measured from the royalty
#  start (base + n intervals), so 30 Aug + 12 months is 30 Aug again.
# ══════════════════════════════════════════════════════════════════════════
from datetime import date

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1)
env = env(user=_admin)
for _g in ('group_investment_admin', 'group_installment_manager'):
    env.user.group_ids = [(4, env.ref('installment_management.%s' % _g).id)]

ICP = env['ir.config_parameter'].sudo()
ICP.set_param('installment_management.investment_liability_account_id',
              env['account.account'].search([('account_type','=','liability_current')], limit=1).id)
ICP.set_param('installment_management.royalty_expense_account_id',
              env['account.account'].search([('account_type','=','expense')], limit=1).id)

pt = env['installment.payment.type'].search([('code','=','INVEST')], limit=1)
env['hr.job'].with_context(active_test=False).search([]).write({'hierarchy_level': 0})
job = env['hr.job'].create({'name': 'ME Seller', 'hierarchy_level': 8, 'enable_commission': True})
emp = env['hr.employee'].create({'name': 'ME Emp', 'job_id': job.id, 'enable_commission': True})
partner = env['res.partner'].create({'name': 'ME Investor'})

def make_project(interval_value, interval_unit, tenure_years):
    p = env['project.project'].create({
        'name': 'ME %s%s/%sy' % (interval_value, interval_unit, tenure_years),
        'is_real_estate': True,
        'royalty_interval_value': interval_value, 'royalty_interval_unit': interval_unit,
        'royalty_tenure_value': tenure_years, 'royalty_tenure_unit': 'years',
        'royalty_type': 'percent', 'royalty_percent': 12.0})
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': p.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': pt.id, 'rate_type': 'percent',
                                        'rate': 2.0, 'next_rate': 1.0})]})
    t = env['product.template'].create({
        'name': 'ME Share %s' % p.name, 'is_investment_product': True,
        'real_estate_project_id': p.id,
        'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})
    return p, t

def schedule_for(project, tmpl, funding_date, tenure_years):
    inv = env['investment.record'].create({
        'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
        'project_id': project.id, 'amount': 500000.0, 'duration_years': tenure_years,
        'referrer_employee_id': emp.id, 'start_date': funding_date})
    inv.action_confirm()
    inv.write({'funding_date': funding_date})
    inv._generate_royalty_schedule(force=True)
    lines = inv.royalty_line_ids.filtered(lambda l: l.state != 'cancelled').sorted('due_date')
    return inv, lines

# ══════ 1. the exact bug: 6-month royalty funded at month end ══════
proj6, tmpl6 = make_project(6, 'months', 3)
for funding, expected in (
        (date(2026, 8, 28), 6),
        (date(2026, 8, 29), 6),
        (date(2026, 8, 30), 6),      # was 7 before the fix
        (date(2026, 8, 31), 6),      # was 7 before the fix
        (date(2026, 9, 1), 6)):
    inv, lines = schedule_for(proj6, tmpl6, funding, 3)
    assert len(lines) == expected, (funding, len(lines), [str(l.due_date) for l in lines])
ok('a 3-year, 6-month royalty gives exactly 6 periods for EVERY funding day '
   '28-31 Aug — the 30th and 31st used to give 7')

# ══════ 2. the day is recovered after February clamps it ══════
inv, lines = schedule_for(proj6, tmpl6, date(2026, 8, 30), 3)
dues = [str(l.due_date) for l in lines]
assert dues == ['2027-02-28', '2027-08-30', '2028-02-29', '2028-08-30',
                '2029-02-28', '2029-08-30'], dues
ok('30 Aug: February clamps to the 28th/29th but August returns to the 30th — '
   'the clamp no longer sticks for the rest of the schedule (%s)' % ', '.join(dues))

# ══════ 3. the last period lands exactly on the schedule end ══════
assert str(lines[-1].due_date) == '2029-08-30'
ok('the final period lands exactly on the maturity date, so there is no '
   'leftover stub period to pay an extra royalty on')

# ══════ 4. 31 Jan through February — the worst case for clamping ══════
proj1, tmpl1 = make_project(1, 'months', 1)
inv, lines = schedule_for(proj1, tmpl1, date(2026, 1, 31), 1)
dues = [str(l.due_date) for l in lines]
assert len(lines) == 12, (len(lines), dues)
assert dues[-1] == '2027-01-31', dues
assert '2026-02-28' in dues and '2026-03-31' in dues, dues
ok('monthly from 31 Jan: exactly 12 periods, February clamps to the 28th and '
   'March returns to the 31st, ending exactly on 31 Jan (%s ...)' % ', '.join(dues[:4]))

# ══════ 5. no change for ordinary dates (regression guard) ══════
proj12, tmpl12 = make_project(1, 'years', 3)
inv, lines = schedule_for(proj12, tmpl12, date(2026, 6, 15), 3)
dues = [str(l.due_date) for l in lines]
assert dues == ['2027-06-15', '2028-06-15', '2029-06-15'], dues
ok('a mid-month yearly schedule is completely unchanged — the fix only affects '
   'dates a short month cannot hold')

# ══════ 6. the money follows the periods ══════
inv30, lines30 = schedule_for(proj6, tmpl6, date(2026, 8, 30), 3)
inv28, lines28 = schedule_for(proj6, tmpl6, date(2026, 8, 28), 3)
total30 = sum(lines30.mapped('expected_amount'))
total28 = sum(lines28.mapped('expected_amount'))
assert abs(total30 - total28) < 0.01, (total30, total28)
ok('total royalty promised is now identical whether funded on the 28th or the '
   '30th (%.2f) — the phantom period was real money (an extra %.2f)'
   % (total30, total28 / 6.0))

env.cr.rollback()
print('\n%d/%d PASS' % (len(PASS), len(PASS)))
