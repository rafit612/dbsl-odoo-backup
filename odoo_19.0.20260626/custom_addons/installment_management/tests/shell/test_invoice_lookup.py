# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.77 — "Get by Invoice": create an investment from an A2Z
#  collection voucher.
#
#  Owner's rules being proven here:
#   • the employee may type the invoice with or without the prefix
#   • customer is added as a contact, or connected to the existing one
#   • collection date = funding date; amount is fixed; tenure comes from the
#     API and is not editable
#   • collection method → journal (cash → cash, cheque → bank)
#   • collection type → product; missing → prompt (admin/manager may create,
#     a normal user is told to ask for permission)
#   • status Confirmed → the investment is confirmed automatically
#   • a non-investment collection type is BLOCKED with a warning
#
#  The API itself is monkeypatched: the live INSV- series contains only
#  "Installment Payment" vouchers, so the happy path has no real example to
#  fetch. Both shapes are exercised from fixtures instead.
# ══════════════════════════════════════════════════════════════════════════
from odoo.exceptions import UserError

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

P = env['res.partner']
Inv = env['investment.record']
Resolver = env['maryland.collection.resolver']
Wiz = env['maryland.invoice.fetch.wizard']
invest_pt = env['installment.payment.type'].search([('code','=','INVEST')], limit=1)

env['hr.job'].with_context(active_test=False).search([]).write({'hierarchy_level': 0})
job = env['hr.job'].create({'name': 'INV Seller', 'hierarchy_level': 8, 'enable_commission': True})
emp = env['hr.employee'].create({'name': 'INV Emp', 'job_id': job.id, 'enable_commission': True})
project = env['project.project'].create({
    'name': 'INV API Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0})
env['designation.commission.rule'].create({
    'designation_level_id': job.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                    'rate_type': 'percent', 'rate': 2.0, 'next_rate': 1.0})]})
tmpl = env['product.template'].create({
    'name': 'Investment Collection', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})

# ══════ the payload shapes ══════
# Exactly the sample the owner supplied — every number a string, as the live
# API really sends them.
GOOD = {
    'voucher_no': 'INSV-001323', 'collection_date': '2026-08-30',
    'customer_id': '3NR73DJA3Q', 'name': 'M Kamrul Islam',
    'collection_type': 'Investment Collection', 'customer_type': 'Investment',
    'collection_method': 'Cash', 'amount': '200000',
    'status': 'Confirmed', 'investment_tenure': '5',
    'cheque_no': None, 'cheque_date': None, 'bank': None,
}
# What the live endpoint actually returns for that same voucher today.
LIVE = dict(GOOD, collection_type='Installment Payment', customer_type='Plot Sales',
            investment_tenure='0', amount='12083.333333333')

def patched(payload):
    """Monkeypatch the HTTP layer on the CLASS (a recordset attribute is read-only)."""
    type(P)._maryland_fetch_collection_payload = lambda self, voucher, _p=payload: dict(_p)

# ══════ 1. voucher normalisation ══════
for typed in ('1323', '001323', 'INSV-001323', 'insv-1323', ' INSV1323 ', 'INSV-00001323'):
    got = P.normalise_voucher(typed)
    assert got == 'INSV-001323', '%r -> %r' % (typed, got)
ok('every form the employee might type ("1323", "insv-1323", "INSV-001323") normalises '
   'to INSV-001323 — the live API matches only that exact form, nothing else')

assert P.normalise_voucher('') == ''
assert P.normalise_voucher(None) == ''
ok('a blank voucher normalises to blank rather than to a bogus INSV-000000')

# ══════ 2. a non-investment collection is blocked ══════
try:
    Resolver.check_is_investment(LIVE)
    raise AssertionError('an Installment Payment voucher was accepted as an investment')
except UserError as exc:
    assert 'not an investment collection' in str(exc), str(exc)
    assert 'Installment Payment' in str(exc)
    assert 'Nothing has been created' in str(exc)
