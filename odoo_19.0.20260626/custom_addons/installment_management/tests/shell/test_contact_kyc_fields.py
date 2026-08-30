# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.75 — the fetched customer details must be VISIBLE on the contact,
#  the contact's "Customer ID" must be the A2Z one, and an OLD contact must be
#  able to get its ID and details filled in.
#
#  Reported: opening a legacy investor showed "Customer ID: A2Z202608046"
#  (Odoo's own ref) and no extra information anywhere. Cause: the KYC page was
#  invisible="not maryland_customer_id", and every legacy investor has no
#  Maryland ID — so the one place to enter the ID was hidden behind having
#  already entered it.
# ══════════════════════════════════════════════════════════════════════════
PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1)
env = env(user=_admin)
for _g in ('group_investment_admin', 'group_installment_manager'):
    env.user.group_ids = [(4, env.ref('installment_management.%s' % _g).id)]

P = env['res.partner']
form = env.ref('installment_management.view_partner_form_installment').arch_db

# ══════ 1. the KYC page is no longer hidden ══════
assert 'invisible="not maryland_customer_id"' not in form.split('name="maryland_kyc"')[0][-200:], form[:0]
page = form[form.index('name="maryland_kyc"'):]
assert 'invisible="not maryland_customer_id"' not in page[:120], page[:200]
ok('the customer-info page is always available — it is no longer hidden on exactly '
   'the contacts that still need their ID entered')

# ══════ 2. the extra fields the API returns are all on the form ══════
API_FIELDS = ['fathers_name', 'mothers_name', 'present_address', 'permanent_address',
              'nid', 'occupation', 'date_of_birth', 'religion', 'nationality', 'district']
missing = [f for f in API_FIELDS if 'name="%s"' % f not in form]
assert not missing, missing
for f in API_FIELDS:
    assert f in P._fields, f
ok('every extra field the A2Z API returns is present on the contact form: %s'
   % ', '.join(API_FIELDS))

# ══════ 3. "Customer ID" on the contact is the A2Z one, not Odoo's ══════
head = form[:form.index('name="maryland_kyc"')]
assert 'name="maryland_customer_id" string="Customer ID"' in head, head[-400:]
assert 'name="customer_code" string="Odoo Ref"' in head
ok('the Customer ID shown on the contact header is the A2Z one; Odoo\'s own ref is '
   'relabelled "Odoo Ref" and tucked away')

lst = env.ref('installment_management.view_partner_tree_customer_code').arch_db
srch = env.ref('installment_management.view_res_partner_filter_customer_code').arch_db
assert 'name="maryland_customer_id" string="Customer ID"' in lst
assert 'maryland_customer_id' in srch
ok('the contact list column and search bar use the A2Z Customer ID too')

# ══════ 4. an OLD contact can be given an ID and refreshed ══════
legacy = P.create({'name': 'KYC Legacy Investor'})
assert not legacy.maryland_customer_id
assert not legacy.nid and not legacy.fathers_name
ok('a legacy contact starts with no Customer ID and no extra details — the state of '
   'every investor on production today')

# The ID field is editable (not readonly) so it can be filled in by hand.
legacy.write({'maryland_customer_id': 'KYCTEST0001'})
assert legacy.maryland_customer_id == 'KYCTEST0001'
ok('its Customer ID can be typed in directly — that is the backfill route for old '
   'contacts')

# Pressing Fetch with no ID must explain itself rather than fail obscurely.
blank = P.create({'name': 'KYC No ID'})
try:
    blank.action_fetch_from_maryland()
    raise AssertionError('fetch with no ID should be refused')
except Exception as e:
    assert 'Customer ID first' in str(e), str(e)[:140]
ok('pressing Fetch with no Customer ID says to enter one first')

# ══════ 5. the fetch writes the details onto THAT contact ══════
API_ROW = {
    'customer_id': 'KYCTEST0001', 'name': 'KYC Legacy Investor',
    'fathers_name': 'Abdul Karim', 'mothers_name': 'Rahima Begum',
    'present_address': 'Dhaka', 'permanent_address': 'Comilla',
    'nid': '1234567890', 'occupation': 'Business', 'religion': 'Islam',
    'nationality': 'Bangladeshi', 'district': 'Dhaka', 'dob': '1985-04-12',
    'mobile': '01700000000', 'email': 'kyc.legacy@example.com',
}
vals = P._maryland_partner_vals(API_ROW)
vals.pop('maryland_customer_id', None)
legacy.write(vals)
legacy.invalidate_recordset()
assert legacy.fathers_name == 'Abdul Karim', legacy.fathers_name
assert legacy.mothers_name == 'Rahima Begum'
assert legacy.nid == '1234567890'
assert legacy.present_address == 'Dhaka' and legacy.permanent_address == 'Comilla'
assert legacy.occupation == 'Business' and legacy.religion == 'Islam'
assert legacy.nationality == 'Bangladeshi' and legacy.district == 'Dhaka'
assert str(legacy.date_of_birth) == '1985-04-12', legacy.date_of_birth
ok('the API payload maps onto all ten extra fields — father, mother, NID, both '
   'addresses, occupation, religion, nationality, district and date of birth')

assert legacy.mobile if 'mobile' in P._fields else True
assert legacy.email == 'kyc.legacy@example.com'
ok('contact details (email/phone) come across in the same fetch')

# ══════ 6. a plan linked to that contact now shows the ID ══════
inv_pt = env['installment.payment.type'].search([('code','=','INVEST')], limit=1)
env['hr.job'].with_context(active_test=False).search([]).write({'hierarchy_level': 0})
proj = env['project.project'].create({
    'name': 'KYC Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0})
tmpl = env['product.template'].create({
    'name': 'KYC Share', 'is_investment_product': True, 'real_estate_project_id': proj.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 9e7})
plan = env['investment.record'].create({
    'partner_id': legacy.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': proj.id, 'amount': 100000.0, 'duration_years': 3})
plan.invalidate_recordset()
assert plan.partner_maryland_customer_id == 'KYCTEST0001', plan.partner_maryland_customer_id
ok('once the contact has its ID, every plan of that investor carries it too — so the '
   'list, search and PDF pick it up with no further work')

print()
print('=== CONTACT KYC FIELDS + BACKFILL: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
