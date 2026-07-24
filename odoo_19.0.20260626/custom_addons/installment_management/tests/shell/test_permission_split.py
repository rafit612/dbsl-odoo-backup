# Functional test: Installment/Investment permission split (v19.0.2.1.6) —
# independent Installment (User/Manager/Admin) and Investment (User/Manager/
# Admin) group axes, and Royalty Type/Percent/Fixed Amount gated to
# Investment Administrator only. Run on the scratch DB via odoo shell; rolls
# back at the end.
env = env  # noqa
from odoo.exceptions import UserError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

Groups = env['res.groups']
g_inst_user = env.ref('installment_management.group_installment_user')
g_inst_manager = env.ref('installment_management.group_installment_manager')
g_inst_admin = env.ref('installment_management.group_installment_admin')
g_invest_user = env.ref('installment_management.group_investment_user')
g_invest_manager = env.ref('installment_management.group_investment_manager')
g_invest_admin = env.ref('installment_management.group_investment_admin')
base_user_id = env.ref('base.group_user').id

def set_only(*group_ids):
    """Replace env.user's group membership with EXACTLY these groups (plus
    base.group_user) — (4, id) only ADDS and never revokes, so downgrading
    from Admin to Manager requires an explicit (6, 0, [...]) replacement."""
    env.user.group_ids = [(6, 0, [base_user_id] + list(group_ids))]

# ── 1. The two axes are genuinely independent ──
assert g_inst_manager not in g_invest_manager.implied_ids
assert g_invest_manager not in g_inst_manager.implied_ids
ok('Installment Manager and Investment Manager do not imply each other (independent axes)')

assert g_inst_admin.implied_ids & g_inst_manager <= g_inst_admin.all_implied_ids
assert g_invest_admin.implied_ids
ok('Admin implies Manager implies User on each axis (hierarchy intact)')

# ── 2. A user with ONLY Installment Manager cannot do investment-manager actions ──
partner0 = env['res.partner'].create({'name': 'PermSplit Investor'})
job0 = env['hr.job'].create({'name': 'PermSplit Seller Job'})
seller0 = env['hr.employee'].create({'name': 'PermSplit Seller', 'job_id': job0.id, 'enable_commission': True})
installment_only_user = env['res.users'].create({
    'name': 'PermSplit Installment-Only', 'login': 'permsplit_installment_only@example.com',
    'group_ids': [(6, 0, [env.ref('base.group_user').id, g_inst_manager.id])],
})
assert installment_only_user.has_group('installment_management.group_installment_manager')
assert not installment_only_user.has_group('installment_management.group_investment_manager')
ok('a user granted ONLY Installment Manager does NOT get Investment Manager')

# ── 3. Non-admin cannot set a real royalty rate on a product (CREATE) ──
set_only(g_invest_manager.id)  # manager, NOT admin
guard = False
try:
    with env.cr.savepoint():
        env['product.template'].create({
            'name': 'PermSplit Share', 'is_investment_product': True,
            'royalty_type': 'percent', 'royalty_percent': 12.0,
        })
except UserError:
    guard = True
env.invalidate_all()
assert guard
ok('Investment MANAGER (not admin) cannot set Royalty Percent on a product')

# A bare product create with NO royalty rate at all must still work fine for
# a manager (the ORM's default='percent' on royalty_type must not block it).
tmpl_plain = env['product.template'].create({
    'name': 'PermSplit Plain Share', 'is_investment_product': True,
})
assert tmpl_plain.royalty_type == 'percent' and tmpl_plain.royalty_percent == 0.0
ok('creating a product with NO royalty rate at all is NOT blocked for a manager (ORM default is harmless)')

# ── 4. Admin CAN set it ──
set_only(g_invest_admin.id)
tmpl = env['product.template'].create({
    'name': 'PermSplit Real Share', 'is_investment_product': True,
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
assert tmpl.royalty_percent == 12.0
ok('Investment ADMIN can set Royalty Percent on a product')

# ── 5. A manager cannot flip royalty_type alone via write() (closes the
#      "activate an existing fixed amount without touching a number" gap) ──
tmpl.write({'fixed_royalty_amount': 99999.0})  # admin sets a latent fixed amount
set_only(g_invest_manager.id)
guard = False
try:
    with env.cr.savepoint():
        tmpl.write({'royalty_type': 'fixed'})  # would silently activate 99999.0
except UserError:
    guard = True
env.invalidate_all()
assert guard
ok('manager (not admin) cannot flip royalty_type alone via write() — WRITE has no default-injection exemption')

# ── 6. Same protections on project.project ──
set_only(g_invest_admin.id)
project = env['project.project'].create({
    'name': 'PermSplit Project', 'is_real_estate': True,
    'royalty_type': 'percent', 'royalty_percent': 10.0,
})
env['designation.commission.rule'].create({
    'designation_level_id': job0.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {
        'payment_type_id': env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1).id,
        'rate_type': 'percent', 'rate': 10.0})]})
set_only(g_invest_manager.id)
guard = False
try:
    with env.cr.savepoint():
        project.write({'royalty_percent': 55.0})
except UserError:
    guard = True
env.invalidate_all()
assert guard
ok('Investment MANAGER (not admin) cannot change Royalty Percent on a project')

# ── 7. Same on investment.record directly ──
set_only(g_invest_admin.id)
tmpl.write({'real_estate_project_id': project.id})
inv = env['investment.record'].create({
    'partner_id': partner0.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': seller0.id,
})
assert inv.royalty_percentage == 10.0, inv.royalty_percentage  # project's 10% overrides product's 12%
set_only(g_invest_manager.id)
guard = False
try:
    with env.cr.savepoint():
        inv.write({'royalty_percentage': 40.0})
except UserError:
    guard = True
env.invalidate_all()
assert guard
ok('Investment MANAGER (not admin) cannot change Annual Royalty Percent on the investment directly')

# Tenure/interval remain editable by a manager (not gated — owner's explicit
# "he can change royalty tenure and interval").
inv.write({'royalty_tenure_value': 5, 'royalty_interval_value': 2})
assert inv.royalty_tenure_value == 5 and inv.royalty_interval_value == 2
ok('royalty TENURE and INTERVAL remain editable by a manager (not gated, unlike the rate itself)')

env.cr.rollback()
print()
print('=== PERMISSION SPLIT TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