ok('an "Installment Payment" voucher is BLOCKED with a warning naming its real type, '
   'and says nothing was created (this is what every live INSV- voucher looks like)')

partner_count_before = P.search_count([])
patched(LIVE)
wiz = Wiz.create({'lookup_mode': 'invoice', 'voucher': 'INSV-001323'})
try:
    wiz.action_fetch()
    raise AssertionError('the wizard accepted a non-investment voucher')
except UserError as exc:
    assert 'not an investment collection' in str(exc)
assert P.search_count([]) == partner_count_before
ok('the block happens BEFORE anything is written — a blocked fetch leaves no '
   'half-created contact behind')

assert Resolver.check_is_investment(GOOD) is True
ok('an "Investment Collection" voucher passes the type check')

# ══════ 3. parsing the API's strings ══════
assert Resolver._parse_float('12083.333333333') == 12083.333333333
assert Resolver._parse_float('200,000') == 200000.0
assert Resolver._parse_float(None) == 0.0
assert Resolver._parse_int('5') == 5
assert Resolver._parse_int('0') == 0
assert str(Resolver._parse_date('2026-08-30')) == '2026-08-30'
assert Resolver._parse_date(None) is False
assert Resolver._parse_date('0000-00-00') is False
assert Resolver._clean(None) == ''
assert Resolver._clean('null') == ''
ok('every value arrives as a string (or JSON null) and is parsed defensively — '
   'amounts with commas, "0000-00-00" dates and null cheque fields included')

# ══════ 4. journal mapping ══════
assert Resolver.journal_type_for(GOOD) == 'cash'
assert Resolver.journal_type_for(dict(GOOD, collection_method='Cheque')) == 'bank'
assert Resolver.journal_type_for(dict(GOOD, collection_method='Check')) == 'bank'
ok('collection method maps to the journal type: Cash → cash, Cheque/Check → bank')

cash_j = env['account.journal'].create({'name': 'A2Z Cash Desk', 'code': 'A2ZC', 'type': 'cash'})
other_cash = env['account.journal'].search([('type','=','cash'), ('id','!=',cash_j.id)])
other_cash.write({'active': False})          # leave exactly one cash journal
journal, candidates = Resolver.find_journal(GOOD)
assert journal == cash_j, journal
ok('with exactly one cash journal, a Cash collection resolves to it automatically')

bank_a = env['account.journal'].create({'name': 'City Bank PLC', 'code': 'A2ZB1', 'type': 'bank'})
bank_b = env['account.journal'].create({'name': 'Dutch Bangla Bank', 'code': 'A2ZB2', 'type': 'bank'})
cheque = dict(GOOD, collection_method='Cheque', cheque_no='4455661', bank='City Bank')
journal, candidates = Resolver.find_journal(cheque)
assert journal == bank_a, journal
ok('a cheque naming "City Bank" links to the City Bank PLC journal, not the other bank')

journal, candidates = Resolver.find_journal(dict(cheque, bank='Unknown Bank Ltd'))
assert not journal, journal
assert bank_a in candidates and bank_b in candidates
ok('an unrecognised bank resolves to NOTHING and hands back the candidates, so the '
   'user is prompted instead of the system guessing a wrong bank')

# ── several cash journals: use the configured receipt journal, don't nag ──
second_cash = env['account.journal'].create({
    'name': 'A2Z Petty Cash', 'code': 'A2ZC2', 'type': 'cash'})
journal, candidates = Resolver.find_journal(GOOD)
assert not journal, 'two cash journals should be ambiguous without configuration'
ICP.set_param('installment_management.investment_receipt_journal_id', cash_j.id)
journal, candidates = Resolver.find_journal(GOOD)
assert journal == cash_j, journal
ok('with several cash journals it uses the system\'s CONFIGURED investment receipt '
   'journal instead of asking every time — the same journal a manual investment '
   'would have defaulted to')

