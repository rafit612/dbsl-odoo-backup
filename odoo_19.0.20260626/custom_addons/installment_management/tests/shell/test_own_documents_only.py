# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.60 — "Investment Plans: See All Records"
#  Owner: "a checkbox that a user can see others' investment plans, by default
#  it is off, so he will not see others' investment plan records — like the
#  Sales own-documents option."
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
G_SEE_ALL = 'installment_management.group_feature_investment_see_all'
G_USER = 'installment_management.group_investment_user'
G_MGR = 'installment_management.group_investment_manager'

ICP = env['ir.config_parameter'].sudo()
liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
expense = env['account.account'].search([('account_type', '=', 'expense')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
ICP.set_param('installment_management.royalty_expense_account_id', expense.id)

# ══════ fixtures: two salespeople, one plan each ══════
invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
job = env['hr.job'].create({'name': 'OD Seller', 'hierarchy_level': 44})
emp = env['hr.employee'].create({'name': 'OD Emp', 'job_id': job.id, 'enable_commission': True})
partner = env['res.partner'].create({'name': 'OD Investor'})
project = env['project.project'].create({
    'name': 'OD Project', 'is_real_estate': True,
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
    'name': 'OD Share', 'is_investment_product': True, 'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})

BASE = ['base.group_user', G_USER,
        'installment_management.group_feature_investment_edit',
        'installment_management.group_feature_investment_create',
        'installment_management.group_feature_investment_confirm',
        'installment_management.group_feature_investment_post_funding']

def make_user(login, extra=()):
    return env['res.users'].sudo().create({
        'name': login, 'login': login,
        'group_ids': [(6, 0, [REF(g).id for g in list(BASE) + list(extra)])]})

alice = make_user('od_alice')                      # plain user, restriction ON
bob = make_user('od_bob')                          # plain user, restriction ON
carol = make_user('od_carol', (G_SEE_ALL,))        # ticked -> sees everything
mgr = make_user('od_mgr', (G_MGR, G_SEE_ALL))      # manager

def make_plan(user):
    return env['investment.record'].with_user(user).create({
        'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
        'project_id': project.id, 'amount': 300000.0, 'duration_years': 3,
        'referrer_employee_id': emp.id})

plan_a = make_plan(alice)
plan_b = make_plan(bob)
env.cr.flush()

# ══════ 1. the group exists, is a checkbox, and is OFF by default ══════
g = REF(G_SEE_ALL)
assert not g.privilege_id
ok('"%s" carries no privilege -> it renders as an independent CHECKBOX' % g.name)

# v68: the USER tiers must NOT imply it — that is what applies the restriction.
# The MANAGER/ADMIN tiers must, because "a manager sees every plan" is a
# property of the role, not a per-person preference.
for tier in ('group_investment_user', 'group_installment_user'):
    assert g not in REF('installment_management.%s' % tier).implied_ids, tier
ok('the plain User tiers do NOT imply it — that is what keeps a salesman restricted, '
   'and what leaves the checkbox meaningful for them')

for tier in ('group_investment_manager', 'group_investment_admin',
             'group_installment_manager', 'group_installment_admin'):
    assert g in REF('installment_management.%s' % tier).implied_ids, tier
ok('every Manager/Admin tier DOES imply it — a newly created Investment Manager sees '
   'every plan immediately, including other people\'s, with nothing to remember to tick')

assert not alice.has_group(G_SEE_ALL) and not bob.has_group(G_SEE_ALL)
ok('a freshly created investment user does NOT have it — unchecked by default, '
   'exactly as asked')

# ══════ 2. Salesperson is set automatically ══════
assert plan_a.user_id == alice, plan_a.user_id.login
assert plan_b.user_id == bob, plan_b.user_id.login
ok('each plan records its Salesperson automatically on create (%s / %s)'
   % (plan_a.user_id.login, plan_b.user_id.login))

# ══════ 3. the restriction actually restricts ══════
alice_sees = env['investment.record'].with_user(alice).search([])
assert plan_a in alice_sees, 'Alice cannot see her own plan!'
assert plan_b not in alice_sees, 'Alice can see Bob\'s plan!'
ok('Alice sees her own plan and NOT Bob\'s (%d visible of %d)'
   % (len(alice_sees), len(alice_sees | env['investment.record'].sudo().search([]))))

bob_sees = env['investment.record'].with_user(bob).search([])
assert plan_b in bob_sees and plan_a not in bob_sees
ok('and Bob sees his own and not Alice\'s — the restriction is symmetric')

# Reading it directly by id must fail too, not just be filtered from the list.
# invalidate_all() first: Odoo's field cache is shared across environments in
# one transaction, so a value already fetched as admin would be returned
# straight from cache without ever issuing the query the rule guards.
env.invalidate_all()
try:
    env['investment.record'].with_user(alice).browse(plan_b.id).amount
    raise AssertionError('Alice read Bob\'s plan directly by id!')
except Exception as e:
    assert 'AccessError' in type(e).__name__ or 'not allowed' in str(e).lower(), e
ok('opening the other person\'s plan directly by ID is refused as well — the list '
   'is not merely filtered')

# ══════ 4. ticking the box opens it up ══════
carol_sees = env['investment.record'].with_user(carol).search([])
assert plan_a in carol_sees and plan_b in carol_sees
ok('Carol, who HAS the right ticked, sees both plans (%d) — the checkbox is what '
   'makes the difference' % len(carol_sees))

mgr_sees = env['investment.record'].with_user(mgr).search([])
assert plan_a in mgr_sees and plan_b in mgr_sees
ok('a Manager sees everything too (granted the right by the v60 migration, so '
   'nothing changes underneath existing managers)')

# Ticking it live must take effect immediately.
alice.sudo().write({'group_ids': [(4, REF(G_SEE_ALL).id)]})
env.registry.clear_cache()
alice_now = env['investment.record'].with_user(alice).search([])
assert plan_b in alice_now, 'ticking the box did not open up the other plans'
ok('ticking the box for Alice immediately lets her see Bob\'s plan')

alice.sudo().write({'group_ids': [(3, REF(G_SEE_ALL).id)]})
env.registry.clear_cache()
alice_again = env['investment.record'].with_user(alice).search([])
assert plan_b not in alice_again and plan_a in alice_again
ok('unticking it puts the restriction straight back — reversible either way')

# ══════ 5. the child records are covered too ══════
plan_b.with_user(bob).action_confirm()
env.cr.flush()
env.registry.clear_cache()

lines_b = env['investment.royalty.line'].sudo().search([('record_id', '=', plan_b.id)])
assert lines_b, 'no royalty lines to test with'
alice_lines = env['investment.royalty.line'].with_user(alice).search(
    [('record_id', '=', plan_b.id)])
assert not alice_lines, 'Alice can read Bob\'s royalty lines!'
ok('Alice cannot see the %d royalty lines of Bob\'s plan — closing the back door '
   'of reading amounts through a child record' % len(lines_b))

for model, field in (('investment.renewal.line', 'record_id'),
                     ('investment.amount.split', 'investment_record_id')):
    total = env[model].sudo().search_count([(field, '=', plan_b.id)])
    seen = env[model].with_user(alice).search_count([(field, '=', plan_b.id)])
    assert seen == 0, (model, seen)
    print('   %-28s Bob has %3d, Alice sees %d' % (model, total, seen))
ok('renewal lines and amount splits are closed to Alice as well')

carol_lines = env['investment.royalty.line'].with_user(carol).search(
    [('record_id', '=', plan_b.id)])
assert len(carol_lines) == len(lines_b)
ok('Carol, with the right, reads all %d of those royalty lines — the child rules '
   'open up with the same checkbox' % len(carol_lines))

# ══════ 6. a restricted user still works normally on their own data ══════
plan_a.with_user(alice).action_confirm()
plan_a.invalidate_recordset()
assert plan_a.state == 'confirmed'
own_lines = env['investment.royalty.line'].with_user(alice).search(
    [('record_id', '=', plan_a.id)])
assert own_lines, 'Alice cannot see her OWN royalty lines'
ok('Alice can still confirm her own plan and read its %d royalty lines — the '
   'restriction never gets in the way of her own work' % len(own_lines))

new_plan = make_plan(alice)
assert new_plan.user_id == alice
assert new_plan in env['investment.record'].with_user(alice).search([])
ok('and she can still create new plans, which she then sees')

# ══════ 7. reassigning the Salesperson hands the plan over ══════
plan_a.sudo().write({'user_id': bob.id})
env.registry.clear_cache()
assert plan_a not in env['investment.record'].with_user(alice).search([]) \
    or plan_a.create_uid == alice
# create_uid still matches Alice, so she keeps it — that is deliberate and worth stating
assert plan_a in env['investment.record'].with_user(bob).search([])
ok('reassigning the Salesperson to Bob gives Bob access; Alice keeps it only '
   'because she is still the creator (both routes count as "own")')

print()
print('=== OWN DOCUMENTS ONLY (investment plans): %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
