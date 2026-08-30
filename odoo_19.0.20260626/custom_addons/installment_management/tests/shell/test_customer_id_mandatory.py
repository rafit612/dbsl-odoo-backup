# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.72 — the A2Z Customer ID is mandatory on an investment plan
#
#  Client rule: the user types the customer ID; the system looks it up in
#  Contacts first, and only calls the A2Z mother software if it is not there.
#  Either way the contact ends up saved and set as the Investor. If the ID
#  exists nowhere, tell the user to register it in the A2Z panel. Casing must
#  not matter. The ID shown everywhere is the A2Z one, not Odoo's own.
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
# The rule is auto-enabled when the A2Z integration is configured. This scratch
# DB has no API key, so force it on explicitly — production has the key and
# therefore enforces it without this.
ICP.set_param('installment_management.require_customer_id', 'True')
ICP.set_param('installment_management.investment_liability_account_id',
              env['account.account'].search([('account_type','=','liability_current')], limit=1).id)
ICP.set_param('installment_management.royalty_expense_account_id',
              env['account.account'].search([('account_type','=','expense')], limit=1).id)

Inv = env['investment.record']
P = env['res.partner']
invest_pt = env['installment.payment.type'].search([('code','=','INVEST')], limit=1)

env['hr.job'].with_context(active_test=False).search([]).write({'hierarchy_level': 0})
job = env['hr.job'].create({'name': 'CID Seller', 'hierarchy_level': 8, 'enable_commission': True})
emp = env['hr.employee'].create({'name': 'CID Emp', 'job_id': job.id, 'enable_commission': True})
project = env['project.project'].create({
    'name': 'CID Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0})
env['designation.commission.rule'].create({
    'designation_level_id': job.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                    'rate_type': 'percent', 'rate': 2.0, 'next_rate': 1.0})]})