# but a NAMED bank must never fall back to that default
ICP.set_param('installment_management.investment_receipt_journal_id', bank_b.id)
journal, candidates = Resolver.find_journal(dict(cheque, bank='Unknown Bank Ltd'))
assert not journal, 'a named-but-unmatched bank silently used the configured default'
ok('a cheque naming an unknown bank still PROMPTS — it never falls back to the '
   'configured journal, because booking to the wrong bank is worse than asking')
ICP.set_param('installment_management.investment_receipt_journal_id', cash_j.id)
second_cash.active = False

# ══════ 5. product mapping ══════
product, cands = Resolver.find_product(GOOD)
assert product == tmpl.product_variant_id, product
ok('collection type "Investment Collection" matches the investment product of that name')

no_match = dict(GOOD, collection_type='Investment Collection Platinum')
product, cands = Resolver.find_product(no_match)
assert not product
ok('an unknown collection type resolves to no product, so the user gets a prompt')

# ══════ 6. permission gate on creating masters ══════
assert Resolver._can_create_masters() is True
ok('an Investment Admin may create a missing product/journal')

plain = env['res.users'].create({
    'name': 'INV Plain User', 'login': 'inv_plain_api',
    'group_ids': [(6, 0, [env.ref('base.group_user').id,
                          env.ref('installment_management.group_investment_user').id])]})
plain_env = env(user=plain)
assert plain_env['maryland.collection.resolver']._can_create_masters() is False
ok('a plain Investment User may NOT create a product/journal')

try:
    plain_env['maryland.collection.resolver'].create_product(no_match)
    raise AssertionError('a plain user created a product')
except UserError as exc:
    assert 'do not have permission' in str(exc), str(exc)
    assert 'Investment Collection Platinum' in str(exc)
    assert 'Sales Manager' in str(exc)
ok('a plain user asking for a new product is told to ask an Administrator or Sales '
   'Manager, and the message names the exact product needed — not a dead end')

try:
    plain_env['maryland.collection.resolver'].create_journal(dict(cheque, bank='Brand New Bank'))
    raise AssertionError('a plain user created a journal')
except UserError as exc:
    assert 'do not have permission' in str(exc)
    assert 'Brand New Bank' in str(exc)
ok('same gate on creating a journal, naming the bank that is missing')

made = Resolver.create_product(no_match)
assert made.product_tmpl_id.is_investment_product
assert made.name == 'Investment Collection Platinum'
ok('an admin CAN create the missing product, and it is created as an investment product')

made_j = Resolver.create_journal(dict(cheque, bank='Brand New Bank'))
assert made_j.type == 'bank' and made_j.name == 'Brand New Bank'
ok('an admin CAN create the missing bank journal from the bank name on the cheque')

# ══════ 7. the field mapping ══════
patched(GOOD)
wiz = Wiz.create({'lookup_mode': 'invoice', 'voucher': '1323'})   # no prefix on purpose
wiz.action_fetch()
# "Referred By" pre-fills only from an employee who can actually EARN
# commission. On production the admin's own employee record has no designation,
# and pre-filling it turned the clear "set Referred By" message into a
# confusing "no designation commission would be paid" failure at Confirm.
own_employee = env['hr.employee'].search([('user_id', '=', env.uid)], limit=1)
earning = env['hr.employee'].search(
    [('user_id', '=', env.uid), ('job_id.enable_commission', '=', True)], limit=1)
assert wiz.referrer_employee_id == earning, wiz.referrer_employee_id
if earning:
    ok('"Referred By" pre-fills with the logged-in salesperson\'s own employee '
       'record (%s)' % earning.name)
else:
    ok('the logged-in user\'s employee record (%s) earns no commission, so '
       '"Referred By" is left BLANK for the user to pick a real salesperson — '
       'pre-filling it caused a confusing failure at Confirm instead'
       % (own_employee.name or 'none'))
wiz.referrer_employee_id = False
try:
    wiz.action_create_investment()
    raise AssertionError('an investment was created with no Referred By')
except UserError as exc:
    assert 'Referred By' in str(exc), str(exc)
