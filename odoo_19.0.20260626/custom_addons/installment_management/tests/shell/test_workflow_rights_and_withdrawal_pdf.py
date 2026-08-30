# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.58
#   1. Confirm / Post Funding as DEFAULT-GRANTED, admin-REMOVABLE rights
#   2. Withdrawal company/agency deduction figures: Admin / Sales Manager only
#   3. Two withdrawal PDFs — employee copy (no deductions) + internal copy
# ══════════════════════════════════════════════════════════════════════════
from odoo.exceptions import UserError, AccessError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1)
env = env(user=_admin)
for _g in ('group_investment_admin', 'group_installment_manager'):
    env.user.group_ids = [(4, env.ref('installment_management.%s' % _g).id)]

REF = env.ref
G_CONFIRM = 'installment_management.group_feature_investment_confirm'
G_FUND = 'installment_management.group_feature_investment_post_funding'
G_INV_USER = 'installment_management.group_investment_user'
G_INV_MGR = 'installment_management.group_investment_manager'

ICP = env['ir.config_parameter'].sudo()
liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
expense = env['account.account'].search([('account_type', '=', 'expense')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
ICP.set_param('installment_management.royalty_expense_account_id', expense.id)

# ══════ 0. the groups exist, are CHECKBOXES, and are NOT tier-implied ══════
gc, gf = REF(G_CONFIRM), REF(G_FUND)
assert not gc.privilege_id and not gf.privilege_id
ok('both new rights carry NO privilege -> they render as independent CHECKBOXES, '
   'not another single-select dropdown')

for tier in ('group_investment_user', 'group_investment_manager', 'group_investment_admin',
             'group_installment_user', 'group_installment_manager', 'group_installment_admin'):
    implied = REF('installment_management.%s' % tier).implied_ids
    assert gc not in implied and gf not in implied, tier
ok('no tier IMPLIES them — this is what makes them REMOVABLE (an implied group '
   'renders ticked-and-disabled, so an admin could never take it back)')

# ══════ 1. the migration default-granted them ══════
default_group = REF('base.default_user_group')
assert gc in default_group.implied_ids and gf in default_group.implied_ids
ok('both rights are on base.default_user_group -> every NEWLY created user '
   'starts with them ticked (granted by default)')

tier_ids = [REF('installment_management.%s' % t).id for t in
            ('group_investment_user', 'group_investment_manager', 'group_investment_admin',
             'group_installment_user', 'group_installment_manager', 'group_installment_admin')]
holders = env['res.users'].sudo().search([('group_ids', 'in', tier_ids), ('active', '=', True)])
missing = [u.login for u in holders
           if not (u.has_group(G_CONFIRM) and u.has_group(G_FUND))]
assert not missing, missing
ok('the v58 migration granted them to all %d existing tier holders — nobody has to '
   'be re-permissioned by hand (missing: none)' % len(holders))

# One flag PER right, not one shared flag: adding a fifth default-granted right
# later must still roll out instead of being swallowed by an already-set flag.
for xmlid in (G_CONFIRM, G_FUND):
    flag = 'installment_management.default_granted.%s' % xmlid.split('.')[-1]
    assert ICP.get_param(flag), flag
ok('each right has its OWN one-shot flag set, so a later upgrade will NOT silently '
   're-grant a right the admin deliberately revoked — and a right added later still '
   'gets rolled out')

# ══════ fixtures ══════
invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
job = env['hr.job'].create({'name': 'WR Seller', 'hierarchy_level': 31})
seller = env['hr.employee'].create({'name': 'WR Seller Emp', 'job_id': job.id,
                                    'enable_commission': True})
partner = env['res.partner'].create({'name': 'WR Investor'})
project = env['project.project'].create({
    'name': 'WR Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 10.0,
    'split_company_percent': 96.5, 'split_agency_percent': 0.0,
    'split_administration_percent': 0.5,
})
env['designation.commission.rule'].create({
    'designation_level_id': job.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                    'rate_type': 'percent', 'rate': 3.0, 'next_rate': 1.0})]})
