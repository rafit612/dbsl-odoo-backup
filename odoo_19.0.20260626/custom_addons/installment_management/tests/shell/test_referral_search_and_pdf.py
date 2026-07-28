# REFERRAL SEARCH + PDF REPORTS — hr.employee.name_search widening
# (mobile/work phone, work/private email, legacy_agent_code when the a2z
# module is installed), and the Installment Plan / Investment Plan PDF
# reports (details, royalty schedule, signatures). Runs on the scratch DB
# and rolls back at the end.
env = env  # noqa

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]

# ═══ name_search widening ═══
job = env['hr.job'].create({'name': 'RSP Sales Exec'})
emp = env['hr.employee'].create({
    'name': 'RSP Referral Employee',
    'job_id': job.id,
    'mobile_phone': '+8801799990001',
    'work_email': 'rsp.referral@example.com',
})

res = env['hr.employee'].name_search(name='+8801799990001')
assert emp.id in [r[0] for r in res], 'name_search should match on mobile_phone'
ok('name_search matches by mobile phone')

res = env['hr.employee'].name_search(name='rsp.referral@example.com')
assert emp.id in [r[0] for r in res], 'name_search should match on work_email'
ok('name_search matches by work email')

res = env['hr.employee'].name_search(name='RSP Referral')
assert emp.id in [r[0] for r in res], 'name_search should still match on name'
ok('name_search still matches by name (base behavior preserved)')

# Agent ID: only asserted if employee_information_a2z is installed (soft dep)
a2z_installed = bool(env['ir.module.module'].sudo().search([
    ('name', '=', 'employee_information_a2z'), ('state', '=', 'installed'),
]))
if a2z_installed and 'legacy_agent_code' in env['hr.employee']._fields:
    emp.write({'legacy_agent_code': 'AG-RSP001'})
    res = env['hr.employee'].name_search(name='AG-RSP001')
    assert emp.id in [r[0] for r in res], 'name_search should match on legacy_agent_code'
    ok('name_search matches by Agent ID (employee_information_a2z installed)')
else:
    ok('Agent ID search skipped (employee_information_a2z not installed) — soft dependency confirmed')

# Non-HR user must not get an AccessError even though private_email/legacy_agent_code
# are HR-group-restricted fields.
plain_user = env['res.users'].create({
    'name': 'RSP Plain User', 'login': 'rsp_plain_user',
    'group_ids': [(6, 0, [env.ref('base.group_user').id])],
})
res = env['hr.employee'].with_user(plain_user).name_search(name='RSP Referral')
assert emp.id in [r[0] for r in res], 'non-HR user should still find employee by name'
ok('non-HR user search does not raise AccessError')