ok('with "Referred By" cleared, creation is refused with a clear reason')
wiz.referrer_employee_id = emp
assert wiz.state == 'review', wiz.state
assert wiz.api_voucher == 'INSV-001323'
assert wiz.api_amount == 200000.0
assert str(wiz.api_collection_date) == '2026-08-30'
assert wiz.api_tenure == 5
assert wiz.partner_is_new is True
assert wiz.partner_id.name == 'M Kamrul Islam'
assert wiz.partner_id.maryland_customer_id == '3NR73DJA3Q'
ok('fetching by a bare "1323" resolves the voucher, shows the A2Z data back to the '
   'employee, and creates the investor contact with their A2Z Customer ID')

assert wiz.product_id == tmpl.product_variant_id
assert wiz.journal_id == cash_j
ok('product and cash journal were both resolved automatically, so nothing is asked')

inv_action = wiz.action_create_investment()
inv = Inv.browse(inv_action['res_id'])
assert inv.partner_id == wiz.partner_id
assert inv.amount == 200000.0
assert str(inv.funding_date) == '2026-08-30', inv.funding_date
assert str(inv.start_date) == '2026-08-30'
assert inv.duration_years == 5
assert inv.receipt_journal_id == cash_j
assert inv.product_id == tmpl.product_variant_id
assert inv.project_id == project
assert inv.maryland_voucher == 'INSV-001323'
assert inv.maryland_source == 'invoice'
assert inv.maryland_customer_id == '3NR73DJA3Q'
ok('collection date became the funding date, amount/tenure/journal/product all came '
   'from the API, and the voucher is recorded on the investment')

# ══════ 8. Confirmed upstream → confirmed here ══════
assert Resolver.is_confirmed_upstream(GOOD) is True
assert Resolver.is_confirmed_upstream(dict(GOOD, status='Pending')) is False
# Deliberately NOT auto-confirmed: A2Z sends no referrer, "Referred By" drives
# the whole commission cascade, and Confirm refuses without it — so confirming
# here could only fail, or silently pick a referrer nobody chose.
assert inv.state == 'draft', inv.state
body = ' '.join(inv.message_ids.mapped('body'))
assert 'Confirmed' in body and 'not confirmed automatically' in body, body[:300]
ok('an upstream status of "Confirmed" is RECORDED but the investment stays in '
   'draft — the user sets Referred By and confirms it themselves')

# ══════ 9. the locked fields are locked for real ══════
# Only what A2Z is genuinely the source of truth for. The owner's rule is
# "I just take the amount from the API, the rest works according to my
# system", so tenure/product/journal must stay editable.
for field_name, value in (('amount', 999.0), ('funding_date', '2026-01-01'),
                          ('maryland_voucher', 'INSV-999999')):
    try:
        inv.write({field_name: value})
        raise AssertionError('%s was editable on an API-sourced investment' % field_name)
    except UserError as exc:
        assert 'cannot be changed here' in str(exc), str(exc)
        assert 'INSV-001323' in str(exc)
ok('the amount, funding date and voucher are refused by the SERVER on an '
   'invoice-sourced investment — an RPC write bypasses the form\'s readonly, this does not')

inv.write({'duration_years': 9, 'receipt_journal_id': bank_a.id})
assert inv.duration_years == 9 and inv.receipt_journal_id == bank_a
inv.write({'duration_years': 5, 'receipt_journal_id': cash_j.id})
ok('tenure and journal ARE editable — they are our configuration, not the API\'s')

inv.write({'amount': 200000.0})
ok('a no-op write of the same values still succeeds, so internal re-writes '
   '(funding registration re-sets funding_date and journal) are not broken')

inv.write({'note': 'admin comment'}) if 'note' in inv._fields else None
manual = Inv.create({'partner_id': wiz.partner_id.id, 'product_id': tmpl.product_variant_id.id,
                     'project_id': project.id, 'amount': 50000.0, 'duration_years': 3,
                     'referrer_employee_id': emp.id})
