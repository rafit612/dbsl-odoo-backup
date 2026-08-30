# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.69
#   1. Auto Customer ID on contact creation (A2Z + YYYYMM + running number)
#      and searchable wherever a customer/investor is picked, royalty included
#   2. Commission Withdrawal: find an employee by Agent ID
#   3. Customer ID printed on the installment plan / investment PDFs
# ══════════════════════════════════════════════════════════════════════════
import re

from odoo import fields

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1)
env = env(user=_admin)
for _g in ('group_investment_admin', 'group_installment_manager'):
    env.user.group_ids = [(4, env.ref('installment_management.%s' % _g).id)]

P = env['res.partner']

# ══════ 1. a new contact gets an ID automatically ══════
cust = P.create({'name': 'CC Investor One'})
assert cust.customer_code, 'no Customer ID was issued'
ok('creating a contact issues a Customer ID automatically: %s' % cust.customer_code)

assert re.match(r'^A2Z\d{6}\d+$', cust.customer_code), cust.customer_code
year_month = cust.customer_code[3:9]
import datetime
today = datetime.date.today()
assert year_month == today.strftime('%Y%m'), (year_month, today.strftime('%Y%m'))
ok('the format is A2Z + YYYYMM + running number, and the YYYYMM is the real '
   'current period (%s) — the same shape as A2Z202610201' % year_month)

cust2 = P.create({'name': 'CC Investor Two'})
assert cust2.customer_code != cust.customer_code
assert int(cust2.customer_code[9:]) == int(cust.customer_code[9:]) + 1
ok('the next contact gets the next number (%s -> %s) — no duplicates'
   % (cust.customer_code, cust2.customer_code))

# ══════ 2. addresses under a company are not customers ══════
parent = P.create({'name': 'CC Company', 'is_company': True})
addr = P.create({'name': 'CC Delivery Address', 'type': 'delivery', 'parent_id': parent.id})
assert not addr.customer_code, addr.customer_code
assert parent.customer_code, 'the company itself should get one'
ok('a delivery/invoice ADDRESS gets no ID (it is not a customer in its own '
   'right) while the company it belongs to does — the numbering stays meaningful')

# ══════ 3. an imported code is never overwritten ══════
imported = P.create({'name': 'CC Imported', 'customer_code': 'A2Z999999999'})
assert imported.customer_code == 'A2Z999999999'
ok('a code supplied by an import is kept as-is, never replaced by a fresh one')

# ══════ 4. the ID is unique at database level ══════
try:
    P.create({'name': 'CC Duplicate', 'customer_code': cust.customer_code})
    env.cr.flush()
    raise AssertionError('a duplicate Customer ID was accepted')
except Exception as e:
    assert 'already used' in str(e) or 'unique' in str(e).lower(), str(e)[:160]
env.cr.rollback()
# rollback loses the fixtures — rebuild what the rest of the test needs
for _g in ('group_investment_admin', 'group_installment_manager'):
    env.user.group_ids = [(4, env.ref('installment_management.%s' % _g).id)]
cust = P.create({'name': 'CC Investor One'})
ok('the database refuses a duplicate Customer ID outright — two customers can '
   'never share one')

# ══════ 5. searchable in ANY customer/investor picker ══════
found = P.name_search(cust.customer_code)
assert cust.id in [i for i, _n in found], found
ok('typing the Customer ID into a partner picker finds that contact (%s -> %s)'
   % (cust.customer_code, cust.name))

partial = P.name_search(cust.customer_code[:9])
assert cust.id in [i for i, _n in partial]
ok('a partial ID (%s...) matches too, so a half-remembered code still works'
   % cust.customer_code[:9])

by_name = P.name_search('CC Investor One')
assert cust.id in [i for i, _n in by_name]
ok('searching by NAME still works — the Customer ID was added to the search, '
   'it did not replace anything')

# The royalty screens pick a partner through the same name_search, so proving
# the field is on res.partner proves it there too; assert the field is readable
# from the royalty-side models that reference a partner.
assert 'customer_code' in env['res.partner']._fields
rw = env['investment.royalty.withdrawal']
assert rw._fields['partner_id'].comodel_name == 'res.partner'
ok('the royalty withdrawal picks its investor from res.partner, so the same '
   'Customer ID search applies there')

