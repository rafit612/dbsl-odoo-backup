# Functional test for the Maryland2 QA bug-report fixes (v19.0.2.0.17)
env = env  # noqa
from datetime import date, timedelta
from odoo.exceptions import UserError, ValidationError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

ICP = env['ir.config_parameter'].sudo()
liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
ICP.set_param('installment_management.commission_deduction_percent', '12.5')
# First-Period Extra % now lives on investment.record (manager-only, see
# 19.0.2.0.19) — needed for the ENH_007 scenario further down.
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]

invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)

job = env['hr.job'].create({'name': 'QA Sales Exec'})
seller = env['hr.employee'].create({'name': 'QA Seller', 'job_id': job.id})
john = env['hr.employee'].create({'name': 'QA John'})
rakib = env['hr.employee'].create({'name': 'QA Rakib'})
rafit = env['hr.employee'].create({'name': 'QA Rafit'})
partner = env['res.partner'].create({'name': 'QA Investor', 'company_type': 'person',
                                     'phone': '+8801711555444', 'street': 'QA Street'})

# ── ENH_003/004/005: preset onchange ──
Project = env['project.project']
project = Project.new({'name': 'QA Preset Project', 'is_real_estate': True})
project.investment_preset = 'normal'
project._onchange_investment_preset()
assert project.implementation_duration == 15 and project.implementation_duration_unit == 'days'
assert (project.split_company_percent, project.split_agency_percent,
        project.split_commission_percent, project.incharge_percent) == (82.0, 6.0, 11.0, 1.0)
assert project.commission_deduction_percent == 12.5
project.investment_preset = 'shareholder'
project._onchange_investment_preset()
assert project.implementation_duration == 75
ok('ENH_003/004/005: presets fill 15/75 days + 82/6/11/1 + 12.5% service charge')

# real project (rules must match commission 11%)
project = Project.create({
    'name': 'QA Preset Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 10.0,
})
env['designation.commission.rule'].create({
    'designation_level_id': job.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': 11.0})],
})
project.write({
    'investment_preset': 'normal',
    'implementation_duration': 15, 'implementation_duration_unit': 'days',
    'split_company_percent': 82.0, 'split_agency_percent': 6.0,
    'split_commission_percent': 11.0,
    'incharge_type': 'percent', 'incharge_percent': 1.0,
    'commission_deduction_percent': 12.5,
    'default_incharge_line_ids': [
        (0, 0, {'employee_id': john.id, 'share_percent': 10.0}),
        (0, 0, {'employee_id': rakib.id, 'share_percent': 70.0}),
        (0, 0, {'employee_id': rafit.id, 'share_percent': 20.0}),
    ],
})
ok('preset project saved: 82+6+11+1=100, defaults incl. John/Rakib/Rafit 10/70/20')

# ── ENH_006: incomplete preset blocked ──
try:
    with env.cr.savepoint():
        Project.create({'name': 'QA Broken Preset', 'is_real_estate': True,
                        'investment_preset': 'normal'})
    raise AssertionError('preset validation missing')
except ValidationError as e:
    env.invalidate_all()
    ok('ENH_006: incomplete preset blocked (%s)' % str(e).split('\n')[0][:70])

tmpl = env['product.template'].create({
    'name': 'QA Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
})

# ── BUG_010: zero royalty blocked (whole chain configured at 0) ──
project0 = Project.create({
    'name': 'QA ZeroRoyalty Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 0.0,
})
tmpl0 = env['product.template'].create({
    'name': 'QA ZeroRoyalty Share', 'is_investment_product': True,
    'real_estate_project_id': project0.id,
})
inv0 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl0.product_variant_id.id,
    'project_id': project0.id, 'amount': 500000.0, 'duration_years': 3,
    'referrer_employee_id': seller.id,
})
inv0.write({'royalty_type': 'percent', 'royalty_percentage': 0.0, 'tier_id': False})
try:
    with env.cr.savepoint():
        inv0.action_confirm()
    raise AssertionError('zero-royalty confirm not blocked')
except UserError:
    env.invalidate_all()
    ok('BUG_010: confirm blocked at 0.00%% royalty')

# ── ENH_005: default incharge lines auto-copied at create ──
inv = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 1000000.0, 'duration_years': 3,
    'referrer_employee_id': seller.id,
})
shares = {l.employee_id.id: l.share_percent for l in inv.incharge_line_ids}
assert shares == {john.id: 10.0, rakib.id: 70.0, rafit.id: 20.0}, shares
ok('ENH_005: project default in-charge distribution copied to new investment')

inv.write({
    'royalty_percentage': 10.0,
    'first_period_extra_percent': 2.0,
    'first_period_extra_reason': 'Project handover delayed by 4 months',
})
inv.action_confirm()

