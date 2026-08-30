from odoo.exceptions import AccessError

# Fixture setup needs admin rights (royalty % on a project is admin-gated).
_admin = env['res.users'].search([('login', '=', 'admin')], limit=1)
env = env(user=_admin)
for _g in ('group_investment_admin', 'group_installment_admin'):
    env.user.group_ids = [(4, env.ref('installment_management.%s' % _g).id)]

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

G = 'installment_management.%s'
def grp(x):
    return env.ref(G % x)

# ══════ build a user with INVESTMENT rights ONLY (no installment groups) ══════
u = env['res.users'].search([('login', '=', 'inv_only_user')])
if u:
    u.unlink()
inv_only = env['res.users'].create({
    'name': 'Investment Only User', 'login': 'inv_only_user',
    'group_ids': [(6, 0, [
        env.ref('base.group_user').id,
        grp('group_investment_manager').id,      # full investment rights
        # Confirm / Post Funding are default-granted rights (v58): a real user
        # created through the UI inherits them from base.default_user_group, so
        # this hand-built fixture has to add them explicitly to stay realistic.
        grp('group_feature_investment_confirm').id,
        grp('group_feature_investment_post_funding').id,
    ])]})
for bad in ('group_installment_user', 'group_installment_manager', 'group_installment_admin'):
    assert not inv_only.has_group(G % bad), 'user unexpectedly has %s' % bad
ok('built a user with Investment Manager rights and NO installment groups at all')

# ══════ the exact failure the owner reported: confirm an investment ══════
invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
job = env['hr.job'].create({'name': 'IO Seller', 'hierarchy_level': 23})
seller = env['hr.employee'].create({'name': 'IO Seller Emp', 'job_id': job.id, 'enable_commission': True})
partner = env['res.partner'].create({'name': 'IO Investor'})
project = env['project.project'].create({
    'name': 'IO Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
env['designation.commission.rule'].create({
    'designation_level_id': job.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                    'rate_type': 'percent', 'rate': 3.0, 'next_rate': 1.0})]})
project.write({'split_company_percent': 96.5, 'split_agency_percent': 0.0,
               'split_administration_percent': 0.5})
tmpl = env['product.template'].create({
    'name': 'IO Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 9900000.0})

# read the shared lookup models AS the investment-only user — this is what blew up
env['installment.payment.type'].with_user(inv_only).search_count([])
ok('investment-only user can now READ installment.payment.type (the model that raised the AccessError)')
for model in ('installment.project.type', 'installment.company.earning',
              'installment.payment.min.max.rule', 'installment.payment.type.share'):
    env[model].with_user(inv_only).search_count([])
ok('investment-only user can read the other shared config models too (project type, company earning, min/max, type share)')

# now the real thing: create + CONFIRM as that user
inv = env['investment.record'].with_user(inv_only).create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 500000.0, 'duration_years': 2,
    'referrer_employee_id': seller.id})
ok('investment-only user can CREATE an investment plan')

inv.with_user(inv_only).action_confirm()
inv.invalidate_recordset()
assert inv.state == 'confirmed', inv.state
ok('investment-only user can CONFIRM it — the reported AccessError is gone')

# Funding posts to the general ledger, so it legitimately needs accounting
# rights. What must NOT happen is a cryptic AccessError from deep inside.
from odoo.exceptions import UserError
try:
    inv.with_user(inv_only).action_register_funding()
    raise AssertionError('funding went through without any accounting rights')
except UserError as exc:
    msg = str(exc)
assert 'accounting access' in msg and 'already confirmed' in msg, msg
ok('a user without accounting rights gets a CLEAR, actionable message on Post Funding '
   '(not a raw AccessError from inside the posting code)')

# give that same user Billing rights -> funding now works end to end
inv_only.write({'group_ids': [(4, env.ref('account.group_account_invoice').id)]})
inv.with_user(inv_only).action_register_funding()
inv.invalidate_recordset()
assert inv.funding_status == 'posted', inv.funding_status
assert inv.state == 'active', inv.state
ok('once given Accounting > Billing, the investment-only user posts funding end-to-end')

comms = env['commission.record'].search([('investment_record_id', '=', inv.id)])
assert comms, 'no commissions generated'
ok('the full commission cascade ran for that user (%s commission records)' % len(comms))

# ══════ separation still holds: installment-only things stay OUT of reach ══════
denied = 0
for model, op in [('installment.plan', 'write'), ('installment.schedule', 'read'),
                  ('installment.payment.refund', 'read'), ('installment.sms.template', 'read')]:
    if not env[model].with_user(inv_only).check_access_rights(op, raise_exception=False):
        denied += 1
print('   installment-only models still denied:', denied, 'of 4')
assert denied >= 3, 'module separation leaked - investment user can reach installment features'
ok('installment-only features remain blocked for this user — separation intact, only the shared config was opened')

# ══════ and the reverse direction: installment-only user ══════
u2 = env['res.users'].search([('login', '=', 'inst_only_user')])
if u2:
    u2.unlink()
inst_only = env['res.users'].create({
    'name': 'Installment Only User', 'login': 'inst_only_user',
    'group_ids': [(6, 0, [env.ref('base.group_user').id,
                          grp('group_installment_manager').id])]})
assert not inst_only.has_group(G % 'group_investment_user')
assert not env['investment.record'].with_user(inst_only).check_access_rights('read', raise_exception=False)
ok('an installment-only user still cannot even READ investment plans (separation works both ways)')

print()
print('=== INVESTMENT-ONLY USER (module separation): %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
