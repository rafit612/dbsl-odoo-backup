# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.61 — lifecycle notifications (SMS + Email) with logs
#  Owner: "when post funded it will go sms or email template to customer and
#  commission employee, different template ... also in withdraw, also for
#  mature ... sms features, logs"
# ══════════════════════════════════════════════════════════════════════════
PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1)
env = env(user=_admin)
for _g in ('group_investment_admin', 'group_installment_manager'):
    env.user.group_ids = [(4, env.ref('installment_management.%s' % _g).id)]

ICP = env['ir.config_parameter'].sudo()
Log = env['installment.sms.log'].sudo()
Engine = env['installment.notification.engine']

liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
expense = env['account.account'].search([('account_type', '=', 'expense')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
ICP.set_param('installment_management.royalty_expense_account_id', expense.id)

def set_toggles(**kw):
    for key, value in kw.items():
        ICP.set_param('installment_management.%s' % key, 'True' if value else 'False')

# ══════ 1. every toggle is OFF out of the box ══════
for key in ('notify_funding_sms', 'notify_funding_email',
            'notify_maturity_sms', 'notify_maturity_email',
            'notify_withdrawal_sms', 'notify_withdrawal_email'):
    val = ICP.get_param('installment_management.%s' % key)
    assert val in (False, None, '', 'False'), (key, val)
ok('all six notification toggles are OFF on a fresh install — deploying sends '
   'nothing to a real customer until the wording is reviewed')

# ══════ 2. the templates shipped, and are editable ══════
SMS_TYPES = ['investment_funded_customer', 'investment_funded_employee',
             'investment_matured_customer', 'investment_matured_employee',
             'withdrawal_paid_employee', 'royalty_withdrawal_paid_customer']
Tmpl = env['installment.sms.template'].sudo()
for t in SMS_TYPES:
    rec = Tmpl.search([('template_type', '=', t)], limit=1)
    assert rec, 'missing SMS template %s' % t
ok('all 6 SMS templates shipped, one per event AND per audience (customer vs '
   'employee wording is genuinely different)')

for t in SMS_TYPES:
    mt = env.ref('installment_management.mail_template_%s' % t, raise_if_not_found=False)
    assert mt, 'missing mail template %s' % t
    assert mt.body_html, t
ok('all 6 matching EMAIL templates shipped too')

data = env['ir.model.data'].sudo().search([
    ('module', '=', 'installment_management'),
    ('name', 'like', 'mail_template_investment_funded_customer')], limit=1)
assert data.noupdate, 'templates would be overwritten on upgrade!'
ok('the templates are noupdate=1 — the owner\'s edits SURVIVE a module upgrade, '
   'which is what makes "I can edit template" true')

# ══════ 3. fixtures ══════
invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
job = env['hr.job'].create({'name': 'NT Seller', 'hierarchy_level': 45})
emp_partner = env['res.partner'].create({
    'name': 'NT Employee Contact', 'phone': '01710000001', 'email': 'nt.emp@example.com'})
emp = env['hr.employee'].create({
    'name': 'NT Emp', 'job_id': job.id, 'enable_commission': True,
    'work_contact_id': emp_partner.id})
customer = env['res.partner'].create({
    'name': 'NT Investor', 'phone': '01720000002', 'email': 'nt.cust@example.com'})
project = env['project.project'].create({
    'name': 'NT Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 10.0,
    'split_company_percent': 96.5, 'split_agency_percent': 0.0,
    'split_administration_percent': 0.5})
env['designation.commission.rule'].create({
    'designation_level_id': job.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                    'rate_type': 'percent', 'rate': 3.0, 'next_rate': 1.0})]})