# ── BUG_012: commission type ──
inc = env['commission.record'].search([('investment_record_id', '=', inv.id), ('stream_type', '=', 'incharge')])
assert inc and all(c.commission_type == 'incharge' for c in inc)
ok('BUG_012: in-charge records typed "In-Charge Commission" (not Direct Sales)')

# ── ENH_007: first-period extra ──
first = inv.royalty_line_ids.sorted('due_date')[:1]
base_cycle = inv.royalty_line_ids.sorted('due_date')[1].expected_amount
extra = 1000000.0 * 2.0 / 100.0
assert first.first_period_extra_applied
assert abs(first.expected_amount - (base_cycle + extra)) < 0.01, (first.expected_amount, base_cycle, extra)
assert 'delayed' in (first.note or '').lower()
ok('ENH_007: first period +2%% (=%d extra), later periods unchanged, note carries reason' % extra)

# ── BUG_013: receipt journal populated ──
inv.action_register_funding()
assert inv.receipt_journal_id and inv.receipt_journal_id == inv.receipt_move_id.journal_id
ok('BUG_013: Receipt Journal shows the journal the funding entry used (%s)' % inv.receipt_journal_id.name)

# ── ENH_011: cancelled hidden from count ──
count_before = inv.royalty_schedule_count
inv.royalty_line_ids.filtered(lambda l: l.state == 'pending')[:1].write({'state': 'cancelled'})
inv.invalidate_recordset(['royalty_schedule_count'])
assert inv.royalty_schedule_count == count_before - 1
act = inv.action_view_royalty()
assert act['context'].get('search_default_active_lines') == 1
ok('ENH_011: cancelled lines excluded from count + default filter active')

# ── ENH_009: reset to draft ──
inv2 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 800000.0, 'duration_years': 3,
    'referrer_employee_id': seller.id,
})
inv2.write({'royalty_percentage': 10.0})
inv2.action_confirm()
assert inv2.commission_structure_ids and inv2.royalty_line_ids
n_comm = env['commission.record'].search_count([('investment_record_id', '=', inv2.id)])
assert n_comm
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]
inv2.action_reset_to_draft()
assert inv2.state == 'draft'
assert not inv2.commission_structure_ids and not inv2.royalty_line_ids and not inv2.renewal_line_ids
assert env['commission.record'].search_count([('investment_record_id', '=', inv2.id)]) == 0
# edit incharge lines in draft and re-confirm
inv2.incharge_line_ids.unlink()
inv2.write({'incharge_line_ids': [(0, 0, {'employee_id': john.id, 'share_percent': 100.0})]})
inv2.action_confirm()
inc2 = env['commission.record'].search([('investment_record_id', '=', inv2.id), ('stream_type', '=', 'incharge')])
assert inc2.employee_id == john
ok('ENH_009: reset-to-draft cleans artifacts; edited in-charge lines drive re-confirmation')

# reset blocked once funded
try:
    with env.cr.savepoint():
        inv.action_reset_to_draft()
    raise AssertionError('reset allowed on funded investment')
except UserError:
    env.invalidate_all()
    ok('ENH_009 guard: reset blocked for funded/active investments')

# ── ENH_014: duplicate recipient warning ──
seller2 = env['hr.employee'].create({'name': 'QA DupSeller', 'job_id': job.id})
seller2.parent_id = seller2  # self-cycle guard makes chain [seller2]; instead craft dup via two levels
seller2.parent_id = False
mgr_dup = env['hr.employee'].create({'name': 'QA DupSeller Twin', 'job_id': job.id})
# duplicate employee at two levels isn't possible via parent chain (cycle guard),
# so validate the warning helper directly:
rows = [
    {'employee_id': seller2.id, 'cascade_level': 0, 'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': 11.0},
    {'employee_id': seller2.id, 'cascade_level': 1, 'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': 5.0},
]
msgs_before = len(inv2.message_ids)
inv2._warn_duplicate_commission_recipients(rows)
assert len(inv2.message_ids) > msgs_before
assert 'combined Investment Sale rate 16.00%' in inv2.message_ids[0].body
ok('ENH_014: duplicate-recipient chatter warning with combined %')

# ── BUG_008/BUG_002 view sanity: aggregates + action domains ──
env['investment.royalty.line'].get_views([(False, 'list'), (False, 'search')])
env['res.partner'].get_views([(False, 'list')])
act = env.ref('installment_management.action_partner_payment_analytics')
assert "customer_rank" in act.domain
ok('BUG_002/008: views load; All Customers domain now customer_rank > 0')

env.cr.rollback()
print()
print('=== QA FIX TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
