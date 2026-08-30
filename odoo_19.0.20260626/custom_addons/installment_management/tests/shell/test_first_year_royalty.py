PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1)
env = env(user=_admin)
for _g in ('group_investment_admin', 'group_installment_manager'):
    env.user.group_ids = [(4, env.ref('installment_management.%s' % _g).id)]

ICP = env['ir.config_parameter'].sudo()
liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
expense = env['account.account'].search([('account_type', '=', 'expense')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
ICP.set_param('installment_management.royalty_expense_account_id', expense.id)

invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
job = env['hr.job'].create({'name': 'FY Seller', 'hierarchy_level': 23})
seller = env['hr.employee'].create({'name': 'FY Seller Emp', 'job_id': job.id, 'enable_commission': True})
partner = env['res.partner'].create({'name': 'FY Investor'})

AMOUNT = 1000000.0        # 10,00,000
NORMAL_RATE = 12.0        # year 2 onward
FIRST_RATE = 20.0         # year 1 only
TENURE = 5

def build(first_year_pct, enabled):
    ICP.set_param('installment_management.enable_first_year_royalty', 'True' if enabled else 'False')
    p = env['project.project'].create({
        'name': 'FY Project %s/%s' % (first_year_pct, enabled), 'is_real_estate': True,
        'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
        'royalty_tenure_value': TENURE, 'royalty_tenure_unit': 'years',
        'royalty_type': 'percent', 'royalty_percent': NORMAL_RATE,
        'first_year_royalty_percent': first_year_pct,
    })
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': p.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                        'rate_type': 'percent', 'rate': 3.0, 'next_rate': 1.0})]})
    p.write({'split_company_percent': 96.5, 'split_agency_percent': 0.0,
             'split_administration_percent': 0.5})
    tmpl = env['product.template'].create({
        'name': 'FY Share %s/%s' % (first_year_pct, enabled), 'is_investment_product': True,
        'real_estate_project_id': p.id,
        'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})
    inv = env['investment.record'].create({
        'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
        'project_id': p.id, 'amount': AMOUNT, 'duration_years': TENURE,
        'referrer_employee_id': seller.id})
    inv.action_confirm()
    return p, inv

def schedule(inv):
    lines = inv.royalty_line_ids.filtered(lambda l: l.state != 'cancelled') \
                .sorted(key=lambda l: (l.year_number, l.due_date))
    return [(l.year_number, l.royalty_rate, l.expected_amount) for l in lines]

# ══════ 1. feature OFF -> unchanged, every year at the normal rate ══════
p_off, inv_off = build(FIRST_RATE, enabled=False)
rows = schedule(inv_off)
print('   OFF:', rows)
assert inv_off.first_year_royalty_enabled is False
assert all(abs(r - NORMAL_RATE) < 0.001 for _y, r, _a in rows), rows
expected_year = AMOUNT * NORMAL_RATE / 100.0
assert all(abs(a - expected_year) < 0.01 for _y, _r, a in rows), rows
ok('Settings OFF: all %d years pay the normal %s%% (%.2f each) — behaviour unchanged'
   % (len(rows), NORMAL_RATE, expected_year))

# ══════ 2. feature ON -> year 1 at the special rate, years 2+ normal ══════
p_on, inv_on = build(FIRST_RATE, enabled=True)
rows = schedule(inv_on)
print('   ON :', rows)
assert inv_on.first_year_royalty_enabled is True
assert abs(inv_on.first_year_royalty_percentage - FIRST_RATE) < 0.001

y1 = [r for r in rows if r[0] == 1]
rest = [r for r in rows if r[0] != 1]
assert y1 and rest, rows
assert all(abs(r - FIRST_RATE) < 0.001 for _y, r, _a in y1), y1
assert all(abs(r - NORMAL_RATE) < 0.001 for _y, r, _a in rest), rest
ok('Settings ON: YEAR 1 carries %s%% and every later year carries %s%% on the schedule'
   % (FIRST_RATE, NORMAL_RATE))

expected_y1 = AMOUNT * FIRST_RATE / 100.0
expected_rest = AMOUNT * NORMAL_RATE / 100.0
assert abs(sum(a for _y, _r, a in y1) - expected_y1) < 0.01, y1
ok('year-1 AMOUNT is %.2f (= %s%% of %.0f), not the normal %.2f — the investor really gets the special rate'
   % (expected_y1, FIRST_RATE, AMOUNT, expected_rest))

for y, _r, a in rest:
    assert abs(a - expected_rest) < 0.01, (y, a)
ok('every year-2+ amount is exactly %.2f (the normal rate) — no bleed from the year-1 override' % expected_rest)

total = sum(a for _y, _r, a in rows)
expected_total = expected_y1 + expected_rest * (len(rows) - len(y1))
assert abs(total - expected_total) < 0.01, (total, expected_total)
ok('schedule total %.2f matches the exact expected total %.2f (per-rate-group rounding is correct)'
   % (total, expected_total))

# ══════ 3. "paid as sold": later changes never touch a confirmed investment ══════
p_on.write({'first_year_royalty_percent': 35.0, 'royalty_percent': 5.0})
ICP.set_param('installment_management.enable_first_year_royalty', 'False')
inv_on.invalidate_recordset()
assert abs(inv_on.first_year_royalty_percentage - FIRST_RATE) < 0.001, inv_on.first_year_royalty_percentage
assert inv_on.first_year_royalty_enabled is True
rows_after = schedule(inv_on)
assert rows_after == rows, 'confirmed schedule changed after editing the project/settings!'
ok('after changing the project rates AND switching the Settings toggle off, the confirmed '
   'investment is byte-identical — frozen "paid as sold"')

# ══════ 4. a NEW investment made after the change follows the new config ══════
ICP.set_param('installment_management.enable_first_year_royalty', 'True')
p_new, inv_new = build(25.0, enabled=True)
rows_new = schedule(inv_new)
y1_new = [r for r in rows_new if r[0] == 1]
assert abs(y1_new[0][1] - 25.0) < 0.001, y1_new
ok('a NEW investment picks up the new first-year rate (25%%) — only confirmed ones are frozen')

# ══════ 5. zero first-year rate = fall back to the normal rate ══════
p_zero, inv_zero = build(0.0, enabled=True)
rows_zero = schedule(inv_zero)
assert all(abs(r - NORMAL_RATE) < 0.001 for _y, r, _a in rows_zero), rows_zero
assert not inv_zero._has_first_year_royalty_override()
ok('first-year rate left at 0 with the feature ON = every year uses the normal rate (safe default)')

# ══════ 6. the override SURVIVES the schedule regeneration that funding does ══════
# action_register_funding calls _generate_royalty_schedule(force=True), which
# cancels and rebuilds every line — so this proves the frozen year-1 rate is
# re-applied on regeneration and not silently lost.
inv_on.action_register_funding()
inv_on.invalidate_recordset()
rows_funded = schedule(inv_on)
print('   after funding:', rows_funded)
y1_funded = [r for r in rows_funded if r[0] == 1]
rest_funded = [r for r in rows_funded if r[0] != 1]
assert y1_funded and all(abs(r - FIRST_RATE) < 0.001 for _y, r, _a in y1_funded), y1_funded
assert all(abs(r - NORMAL_RATE) < 0.001 for _y, r, _a in rest_funded), rest_funded
assert abs(sum(a for _y, _r, a in y1_funded) - expected_y1) < 0.01, y1_funded
ok('funding REGENERATES the schedule and the year-1 %s%% override is correctly re-applied '
   '(year 1 still %.2f)' % (FIRST_RATE, expected_y1))

# ══════ 7. paying the year-1 royalty really pays the special amount ══════
line1 = inv_on.royalty_line_ids.filtered(
    lambda l: l.state != 'cancelled' and l.year_number == 1).sorted(key=lambda l: l.due_date)[:1]
assert line1, 'no live year-1 royalty line after funding'
line1.action_mark_paid()
line1.invalidate_recordset()
assert line1.state == 'paid', line1.state
assert abs(line1.paid_amount - expected_y1) < 0.01, (line1.paid_amount, expected_y1)
ok('posting the year-1 royalty actually pays %.2f (the special rate), line marked paid'
   % line1.paid_amount)

print()
print('=== FIRST-YEAR ROYALTY RATE: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