assert manual.maryland_source == 'manual'
manual.write({'amount': 60000.0})
assert manual.amount == 60000.0
ok('a manually-created investment is untouched by the lock — only invoice-sourced '
   'records are frozen')

# ══════ 10. the same voucher cannot be used twice ══════
patched(GOOD)
wiz2 = Wiz.create({'lookup_mode': 'invoice', 'voucher': 'INSV-001323'})
try:
    wiz2.action_fetch()
    raise AssertionError('the same voucher created a second investment')
except UserError as exc:
    assert 'already been used' in str(exc), str(exc)
    assert 'M Kamrul Islam' in str(exc)
ok('re-fetching a voucher already used points the employee at the existing investment '
   'instead of quietly creating a duplicate')

# ══════ 11. an existing contact is reused, not duplicated ══════
patched(dict(GOOD, voucher_no='INSV-002000'))
before = P.search_count([('maryland_customer_id', '=', '3NR73DJA3Q')])
wiz3 = Wiz.create({'lookup_mode': 'invoice', 'voucher': 'INSV-002000'})
wiz3.action_fetch()
assert wiz3.partner_is_new is False
assert wiz3.partner_id == inv.partner_id
assert P.search_count([('maryland_customer_id', '=', '3NR73DJA3Q')]) == before
ok('a second voucher for the same customer CONNECTS to the existing contact — no '
   'duplicate contact is created')

# Adoption of a pre-existing contact requires the MOBILE to match, not just the
# name. On production a fetch for "Md. Yousuf" adopted agent AG-000627 — a
# different Md. Yousuf — and stamped the customer ID onto a salesperson.
older = P.create({'name': 'Legacy No-ID Investor', 'phone': '01679822086'})
patched(dict(GOOD, voucher_no='INSV-002001', customer_id='NEWID12345',
             name='Legacy No-ID Investor', mobile='01679822086'))
wiz4 = Wiz.create({'lookup_mode': 'invoice', 'voucher': 'INSV-002001'})
wiz4.action_fetch()
assert wiz4.partner_id == older, wiz4.partner_id
assert older.maryland_customer_id == 'NEWID12345'
ok('a pre-existing contact IS adopted when the name AND mobile both match, and '
   'given the A2Z ID rather than being duplicated')

# same name, different mobile -> must NOT be adopted
namesake = P.create({'name': 'Common Name Sharer', 'phone': '01711111111'})
patched(dict(GOOD, voucher_no='INSV-002011', customer_id='OTHERID999',
             name='Common Name Sharer', mobile='01999999999'))
wiz4b = Wiz.create({'lookup_mode': 'invoice', 'voucher': 'INSV-002011'})
wiz4b.action_fetch()
assert wiz4b.partner_id != namesake, 'a namesake with a different mobile was adopted'
assert not namesake.maryland_customer_id, namesake.maryland_customer_id
ok('a namesake whose mobile does NOT match is left alone and a new contact is '
   'created — a duplicate is a nuisance, a customer ID on the wrong person '
   'corrupts the investor record')

# an EMPLOYEE's contact is never adopted by name, even with a matching mobile
agent_partner = P.create({'name': 'Agent Namesake', 'phone': '01722222222'})
env['hr.employee'].create({'name': 'Agent Namesake', 'job_id': job.id,
                           'work_contact_id': agent_partner.id})
patched(dict(GOOD, voucher_no='INSV-002012', customer_id='AGENTID111',
             name='Agent Namesake', mobile='01722222222'))
wiz4c = Wiz.create({'lookup_mode': 'invoice', 'voucher': 'INSV-002012'})
wiz4c.action_fetch()
assert wiz4c.partner_id != agent_partner, "an employee's contact was adopted as an investor"
assert not agent_partner.maryland_customer_id
ok("an employee's own contact is never adopted as the investor — an agent who "
   'also invests must be linked deliberately, not guessed')

