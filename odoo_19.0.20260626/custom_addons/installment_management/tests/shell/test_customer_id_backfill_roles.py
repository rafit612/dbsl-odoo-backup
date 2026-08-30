# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.73 — can a salesman / sales manager / admin set a Customer ID
#  and fetch it onto an EXISTING (already confirmed) investment plan?
#
#  Probed against production first, where all three failed:
#    * res.partner had NO acl rows in this module at all, so
#      "Customer: Edit" — which the manager tiers already imply — granted
#      nothing, and even an Investment Admin got
#      "You are not allowed to create 'Contact' (res.partner) records."
#    * a salesman additionally could not SEE other people's plans (by design).
# ══════════════════════════════════════════════════════════════════════════
PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1)
env = env(user=_admin)
for _g in ('group_investment_admin', 'group_installment_manager'):
    env.user.group_ids = [(4, env.ref('installment_management.%s' % _g).id)]

REF = env.ref
ICP = env['ir.config_parameter'].sudo()
ICP.set_param('installment_management.investment_liability_account_id',
              env['account.account'].search([('account_type','=','liability_current')], limit=1).id)
ICP.set_param('installment_management.royalty_expense_account_id',
              env['account.account'].search([('account_type','=','expense')], limit=1).id)

Inv = env['investment.record']
P = env['res.partner']
invest_pt = env['installment.payment.type'].search([('code','=','INVEST')], limit=1)

env['hr.job'].with_context(active_test=False).search([]).write({'hierarchy_level': 0})
job = env['hr.job'].create({'name': 'BF Seller', 'hierarchy_level': 8, 'enable_commission': True})
emp = env['hr.employee'].create({'name': 'BF Emp', 'job_id': job.id, 'enable_commission': True})
project = env['project.project'].create({
    'name': 'BF Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0})
env['designation.commission.rule'].create({
    'designation_level_id': job.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                    'rate_type': 'percent', 'rate': 2.0, 'next_rate': 1.0})]})