tmpl = env['product.template'].create({
    'name': 'WR Share', 'is_investment_product': True, 'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})

def make_inv():
    return env['investment.record'].create({
        'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
        'project_id': project.id, 'amount': 500000.0, 'duration_years': 3,
        'referrer_employee_id': seller.id})

# A REAL non-system investment user — deliberately WITHOUT base.group_system,
# because a technical admin is allowed through the gate by design.
def make_user(login, extra_groups=()):
    u = env['res.users'].sudo().create({
        'name': login, 'login': login,
        # Edit/Create are separate rights since v56 (the base tier is read-only),
        # so every test user gets them — what is under test here is ONLY the
        # Confirm / Post Funding pair.
        'group_ids': [(6, 0, [
            REF('base.group_user').id, REF(G_INV_USER).id,
            # v60: these fixtures act on admin-created plans; visibility is
            # tested separately in test_own_documents_only.py.
            REF('installment_management.group_feature_investment_see_all').id,
            REF('installment_management.group_feature_investment_edit').id,
            REF('installment_management.group_feature_investment_create').id,
        ] + [REF(g).id for g in extra_groups])],
    })
    assert not u.has_group('base.group_system'), 'test user must not be a technical admin'
    for g in ('account.group_account_invoice',):
        u.sudo().write({'group_ids': [(4, REF(g).id)]})
    return u

# ══════ 2. an investment user WITH the rights (the default) can do both ══════
u_default = make_user('wr_default', extra_groups=(G_CONFIRM, G_FUND))
inv = make_inv()
inv.with_user(u_default).action_confirm()
assert inv.state == 'confirmed', inv.state
ok('investment USER holding the default rights can CONFIRM an investment plan '
   '(state -> confirmed) — this is the out-of-the-box behaviour')

inv.with_user(u_default).action_register_funding()
inv.invalidate_recordset()
assert inv.funding_status == 'posted', inv.funding_status
ok('the same investment user can POST FUNDING (funding_status -> posted)')

# ══════ 3. admin removes the rights -> the user is blocked, clearly ══════
u_blocked = make_user('wr_blocked')          # neither right
assert not u_blocked.has_group(G_CONFIRM) and not u_blocked.has_group(G_FUND)
inv2 = make_inv()
try:
    inv2.with_user(u_blocked).action_confirm()
    raise AssertionError('confirm should have been blocked')
except UserError as e:
    msg = str(e)
assert 'permission' in msg.lower() and 'Investment Plan: Confirm' in msg, msg
assert inv2.state == 'draft', inv2.state
ok('with the Confirm right removed the user is BLOCKED, the error names the exact '
   'right to re-tick, and the record is still draft (nothing half-done)')

inv3 = make_inv()
inv3.with_user(u_default).action_confirm()
try:
    inv3.with_user(u_blocked).action_register_funding()
    raise AssertionError('post funding should have been blocked')
except UserError as e:
    msg = str(e)
assert 'Investment Plan: Post Funding' in msg, msg
inv3.invalidate_recordset()
assert inv3.funding_status != 'posted'
ok('Post Funding is gated independently — a user may keep Confirm and lose only '
   'Post Funding, and the funding is genuinely not posted')

# ══════ 4. the gate is a PERSON gate, not a system gate ══════
inv4 = make_inv()
inv4.sudo().action_confirm()
assert inv4.state == 'confirmed'
ok('sudo/system callers (crons, the Maryland API sync, migrations) pass straight '
   'through — the gate only applies to a person clicking a button')

# ══════ 5. the buttons are hidden in the UI too, not just blocked ══════
arch = env['ir.ui.view'].search([
    ('model', '=', 'investment.record'), ('type', '=', 'form')], limit=1)
form = env['investment.record'].with_user(u_blocked).get_view(view_type='form')['arch']
assert 'action_confirm' not in form, 'Confirm button still rendered for a blocked user'
assert 'action_register_funding_ui' not in form
ok('for the blocked user both buttons are STRIPPED from the form arch — they never '
   'see a button that would only fail')

form_ok = env['investment.record'].with_user(u_default).get_view(view_type='form')['arch']
assert 'action_confirm' in form_ok and 'action_register_funding_ui' in form_ok
ok('for the permitted user both buttons are present')

# ══════ 6. withdrawal deduction figures — Admin / Sales Manager only ══════
seller.sudo().write({'user_id': u_default.id})
# Pay the year-1 royalty on the funded investment: that is what legitimately
# approves the year-1 commissions (the module blocks approving a later year
# before its royalty is paid — see _check_related_royalty_payment_confirmed).
line1 = inv.royalty_line_ids.filtered(
    lambda l: l.state != 'cancelled' and l.year_number == 1).sorted(key=lambda l: l.due_date)[:1]
assert line1, 'no year-1 royalty line to pay'
line1.sudo().action_mark_paid()
comm = env['commission.record'].sudo().search(
    [('employee_id', '=', seller.id), ('state', '=', 'approved')])
assert comm, 'need an approved commission to build a withdrawal'

wd = env['commission.withdrawal'].sudo().create({
    'employee_id': seller.id, 'withdrawal_type': 'full', 'withdrawal_amount': 1000.0})
wd.withdrawal_amount = wd.available_balance
assert wd.withdrawal_amount > 0, wd.available_balance
wd.action_submit()
wd.action_approve()
assert wd.commission_record_ids, 'approval did not attach commission records'
assert wd.total_commission_deducted > 0, (
    'this fixture needs a real company/agency retention, otherwise the '
    'employee-vs-internal PDF difference would not be proven')

wd_form_norm = env['commission.withdrawal'].with_user(u_blocked).get_view(view_type='form')['arch']
assert 'total_commission_deducted' not in wd_form_norm, \
    'company/agency deduction is visible to a normal user!'
assert 'total_commission_earned' not in wd_form_norm
ok('a normal user\'s withdrawal form has NO total_commission_deducted and NO gross '
   'total_commission_earned field — the company/agency retention is invisible to them')

u_mgr = env['res.users'].sudo().create({
    'name': 'wr_mgr', 'login': 'wr_mgr',
    'group_ids': [(6, 0, [REF('base.group_user').id, REF(G_INV_MGR).id,
                          REF('installment_management.group_feature_investment_see_all').id,
                          REF('account.group_account_invoice').id,
                          REF(G_CONFIRM).id, REF(G_FUND).id])]})
wd_form_mgr = env['commission.withdrawal'].with_user(u_mgr).get_view(view_type='form')['arch']
assert 'total_commission_deducted' in wd_form_mgr
assert 'total_commission_earned' in wd_form_mgr
ok('a Sales/Investment MANAGER does see both figures — the split is by group, not '
   'by hiding it from everyone')

# ══════ 7. two withdrawal PDFs ══════
Report = env['ir.actions.report'].sudo()
EMP = 'installment_management.report_commission_withdrawal'
INT = 'installment_management.report_withdrawal_internal'

emp_action = env.ref('installment_management.action_report_commission_withdrawal')
int_action = env.ref('installment_management.action_report_withdrawal_internal')
assert 'Employee' in emp_action.name and 'Internal' in int_action.name
assert not emp_action.group_ids, 'the employee slip must stay printable by everyone'
assert set(int_action.group_ids.ids) == {REF(G_INV_MGR).id,
                                        REF('installment_management.group_installment_manager').id}
ok('two Print entries exist: "%s" (ungated) and "%s" (Manager/Admin only)'
   % (emp_action.name, int_action.name))

html_emp = Report._render_qweb_html(EMP, wd.ids)[0].decode()
html_int = Report._render_qweb_html(INT, wd.ids)[0].decode()
assert 'Commission Withdrawal Slip' in html_emp and 'Commission Withdrawal Slip' in html_int
ok('both PDFs render without error')

assert 'Company Retention' not in html_emp, 'employee copy leaks the retention line!'
assert 'Gross Commission' not in html_emp
assert 'INTERNAL COPY' not in html_emp
ok('the EMPLOYEE copy contains no "Company Retention" row, no "Gross Commission" '
   'column and no internal banner — only what the employee is paid')

assert 'Gross Commission' in html_int
assert 'INTERNAL COPY' in html_int
ok('the INTERNAL copy carries the gross column and is stamped "INTERNAL COPY — '
   'includes company / agency retention" so the two are never confused')

assert 'Net Withdrawal Amount' in html_emp and 'Net Withdrawal Amount' in html_int
ok('both copies still show the Net Withdrawal Amount — the employee is never left '
   'without the number that matters to them')

# ══════ 8. the internal PDF is gated SERVER-SIDE, not just in the menu ══════
try:
    env['ir.actions.report'].with_user(u_blocked)._render_qweb_html(INT, wd.ids)
    raise AssertionError('a normal user rendered the INTERNAL withdrawal PDF!')
except AccessError as e:
    msg = str(e)
assert 'restricted to Sales' in msg or 'restricted' in msg.lower(), msg
ok('hitting the internal report directly (the /report/pdf/... URL a group_ids-only '
   'gate would NOT stop) raises AccessError for a normal user')

html_emp_asuser = env['ir.actions.report'].with_user(u_blocked)._render_qweb_html(EMP, wd.ids)[0].decode()
assert 'Commission Withdrawal Slip' in html_emp_asuser
assert 'Company Retention' not in html_emp_asuser
ok('the same normal user CAN still print their own employee copy, and it is still '
   'free of the retention figures')

html_int_mgr = env['ir.actions.report'].with_user(u_mgr)._render_qweb_html(INT, wd.ids)[0].decode()
assert 'INTERNAL COPY' in html_int_mgr
ok('a manager renders the internal copy successfully — the gate lets the right '
   'people through')

print()
print('=== WORKFLOW RIGHTS + WITHDRAWAL PDF: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