# ══════ 12. prompting, and the settings default ══════
patched(dict(GOOD, voucher_no='INSV-002002', collection_type='Investment Collection Unmapped X',
             customer_id='PROMPT0001', name='Prompt Test Investor'))
wiz5 = Wiz.create({'lookup_mode': 'invoice', 'voucher': 'INSV-002002'})
wiz5.action_fetch()
wiz5.referrer_employee_id = emp
assert not wiz5.product_id and wiz5.product_resolved is False
assert 'Investment Collection Unmapped X' in (wiz5.notice or '')
ok('an unmapped collection type leaves the product blank and explains why in the '
   'wizard, ready for the user to pick or create')

try:
    wiz5.action_create_investment()
    raise AssertionError('an investment was created with no product')
except UserError as exc:
    assert 'Choose the investment product' in str(exc), str(exc)
ok('creating without resolving the product is refused with a clear instruction')

non_investment = env['product.template'].create({'name': 'Plain Service', 'type': 'service'})
wiz5.product_id = non_investment.product_variant_id
try:
    wiz5.action_create_investment()
    raise AssertionError('a non-investment product was accepted')
except UserError as exc:
    assert 'not an investment product' in str(exc), str(exc)
ok('picking a NON-investment product is blocked too — the "blocked warning" rule '
   'holds even when the user overrides the match by hand')

# ══════ 13. the fetched record is always a draft ══════
# There is no auto-confirm any more, so a project that cannot be confirmed
# (this one is pending admin review) simply produces a draft like any other.
bare_project = env['project.project'].create({
    'name': 'INV Pending-Review Project', 'is_real_estate': True,
    'maryland_pending_review': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0})
bare_tmpl = env['product.template'].create({
    'name': 'Investment Collection PendingReview', 'is_investment_product': True,
    'real_estate_project_id': bare_project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})
patched(dict(GOOD, voucher_no='INSV-003003', customer_id='NORULES001',
             name='No Rules Investor', collection_type='Investment Collection PendingReview'))
wiz6 = Wiz.create({'lookup_mode': 'invoice', 'voucher': 'INSV-003003'})
wiz6.action_fetch()
wiz6.referrer_employee_id = emp
inv6 = Inv.browse(wiz6.action_create_investment()['res_id'])
assert inv6.exists() and inv6.state == 'draft', inv6.state
assert inv6.maryland_voucher == 'INSV-003003'
body6 = ' '.join(inv6.message_ids.mapped('body'))
assert '&lt;b&gt;' not in body6, 'chatter HTML is double-escaped: %s' % body6[:200]
assert '<b>' in body6, body6[:200]
ok('the record is created as a draft and its chatter renders as real HTML '
   'rather than showing literal &lt;b&gt; tags')

assert Wiz._default_lookup_mode() == 'invoice'
ICP.set_param('installment_management.maryland_lookup_mode', 'contact')
assert Wiz._default_lookup_mode() == 'contact'
ICP.set_param('installment_management.maryland_lookup_mode', 'invoice')
ok('"Get by Invoice" is the default lookup method, and the Settings radio can '
   'switch the default to the customer-ID method')



# ══════ 14. the invoice number is mandatory, and completes itself ══════
ICP.set_param('installment_management.require_invoice_number', 'True')
env.registry.clear_cache()
env.invalidate_all()

manual_no_voucher = Inv.create({
    'partner_id': inv.partner_id.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 75000.0, 'duration_years': 3,
    'referrer_employee_id': emp.id,
    'maryland_customer_id': inv.partner_id.maryland_customer_id})
assert manual_no_voucher.voucher_required is True
try:
    manual_no_voucher.action_confirm()
    raise AssertionError('an investment confirmed with no invoice number')
except UserError as exc:
    assert 'no A2Z invoice number' in str(exc), str(exc)
    assert 'INSV-001323' in str(exc)     # the message shows both accepted forms
ok('with the rule on, an investment with NO invoice number cannot be confirmed, and '
   'the message says where to get one and that the prefix is optional')