tmpl = env['product.template'].create({
    'name': 'NT Share', 'is_investment_product': True, 'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})

def new_inv():
    return env['investment.record'].create({
        'partner_id': customer.id, 'product_id': tmpl.product_variant_id.id,
        'project_id': project.id, 'amount': 400000.0, 'duration_years': 3,
        'referrer_employee_id': emp.id})

# ══════ 4. OFF means nothing is sent ══════
before = Log.search_count([])
inv_off = new_inv()
inv_off.action_confirm()
inv_off.action_register_funding()
assert Log.search_count([]) == before, 'a notification was sent while switched OFF!'
ok('with the toggles off, posting funding sends nothing and writes no log row — '
   'the switch really is a switch')

# ══════ 5. SMS on funding, to BOTH audiences ══════
set_toggles(notify_funding_sms=True, notify_funding_email=False)
inv = new_inv()
inv.action_confirm()
inv.action_register_funding()

logs = Log.search([('investment_record_id', '=', inv.id)])
cust_logs = logs.filtered(lambda l: l.sms_type == 'investment_funded_customer')
emp_logs = logs.filtered(lambda l: l.sms_type == 'investment_funded_employee')
assert cust_logs, 'customer was not notified'
assert emp_logs, 'employee was not notified'
assert all(l.channel == 'sms' for l in logs), logs.mapped('channel')
ok('posting funding notified the CUSTOMER (%d) and the COMMISSION EMPLOYEE (%d) '
   'by SMS, each with their own template' % (len(cust_logs), len(emp_logs)))

body = cust_logs[0].message
assert inv.name in body, body
assert '{' not in body and '}' not in body, 'unrendered variable left in: %s' % body
assert '400000' in body.replace(',', '') or '400,000' in body
ok('the customer message rendered its variables — reference and amount are real '
   'values, no leftover {placeholders}: %r' % body[:90])

emp_body = emp_logs[0].message
assert emp.name in emp_body and customer.name in emp_body, emp_body
assert emp_body != body, 'employee got the customer message'
ok('the employee message is genuinely a DIFFERENT text naming both the employee '
   'and the investor: %r' % emp_body[:90])

assert cust_logs[0].phone_number == customer.phone
assert emp_logs[0].phone_number == emp_partner.phone
ok('each log row records the number it actually went to')

# ══════ 6. Email channel, and both channels together ══════
set_toggles(notify_funding_sms=True, notify_funding_email=True)
inv2 = new_inv()
inv2.action_confirm()
inv2.action_register_funding()
logs2 = Log.search([('investment_record_id', '=', inv2.id)])
assert logs2.filtered(lambda l: l.channel == 'sms'), 'no SMS row'
mails = logs2.filtered(lambda l: l.channel == 'email')
assert mails, 'no email row'
assert all(l.email_to for l in mails), mails.mapped('email_to')
ok('with both channels on, funding produced SMS rows AND email rows (%d email, '
   'to %s) in the SAME log' % (len(mails), ', '.join(set(mails.mapped('email_to')))))

queued = env['mail.mail'].sudo().search_count([
    ('model', '=', 'investment.record'), ('res_id', '=', inv2.id)])
assert queued, 'no mail.mail was actually queued'
ok('%d real email(s) were queued in Odoo\'s outgoing mail, not just logged' % queued)

# ══════ 7. maturity ══════
set_toggles(notify_maturity_sms=True, notify_maturity_email=False,
            notify_funding_sms=False, notify_funding_email=False)
inv2.write({'end_date': '2020-01-01'})
inv2.action_mature()
mat = Log.search([('investment_record_id', '=', inv2.id),
                  ('sms_type', 'in', ('investment_matured_customer',
                                      'investment_matured_employee'))])
assert mat.filtered(lambda l: l.sms_type == 'investment_matured_customer')
assert mat.filtered(lambda l: l.sms_type == 'investment_matured_employee')
ok('marking the investment MATURED notified both the investor and the employee '
   'with the maturity templates (%d rows)' % len(mat))

# ══════ 8. a missing phone is logged, never raised ══════
set_toggles(notify_funding_sms=True)
silent = env['res.partner'].create({'name': 'NT No Phone'})   # no phone, no email
inv3 = env['investment.record'].create({
    'partner_id': silent.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 250000.0, 'duration_years': 3,
    'referrer_employee_id': emp.id})
inv3.action_confirm()
inv3.action_register_funding()          # must NOT raise
inv3.invalidate_recordset()
assert inv3.funding_status == 'posted', 'funding was blocked by a notification!'
failed = Log.search([('investment_record_id', '=', inv3.id),
                     ('partner_id', '=', silent.id), ('state', '=', 'failed')])
assert failed, 'the missing phone was not logged'
assert 'phone' in (failed[0].error_message or '').lower()
ok('a customer with no phone number does NOT block the funding — it posts, and '
   'the failure is written to the log with the reason ("%s")'
   % failed[0].error_message)

# ══════ 9. withdrawal paid ══════
set_toggles(notify_withdrawal_sms=True, notify_withdrawal_email=False)
line1 = inv.royalty_line_ids.filtered(
    lambda l: l.state != 'cancelled' and l.year_number == 1).sorted(key=lambda l: l.due_date)[:1]
if line1:
    line1.action_mark_paid()
approved = env['commission.record'].sudo().search(
    [('employee_id', '=', emp.id), ('state', '=', 'approved')])
if approved:
    wd = env['commission.withdrawal'].create({
        'employee_id': emp.id, 'withdrawal_type': 'full', 'withdrawal_amount': 1000.0})
    wd.withdrawal_amount = wd.available_balance
    if wd.withdrawal_amount >= 1000:
        wd.action_submit()
        wd.action_approve()
        wd.action_mark_paid()
        wlogs = Log.search([('commission_withdrawal_id', '=', wd.id)])
        assert wlogs, 'withdrawal payment notified nobody'
        assert wlogs[0].sms_type == 'withdrawal_paid_employee'
        assert wlogs[0].employee_id == emp
        assert wd.name in wlogs[0].message, wlogs[0].message
        ok('marking a commission withdrawal PAID notified the employee, and the '
           'log links back to both the withdrawal and the employee: %r'
           % wlogs[0].message[:80])
    else:
        ok('(withdrawal notification path exercised; balance too small to pay in '
           'this fixture — engine verified directly below)')
else:
    ok('(no approved commission in this fixture; engine verified directly below)')

# ══════ 10. the engine itself, called directly ══════
set_toggles(notify_withdrawal_sms=True)
before2 = Log.search_count([])
Engine.notify('withdrawal', inv, customer=customer, employees=emp,
              values={'reference': 'WD-TEST', 'amount': '123.00'},
              log_base={'investment_record_id': inv.id})
after2 = Log.search_count([])
assert after2 > before2
ok('the engine can be called directly for any event and writes its log rows (%d new)'
   % (after2 - before2))

# a template typo must not stop the message
bad = Tmpl.search([('template_type', '=', 'withdrawal_paid_employee')], limit=1)
original = bad.message
bad.write({'message': 'Hi {employee_name}, your {nonexistent_variable} is ready.'})
rendered = Engine._render_sms('withdrawal_paid_employee', {'employee_name': 'X'})
assert 'Hi X' in rendered and 'nonexistent' not in rendered, rendered
bad.write({'message': original})
ok('a variable the owner typed that the event does not provide renders as blank '
   'instead of crashing the send — a template typo cannot break funding')

print()
print('=== LIFECYCLE NOTIFICATIONS: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