tmpl = env['product.template'].create({
    'name': 'BF Share', 'is_investment_product': True, 'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})

# An OLD plan: confirmed before the rule existed, so it carries no Customer ID.
old_partner = P.create({'name': 'BF Legacy Investor'})
old_plan = Inv.create({'partner_id': old_partner.id, 'product_id': tmpl.product_variant_id.id,
                       'project_id': project.id, 'amount': 300000.0, 'duration_years': 3,
                       'referrer_employee_id': emp.id})
old_plan.action_confirm()
assert old_plan.state == 'confirmed' and not old_plan.maryland_customer_id
ok('set up an OLD confirmed plan with no Customer ID — the shape of the 40 on production')

# A customer that already exists in Contacts (the common backfill case).
known = P.create({'name': 'BF Known Customer', 'maryland_customer_id': 'BFKNOWN001'})

BASE = ['base.group_user',
        'installment_management.group_feature_investment_edit',
        'installment_management.group_feature_investment_create',
        'installment_management.group_feature_investment_confirm',
        'installment_management.group_feature_investment_post_funding']

def make(label, extra):
    return env['res.users'].sudo().create({
        'name': label, 'login': label.replace(' ', '_').lower(),
        'group_ids': [(6, 0, [REF(g).id for g in BASE + extra])]})

salesman = make('BF salesman', ['installment_management.group_investment_user'])
manager  = make('BF manager',  ['installment_management.group_investment_manager'])
admin_u  = make('BF admin',    ['installment_management.group_investment_admin'])

# ── the right that was doing nothing now grants contact access ──
assert manager.has_group('installment_management.group_feature_customer_edit')
assert P.with_user(manager).has_access('create'), 'manager still cannot create a contact'
assert P.with_user(manager).has_access('write')
ok('"Customer: Edit" — which Manager/Admin already imply — now really grants contact '
   'create/write; before this it had no ACL rows at all and granted nothing')

# ── manager and admin can set the ID on an existing confirmed plan ──
for label, u in (('Sales Manager', manager), ('Admin', admin_u)):
    old_plan.with_user(u).write({'maryland_customer_id': 'bfknown001'})
    old_plan.invalidate_recordset()
    assert old_plan.maryland_customer_id == 'BFKNOWN001', old_plan.maryland_customer_id
ok('a Sales Manager and an Admin can both type a Customer ID onto an ALREADY '
   'CONFIRMED plan, and it is upper-cased on the way in')

# ── the fetch itself now completes for all three roles ──
for label, u in (('Salesman', salesman), ('Sales Manager', manager), ('Admin', admin_u)):
    vals, warn = old_plan.with_user(u)._maryland_resolve_lookup('bfknown001')
    assert warn is None, (label, warn)
    assert vals.get('partner_id') == known.id, (label, vals)
ok('the FETCH completes for salesman, sales manager and admin alike — it resolves the '
   'existing contact and returns them as the investor')

# ── and it links: the investor is switched to the fetched customer ──
old_plan.with_user(manager).write(
    old_plan.with_user(manager)._maryland_resolve_lookup('BFKNOWN001')[0])
old_plan.invalidate_recordset()
assert old_plan.partner_id == known
assert old_plan.partner_maryland_customer_id == 'BFKNOWN001'
ok('applying the fetch links the plan to that customer and the plan now carries the '
   'Customer ID (%s) for list, search and PDF' % old_plan.partner_maryland_customer_id)

# ── a salesman still only sees his OWN plans (v60 rule, unchanged) ──
others = Inv.with_user(salesman).search([('id', '=', old_plan.id)])
assert not others, 'the own-documents rule stopped applying'
ok('a salesman still cannot even SEE a plan that is not his — so he can backfill his '
   'own plans, but the 40 legacy ones belong to whoever owns them')

own = Inv.with_user(salesman).create({
    'partner_id': old_partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 120000.0, 'duration_years': 3,
    'referrer_employee_id': emp.id})
own.with_user(salesman).write(
    own.with_user(salesman)._maryland_resolve_lookup('BFKNOWN001')[0])
own.invalidate_recordset()
assert own.partner_id == known
ok('on his OWN plan the salesman can fetch and link end to end, with no manager needed')

# ── nothing was widened: a salesman still is not a contact manager ──
assert not salesman.has_group('installment_management.group_feature_customer_edit')
assert not P.with_user(salesman).has_access('write')
ok('the salesman still cannot edit contacts by hand — the fetch works because the '
   'upsert is API-sourced and runs elevated, not because contacts were opened up')

# ══════ v74: the salesman gets Customer: Edit by default, still removable ══════
g = REF('installment_management.group_feature_customer_edit')
for tier in ('group_investment_user', 'group_installment_user'):
    implied = REF('installment_management.%s' % tier).implied_ids
    assert g not in implied, tier
ok('the User tier does NOT imply Customer: Edit — that is what keeps it REMOVABLE '
   'per salesman rather than ticked-and-disabled')

default_group = REF('base.default_user_group')
assert g in default_group.implied_ids
ok('it is on base.default_user_group, so a newly created salesman starts with it ON '
   'by default, exactly as asked')

# A salesman WITH the right can create a customer and correct a fresh one...
sales2 = make('BF salesman2', ['installment_management.group_investment_user',
                               'installment_management.group_feature_customer_edit'])
made = P.with_user(sales2).create({'name': 'BF Salesman Made This'})
assert made.exists()
made.with_user(sales2).write({'phone': '01712345678'})
ok('a salesman WITH the right can create a customer and correct one that has not '
   'transacted yet')

# ...but the existing guard still stops him touching a real investor's record.
try:
    known.with_user(sales2).write({'name': 'HIJACKED'})
    raise AssertionError('a salesman rewrote a contact that has investments')
except Exception as e:
    assert 'AccessError' in type(e).__name__ or 'not allowed' in str(e).lower(), str(e)[:140]
ok('he still CANNOT edit a contact that already has an investment or plan — the '
   '"No Write on Existing Customers" rule is untouched, so this is not a licence to '
   'rewrite investors')

# And an admin can still take it away from one individual.
sales2.sudo().write({'group_ids': [(3, g.id)]})
env.registry.clear_cache()
assert not sales2.has_group('installment_management.group_feature_customer_edit')
assert not P.with_user(sales2).has_access('create')
ok('an admin can untick it for one individual salesman and contact creation stops '
   'for him alone — per-user, as asked')

print()
print('=== CUSTOMER ID BACKFILL BY ROLE: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