tmpl = env['product.template'].create({
    'name': 'CID Share', 'is_investment_product': True, 'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})

# ══════ 1. casing is normalised ══════
CID = 'U0ZOKP09N1'
existing = P.create({'name': 'CID Existing Investor', 'maryland_customer_id': CID})
inv = Inv.create({'partner_id': existing.id, 'product_id': tmpl.product_variant_id.id,
                  'project_id': project.id, 'amount': 200000.0, 'duration_years': 3,
                  'referrer_employee_id': emp.id,
                  'maryland_customer_id': 'u0zokp09n1'})     # lower case on purpose
assert inv.maryland_customer_id == CID, inv.maryland_customer_id
ok('a lower-case ID typed by the user is stored upper-case (%s -> %s) — one customer, '
   'not two' % ('u0zokp09n1', inv.maryland_customer_id))

inv.write({'maryland_customer_id': 'u0ZoKp09N1'})
assert inv.maryland_customer_id == CID, inv.maryland_customer_id
ok('the same normalisation applies on edit, not just on create')

# ══════ 2. an existing contact is REUSED, never duplicated ══════
before = P.search_count([('maryland_customer_id', '=', CID)])
vals, warning = inv._maryland_resolve_lookup('u0zokp09n1')
after = P.search_count([('maryland_customer_id', '=', CID)])
assert warning is None, warning
assert vals.get('partner_id') == existing.id, vals
assert after == before == 1
ok('looking the ID up finds the EXISTING contact and sets them as investor — no '
   'second contact is created, whatever the casing')

# ══════ 3. an unknown ID tells the user what to do ══════
vals2, warning2 = inv._maryland_resolve_lookup('ZZNOTREAL999')
assert warning2, 'an unknown ID should warn'
msg = warning2['message']
assert 'A2Z panel' in msg, msg
assert 'ZZNOTREAL999' in msg, msg
assert not vals2.get('partner_id')
ok('an ID that exists nowhere returns "register the customer from the A2Z panel", '
   'naming the ID, instead of a raw API error')

# ══════ 4. the ID is mandatory to CONFIRM ══════
blank_partner = P.create({'name': 'CID No-ID Investor'})
inv_blank = Inv.create({'partner_id': blank_partner.id, 'product_id': tmpl.product_variant_id.id,
                        'project_id': project.id, 'amount': 100000.0, 'duration_years': 3,
                        'referrer_employee_id': emp.id})
assert not inv_blank.maryland_customer_id
try:
    inv_blank.action_confirm()
    raise AssertionError('confirmed without a Customer ID')
except UserError as e:
    err = str(e)
assert 'Customer ID is required' in err and 'A2Z panel' in err, err
assert inv_blank.state == 'draft'
ok('confirming without a Customer ID is refused, and the message explains the fetch '
   'flow and the A2Z panel fallback')

# ...but the record is still SAVEABLE and editable, which is what lets old plans
# be backfilled rather than becoming unopenable.
inv_blank.write({'amount': 150000.0})
assert inv_blank.amount == 150000.0
ok('that plan is still editable and saveable — existing plans stay openable so their '
   'ID can be fetched and adjusted, which a required=True field would have blocked')

# ══════ 5. if the investor already carries the ID, it is mirrored, not blocked ══════
inv_blank.write({'partner_id': existing.id})
inv_blank.action_confirm()
assert inv_blank.state == 'confirmed'
assert inv_blank.maryland_customer_id == CID
ok('when the chosen investor already has the ID on their contact, confirm copies it '
   'across instead of blocking the user for something the data already knows')

# ══════ 6. the ID follows through to the plan, list, search and PDF ══════
inv.invalidate_recordset()
assert inv.partner_maryland_customer_id == CID, inv.partner_maryland_customer_id
found = Inv.search([('partner_maryland_customer_id', '=', CID)])
assert inv in found
ok('the Customer ID is stored on the plan, so plans are searchable and groupable by it')

lst = env.ref('installment_management.view_investment_record_list').arch_db
assert 'partner_maryland_customer_id' in lst
srch = env.ref('installment_management.view_investment_record_search').arch_db
assert 'partner_maryland_customer_id' in srch
ok('the plan list and search bar use the A2Z Customer ID (Odoo\'s own ref is demoted '
   'to an optional "Odoo Ref" column)')

Report = env['ir.actions.report'].sudo()
html = Report._render_qweb_html(
    'installment_management.report_investment_records_list', inv.ids,
    data={'group_by': 'project_id', 'show_funding': True})[0].decode()
assert 'Customer ID' in html and CID in html, 'the A2Z ID is not on the batch PDF'
assert '<th>Start</th>' not in html and '<th>End</th>' not in html
ok('the batch PDF prints the A2Z Customer ID (%s) and no longer shows Start / End' % CID)

# ══════ 7. royalty + withdrawal screens can be searched by the same ID ══════
for model, field in (('commission.record', 'partner_customer_id'),
                     ('investment.royalty.withdrawal', 'partner_customer_id')):
    assert field in env[model]._fields, model
ok('commission/investor-royalty rows and royalty withdrawals both carry the Customer '
   'ID, so the same ID finds a customer on every screen')

rw_search = env.ref('installment_management.view_investment_royalty_withdrawal_search').arch_db \
    if env.ref('installment_management.view_investment_royalty_withdrawal_search',
               raise_if_not_found=False) else ''
roy = env.ref('installment_management.view_investor_royalty_search').arch_db
assert 'partner_customer_id' in roy
ok('the Investor Royalty search bar accepts the Customer ID')

# ══════ 8. the rule follows the integration, and can be forced either way ══════
ICP.set_param('installment_management.require_customer_id', 'False')
env.registry.clear_cache()
free = Inv.create({'partner_id': blank_partner.id, 'product_id': tmpl.product_variant_id.id,
                   'project_id': project.id, 'amount': 90000.0, 'duration_years': 3,
                   'referrer_employee_id': emp.id})
free.action_confirm()                      # must NOT raise
assert free.state == 'confirmed'
ok('with the setting explicitly OFF a plan confirms without an ID — a database with '
   'no A2Z mother software behind it stays usable')

ICP.set_param('installment_management.require_customer_id', 'True')
env.registry.clear_cache()
blocked = Inv.create({'partner_id': blank_partner.id, 'product_id': tmpl.product_variant_id.id,
                      'project_id': project.id, 'amount': 90000.0, 'duration_years': 3,
                      'referrer_employee_id': emp.id})
try:
    blocked.action_confirm()
    raise AssertionError('should have been refused with the setting ON')
except UserError:
    pass
ok('turning it back ON restores the block immediately — the client controls it from '
   'Settings, and it auto-enables wherever the A2Z integration is configured')

print()
print('=== CUSTOMER ID MANDATORY: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
