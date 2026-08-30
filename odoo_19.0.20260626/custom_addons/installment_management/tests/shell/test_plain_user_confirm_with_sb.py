# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.70 — a PLAIN investment user must be able to Confirm and Post
#  Funding on a project that has Special Bonus rules configured.
#
#  Reported from production (INV/2026/00025, stuck in Draft):
#    "You are not allowed to create 'Investment Renewal Special Bonus
#     Recipient' (investment.renewal.sb.line) records."
#
#  Root cause: confirming runs the full cascade, which CREATES the Special
#  Bonus recipient rows. The base user tier is read-only on those models —
#  which is why the user could SEE Special Bonus but not confirm. The v58 fix
#  attached the cascade's create rights to the Confirm right for royalty
#  lines, renewal lines and commission records, but the SB models were missed
#  because that probe's fixture had NO SB rules, so the branch never ran.
# ══════════════════════════════════════════════════════════════════════════
from odoo.exceptions import AccessError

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

invest_pt = env['installment.payment.type'].search([('code','=','INVEST')], limit=1)

# ── ladder + a chain that GUARANTEES skipped uplines, so SB really fires ──
env['hr.job'].with_context(active_test=False).search([]).write({'hierarchy_level': 0})
jobs = {}
for name, lvl in (('SBX Director', 6), ('SBX Joint Director', 7),
                  ('SBX Deputy Director', 8), ('SBX Marketing Manager', 10)):
    jobs[name] = env['hr.job'].create({'name': name, 'hierarchy_level': lvl,
                                       'enable_commission': True})

project = env['project.project'].create({
    'name': 'SBX Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
    'split_company_percent': 79.0, 'split_agency_percent': 4.0,
    'split_administration_percent': 3.0, 'split_special_bonus_percent': 1.5})
for name, rate, nxt in (('SBX Director', 2.0, 2.0), ('SBX Joint Director', 1.5, 0.75),
                        ('SBX Deputy Director', 1.5, 0.75), ('SBX Marketing Manager', 5.0, 2.0)):
    env['designation.commission.rule'].create({
        'designation_level_id': jobs[name].id, 'project_id': project.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                        'rate_type': 'percent', 'rate': rate, 'next_rate': nxt})]})
    # SB rules present — this is what the earlier probe's fixture lacked.
    env['designation.sb.rule'].create({
        'designation_level_id': jobs[name].id, 'project_id': project.id,
        'sb_rate': 0.5, 'sb_renewal_rate': 0.25})

tmpl = env['product.template'].create({
    'name': 'SBX Share', 'is_investment_product': True, 'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})
partner = env['res.partner'].create({'name': 'SBX Investor'})

# Two Deputy Directors on one chain => the farther one is a DUPLICATE and is
# skipped for Special Bonus, which forces sb.line/renewal.sb.line creation.
top = env['hr.employee'].create({'name': 'SBX Top DD', 'job_id': jobs['SBX Deputy Director'].id,
                                 'enable_commission': True})
jd = env['hr.employee'].create({'name': 'SBX JD', 'job_id': jobs['SBX Joint Director'].id,
                                'enable_commission': True, 'parent_id': top.id})
seller = env['hr.employee'].create({'name': 'SBX Seller DD', 'job_id': jobs['SBX Deputy Director'].id,
                                    'enable_commission': True, 'parent_id': jd.id})

BASE = ['base.group_user', 'installment_management.group_investment_user',
        'installment_management.group_feature_investment_edit',
        'installment_management.group_feature_investment_create',
        'installment_management.group_feature_investment_confirm',
        'installment_management.group_feature_investment_post_funding',
        'installment_management.group_feature_investment_see_all',
        'account.group_account_invoice']
user = env['res.users'].sudo().create({
    'name': 'sbx_user', 'login': 'sbx_user',
    'group_ids': [(6, 0, [REF(g).id for g in BASE])]})
assert not user.has_group('base.group_system'), 'must not be a technical admin'
assert not user.has_group('installment_management.group_investment_manager')
ok('built a PLAIN investment user — no Manager tier, no Settings access')

# ── the read-only state that made SB visible but unconfirmable ──
assert env['investment.sb.line'].with_user(user).has_access('read')
assert not env['investment.sb.line'].with_user(user).has_access('unlink')
ok('that user can READ Special Bonus rows (which is why SB looked fine on screen)')

def new_inv():
    return env['investment.record'].create({
        'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
        'project_id': project.id, 'amount': 500000.0, 'duration_years': 3,
        'referrer_employee_id': seller.id})

# ── the reported failure must be gone ──
inv = new_inv()
inv.with_user(user).action_confirm()      # used to raise AccessError
inv.invalidate_recordset()
assert inv.state == 'confirmed', inv.state
ok('the plain user can now CONFIRM on a project WITH Special Bonus rules — the '
   'exact operation that failed on INV/2026/00025')

sb_rows = env['investment.sb.line'].sudo().search([('record_id', '=', inv.id)])
ren_sb = env['investment.renewal.sb.line'].sudo().search(
    [('renewal_line_id.record_id', '=', inv.id)])
assert sb_rows, 'no SB recipient rows were created — the fixture did not exercise SB'
ok('confirming really did create the SB recipient rows the error named: %d sale-year '
   'and %d renewal-year row(s)' % (len(sb_rows), len(ren_sb)))

inv.with_user(user).action_register_funding()
inv.invalidate_recordset()
assert inv.funding_status == 'posted', inv.funding_status
ok('the same user can POST FUNDING through to the end (funding_status=posted)')

comms = env['commission.record'].sudo().search([('investment_record_id', '=', inv.id)])
streams = sorted(set(comms.mapped('stream_type')))
assert 'special_bonus' in streams, streams
ok('the full cascade ran for that user — %d commission rows across %s'
   % (len(comms), ', '.join(streams)))

# ── the right is still a real gate, not just widened for everyone ──
blocked = env['res.users'].sudo().create({
    'name': 'sbx_blocked', 'login': 'sbx_blocked',
    'group_ids': [(6, 0, [REF(g).id for g in BASE
                          if g != 'installment_management.group_feature_investment_confirm'])]})
inv2 = new_inv()
try:
    inv2.with_user(blocked).action_confirm()
    raise AssertionError('a user without the Confirm right confirmed anyway')
except Exception as e:
    assert 'permission' in str(e).lower() or 'not allowed' in str(e).lower(), str(e)[:160]
assert not env['investment.sb.line'].with_user(blocked).has_access('create')
ok('a user WITHOUT the Confirm right is still refused, and still cannot create SB '
   'rows — the fix follows the right, it does not open the models to everyone')

print()
print('=== PLAIN USER CONFIRM WITH SPECIAL BONUS: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