# ═══ Investment Plan PDF report ═══
project = env['project.project'].create({
    'name': 'RSP Invest Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
partner = env['res.partner'].create({
    'name': 'RSP Investor', 'company_type': 'person',
    'email': 'rsp.investor@example.com', 'phone': '+8801711000001',
})
investment = env['investment.record'].create({
    'partner_id': partner.id,
    'project_id': project.id,
    'amount': 500000.0,
    'duration_years': 3,
    'royalty_type': 'percent',
    'royalty_percentage': 12.0,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'referrer_employee_id': emp.id,
})
report_action = env.ref('installment_management.action_report_investment_record')
pdf_content, _ = report_action.sudo()._render_qweb_pdf('installment_management.report_investment_record', investment.ids)
assert pdf_content, 'Investment Plan PDF must render non-empty content'
ok('Investment Plan PDF renders without error')

# ═══ Installment Plan PDF report (regression) ═══
product = env['product.product'].create({'name': 'RSP Product', 'list_price': 100000.0})
plan = env['installment.plan'].create({
    'partner_id': partner.id,
    'employee_id': emp.id,
    'project_id': project.id,
    'product_line_ids': [(0, 0, {'product_id': product.id, 'quantity': 1, 'price_unit': 100000.0})],
    'down_payment': 20000.0,
    'installment_months': 12,
    'interest_rate': 0.0,
})
report_action = env.ref('installment_management.action_report_installment_plan')
pdf_content, _ = report_action.sudo()._render_qweb_pdf('installment_management.report_installment_plan', plan.ids)
assert pdf_content, 'Installment Plan PDF must render non-empty content'
ok('Installment Plan PDF still renders without error (regression)')

# ═══ Customer search via referring agent (mobile / Agent ID) ═══
res = env['res.partner'].name_search(name='+8801799990001')
assert investment.partner_id.id in [r[0] for r in res], \
    'customer search should find the investor via their referring agent\'s mobile'
ok('customer name_search finds investor via agent mobile')

res = env['res.partner'].name_search(name='RSP Investor')
assert investment.partner_id.id in [r[0] for r in res], 'customer search should still match by name'
ok('customer name_search still matches by name (base behavior preserved)')

if a2z_installed and 'legacy_agent_code' in env['hr.employee']._fields:
    res = env['res.partner'].name_search(name='AG-RSP001')
    assert investment.partner_id.id in [r[0] for r in res], \
        'customer search should find the investor via their referring agent\'s Agent ID'
    ok('customer name_search finds investor via Agent ID')
else:
    ok('customer search by Agent ID skipped (employee_information_a2z not installed)')

res = env['res.partner'].with_user(plain_user).name_search(name='+8801799990001')
assert investment.partner_id.id in [r[0] for r in res], \
    'customer search by agent mobile should not raise for a non-HR user'
ok('customer search by agent mobile does not raise for non-HR user')

# ═══ Referral upline (arrow chain) ═══
mgr_job = env['hr.job'].create({'name': 'RSP Manager'})
mgr_emp = env['hr.employee'].create({'name': 'RSP Manager Employee', 'job_id': mgr_job.id})
emp.write({'parent_id': mgr_emp.id})
investment2 = env['investment.record'].create({
    'partner_id': partner.id,
    'project_id': project.id,
    'amount': 300000.0,
    'duration_years': 3,
    'royalty_type': 'percent',
    'royalty_percentage': 12.0,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'referrer_employee_id': emp.id,
})
assert emp.id in investment2.referral_upline_ids.ids, 'upline must include the referrer'
assert mgr_emp.id in investment2.referral_upline_ids.ids, 'upline must include the referrer\'s manager'
assert 'RSP Referral Employee' in investment2.referral_upline_display, 'display string must show the referrer'
assert 'RSP Manager Employee' in investment2.referral_upline_display, 'display string must show the manager'
assert '→' in investment2.referral_upline_display, 'display string must be arrow-joined'
ok('investment.record referral_upline_ids/display computed correctly (2-level chain)')

plan.write({'employee_id': emp.id})
assert mgr_emp.id in plan.referral_upline_ids.ids, 'installment plan upline must include the manager too'
ok('installment.plan referral_upline_ids/display computed correctly')

# ═══ List-view search bar (domain-based, NOT the M2O widget) ═══
# A plain ('field', 'ilike', value) domain on a relational field is optimized
# by the ORM to match display_name only — it does NOT call name_search. The
# dedicated *_contact_search fields exist specifically to bridge that gap for
# list-view search-bar facets.
found = env['investment.record'].search([('referrer_contact_search', 'ilike', '+8801799990001')])
assert investment.id in found.ids, 'investment list search must find by referrer mobile via referrer_contact_search'
ok('investment.record list-search finds by referrer mobile (referrer_contact_search)')

found = env['investment.record'].search([('investor_contact_search', 'ilike', '+8801799990001')])
assert investment.id in found.ids, 'investment list search must find investor via referring agent mobile'
ok('investment.record list-search finds investor via referring-agent mobile (investor_contact_search)')

found = env['investment.record'].search([('investor_contact_search', 'ilike', 'rsp.investor@example.com')])
assert investment.id in found.ids, 'investment list search must find investor by own email'
ok('investment.record list-search finds investor by own email (investor_contact_search)')

found = env['installment.plan'].search([('referrer_contact_search', 'ilike', '+8801799990001')])
assert plan.id in found.ids, 'installment plan list search must find by sales rep mobile'
ok('installment.plan list-search finds by sales rep mobile (referrer_contact_search)')

found = env['installment.plan'].search([('customer_contact_search', 'ilike', '+8801799990001')])
assert plan.id in found.ids, 'installment plan list search must find customer via referring agent mobile'
ok('installment.plan list-search finds customer via referring-agent mobile (customer_contact_search)')

# Confirm the search view for investment.record now exists (it didn't before)
search_view = env.ref('installment_management.view_investment_record_search')
assert search_view.model == 'investment.record'
ok('investment.record now has a dedicated search view (was missing before)')

# get_views smoke on both search views (catches XML/field errors early)
env['investment.record'].get_views([(False, 'search')])
env['installment.plan'].get_views([(False, 'search')])
ok('get_views smoke on both search views')

print('\n%d/%d scenarios passed' % (len(PASS), len(PASS)))
env.cr.rollback()