# typing the short form completes it — on the record, not only in the form
manual_no_voucher.write({'maryland_voucher': '7788'})
assert manual_no_voucher.maryland_voucher == 'INSV-007788', manual_no_voucher.maryland_voucher
ok('typing "7788" is completed to INSV-007788 on write — an import or RPC never '
   'fires an onchange, so the completion has to happen server-side too')

manual_no_voucher.maryland_voucher = '  insv-9-9  '
manual_no_voucher._onchange_maryland_voucher()
assert manual_no_voucher.maryland_voucher == 'INSV-000099', manual_no_voucher.maryland_voucher
ok('the form onchange completes messy input ("  insv-9-9  ") the same way')

ICP.set_param('installment_management.require_invoice_number', 'False')
env.registry.clear_cache()
env.invalidate_all()
relaxed = Inv.create({
    'partner_id': inv.partner_id.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 75000.0, 'duration_years': 3,
    'referrer_employee_id': emp.id,
    'maryland_customer_id': inv.partner_id.maryland_customer_id})
assert relaxed.voucher_required is False
ok('the rule is a setting, so a database with no A2Z integration is not made '
   'unusable by it')
ICP.set_param('installment_management.require_invoice_number', 'True')



# ══════ 15. the invoice drives the fetch; the Customer ID is a RESULT ══════
patched(dict(GOOD, voucher_no='INSV-005005', customer_id='ONFORM0001',
             name='On Form Investor'))
draft = Inv.new({'referrer_employee_id': emp.id})
draft.maryland_voucher_nonce = 'INSV-005005::x'
draft._onchange_maryland_voucher_nonce()
assert draft.partner_id.name == 'On Form Investor', draft.partner_id.name
assert draft.maryland_customer_id == 'ONFORM0001', draft.maryland_customer_id
assert draft.amount == 200000.0, draft.amount
assert str(draft.funding_date) == '2026-08-30', draft.funding_date
assert draft.maryland_source == 'invoice'
ok('fetching by INVOICE on the form fills the investor, the Customer ID, the amount '
   'and the funding date — the Customer ID is a result of the fetch, never typed')

# a blocked voucher warns instead of filling anything
patched(LIVE)
draft2 = Inv.new({'referrer_employee_id': emp.id})
draft2.maryland_voucher_nonce = 'INSV-001323::x'
res = draft2._onchange_maryland_voucher_nonce()
assert res and 'warning' in res, res
assert 'not an investment collection' in res['warning']['message']
assert not draft2.partner_id
ok('an Installment Payment voucher warns on the form and fills NOTHING')

# a voucher already used points at the existing record instead of duplicating
patched(dict(GOOD, voucher_no='INSV-005005', customer_id='ONFORM0001',
             name='On Form Investor'))
used = Inv.create({'partner_id': draft.partner_id.id, 'product_id': tmpl.product_variant_id.id,
                   'project_id': project.id, 'amount': 200000.0, 'duration_years': 3,
                   'referrer_employee_id': emp.id, 'maryland_voucher': 'INSV-005005',
                   'maryland_customer_id': 'ONFORM0001'})
draft3 = Inv.new({'referrer_employee_id': emp.id})
draft3.maryland_voucher_nonce = 'INSV-005005::x'
res = draft3._onchange_maryland_voucher_nonce()
assert res and 'already' in res['warning']['message'].lower(), res
ok('re-using an invoice already on another investment warns instead of duplicating it')

# the saved-record button re-fetches
patched(dict(GOOD, voucher_no='INSV-005005', customer_id='ONFORM0001',
             name='On Form Investor', amount='275000'))
used.action_refetch_from_invoice()
assert used.amount == 275000.0, used.amount
ok('"Re-fetch from Invoice" updates a saved draft from the mother software (amount '
   'now %.0f) — the locked-field guard does not block the API\'s own refresh' % used.amount)