# ══════ 6. employee search by Agent ID, for a NON-HR user ══════
E = env['hr.employee']
if 'legacy_agent_code' in E._fields:
    job = env['hr.job'].create({'name': 'CC Job', 'hierarchy_level': 0})
    emp = E.create({'name': 'CC Agent Employee', 'job_id': job.id,
                    'enable_commission': True, 'legacy_agent_code': 'AG-CC0001'})

    sales_user = env['res.users'].sudo().create({
        'name': 'cc_sales', 'login': 'cc_sales',
        'group_ids': [(6, 0, [
            env.ref('base.group_user').id,
            env.ref('installment_management.group_investment_manager').id,
            env.ref('installment_management.group_feature_withdrawal_access').id,
        ])]})
    assert not sales_user.has_group('hr.group_hr_user'), \
        'fixture must NOT be an HR user — that is the whole point'

    # Reading the field directly is still correctly refused for this user...
    try:
        E.with_user(sales_user).browse(emp.id).read(['legacy_agent_code'])
        restricted = False
    except Exception:
        restricted = True

    hits = E.with_user(sales_user).name_search('AG-CC0001')
    assert emp.id in [i for i, _n in hits], hits
    ok('a Sales/Investment Manager who is NOT an HR user can now find an employee '
       'by Agent ID (AG-CC0001 -> %s) — this is what did not work on the '
       'commission withdrawal picker' % emp.name)

    assert restricted, 'the restricted field should still not be readable directly'
    ok('and the Agent Code itself is STILL not readable by that user — the search '
       'resolves IDs under sudo and never hands back the restricted value')

    wd_field = env['commission.withdrawal']._fields['employee_id']
    assert wd_field.comodel_name == 'hr.employee'
    hits2 = env['hr.employee'].with_user(sales_user).name_search(
        'AG-CC0001', domain=[('enable_commission', '=', True)])
    assert emp.id in [i for i, _n in hits2]
    ok('the same search works with the withdrawal picker\'s own domain applied '
       '(commission-enabled employees only)')

    by_emp_name = E.with_user(sales_user).name_search('CC Agent Employee')
    assert emp.id in [i for i, _n in by_emp_name]
    ok('searching an employee by NAME still works — nothing was narrowed')
else:
    ok('(employee_information_a2z not installed on this DB; agent-code search skipped)')

# ══════ 7. the Customer ID prints on the paperwork ══════
Report = env['ir.actions.report'].sudo()
inv_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
proj = env['project.project'].create({
    'name': 'CC Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 1, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 10.0})
tmpl = env['product.template'].create({
    'name': 'CC Share', 'is_investment_product': True, 'real_estate_project_id': proj.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})
inv = env['investment.record'].create({
    'partner_id': cust.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': proj.id, 'amount': 100000.0, 'duration_years': 1})

html = Report._render_qweb_html(
    'installment_management.report_investment_record', inv.ids)[0].decode()
assert cust.customer_code in html, 'Customer ID missing from the investment sheet'
assert 'Customer ID' in html
ok('the investment client sheet prints the Customer ID (%s)' % cust.customer_code)

internal = Report._render_qweb_html(
    'installment_management.report_investment_record_internal', inv.ids)[0].decode()
assert cust.customer_code in internal
ok('so does the internal investment sheet')

# Render a REAL installment plan PDF rather than inspecting the template text —
# a template can contain the field and still not print it.
plan_project = env['project.project'].create({'name': 'CC Plan Project', 'is_real_estate': True})
plan_product = env['product.template'].create({'name': 'CC Plot', 'list_price': 200000.0})
plan = env['installment.plan'].create({
    'partner_id': cust.id,
    'project_id': plan_project.id,
    'product_line_ids': [(0, 0, {'product_id': plan_product.product_variant_id.id,
                                 'quantity': 1, 'price_unit': 200000.0})],
    'down_payment': 20000.0,
    'installment_months': 6,
    'interest_rate': 0.0,
})
plan_html = Report._render_qweb_html(
    'installment_management.report_installment_plan', plan.ids)[0].decode()
assert 'Customer ID' in plan_html, 'the Customer ID label is missing from the plan PDF'
assert cust.customer_code in plan_html, 'the Customer ID VALUE is missing from the plan PDF'
ok('the installment plan PDF really prints the Customer ID (%s) for %s'
   % (cust.customer_code, cust.name))

print()
print('=== CUSTOMER ID + AGENT SEARCH: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