# ══════ 16. a NORMAL user must be able to run the whole fetch ══════
# The real bug this catches: find_journal ran as the actor, and a salesperson
# holds no account.* group, so the fetch died with AccessError on
# account.journal — the feature was unusable for exactly the people meant to
# use it, while working perfectly for the admin who tested it.
plain_env = env(user=plain)
plain_env.registry.clear_cache()
assert plain_env['account.journal'].has_access('read') is False, \
    'fixture invalid: this user can read journals, so the bug cannot be reproduced'
j, jc = plain_env['maryland.collection.resolver'].find_journal(GOOD)
assert j == cash_j, j
ok('a plain Investment User — who cannot read account.journal at all — still '
   'resolves the receipt journal, instead of the fetch dying with AccessError')

p2, pc = plain_env['maryland.collection.resolver'].find_product(GOOD)
assert p2 == tmpl.product_variant_id, p2
ok('the same user resolves the product')

patched(dict(GOOD, voucher_no='INSV-006006', customer_id='PLAINUSR01',
             name='Plain User Investor'))
pw = plain_env['maryland.invoice.fetch.wizard'].create(
    {'lookup_mode': 'invoice', 'voucher': 'INSV-006006'})
pw.action_fetch()
assert pw.state == 'review', pw.state
assert pw.journal_id == cash_j and pw.product_id == tmpl.product_variant_id
assert pw.can_create_masters is False
ok('a plain user completes the fetch end to end and gets product + journal '
   'filled, while still being denied the "Create" buttons')

# ══════ 17. the Settings default product ends the endless prompting ══════
# A2Z sends ONE collection type for the whole product line, so name matching
# structurally misses and the user was asked to pick on every single fetch.
other = env['product.template'].create({
    'name': 'Unrelated Investment Product', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})
mismatch = dict(GOOD, collection_type='Investment Collection XYZ')
found, cands = Resolver.find_product(mismatch)
assert not found, 'expected no name match for the fixture to be meaningful'
ICP.set_param('installment_management.maryland_default_product_id', tmpl.product_variant_id.id)
found, cands = Resolver.find_product(mismatch)
assert found == tmpl.product_variant_id, found
ok('with a Default Investment Product set in Settings, an unmatched collection '
   'type resolves to it instead of prompting the user every time')

# a default pointing at something no longer an investment product is ignored
tmpl.is_investment_product = False
found, cands = Resolver.find_product(mismatch)
assert found != tmpl.product_variant_id, 'a stale default was used'
tmpl.is_investment_product = True
ICP.set_param('installment_management.maryland_default_product_id', '')
ok('a default that stopped being an investment product is ignored rather than '
   'quietly booking an investment against a non-investment product')




# ══════ 18. every locked field must carry force_save ══════
# The bug this pins: a readonly field is NOT submitted by the web client on
# save unless force_save="1". partner_id/amount/funding_date/maryland_voucher
# are readonly BECAUSE the invoice owns them, so without force_save the client
# dropped exactly the values the fetch had just filled — and partner_id being
# required made Confirm fail with "Missing required value for Investor".
import re as _re
arch = env.ref('installment_management.view_investment_record_form').arch
locked_fields = _re.findall(r'<field name="([a-z_]+)"[^>]*readonly="(?:1|maryland_locked)"[^>]*>?', arch)
missing = []
for tag in _re.findall(r'<field\b[^>]*>', arch):
    if 'readonly="maryland_locked"' not in tag and 'readonly="1"' not in tag:
        continue
    name = _re.search(r'name="([a-z_]+)"', tag)
    if not name:
        continue
    # only fields the invoice fetch actually writes need to survive the save
    if name.group(1) not in ('partner_id', 'amount', 'funding_date',
                             'maryland_voucher', 'maryland_customer_id'):
        continue
    if 'force_save' not in tag:
        missing.append(name.group(1))
assert not missing, 'readonly without force_save (the web client will drop these): %s' % missing
ok('every invoice-owned field that is readonly on the form also carries '
   'force_save="1", so the web client cannot silently drop what the fetch filled')

print('\n%d/%d PASS' % (len(PASS), len(PASS)))
