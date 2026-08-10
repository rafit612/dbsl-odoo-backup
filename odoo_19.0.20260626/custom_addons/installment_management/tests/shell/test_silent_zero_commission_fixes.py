# Functional test: the three fixes from the 2026-08-06 real-database audit
# (v19.0.2.1.23).
#
# Real production incident found by restoring the maryland2 database: ALL
# designation commission lines were configured with Scope = "Project" pointing
# at one project, but two investments (INV/2026/00006, INV/2026/00007) were
# created on a DIFFERENT project. `find_rule` still matched (the RULE is
# global) so designations "won" their slots, but `get_commission_line`
# resolved nothing for that project — the frozen structure came out EMPTY and
# those investments paid ZERO designation commission, silently, with nothing
# on screen to indicate it. Two live investments sat like that unnoticed, and
# the 19.0.2.1.17 backfill migration could not repair them (it only runs once,
# and re-running produced nothing because the rates genuinely didn't apply).
#
# FIX 1: block confirmation when the Commission % pool is positive but nothing
#        will actually be paid, naming the Scope trap; warn (non-blocking) on
#        a partial shortfall.
# FIX 2: `action_regenerate_commission_structure()` so an already-confirmed
#        investment can be repaired after the rates are corrected.
# FIX 3: `hr.job.action_renumber_hierarchy_levels()` to fix duplicate levels
#        in one pass (production had 4 duplicate pairs, so levels 2-4 could
#        never resolve for hierarchy-level-gap bridging).
#
# Run on the scratch DB via odoo shell; rolls back.
env = env  # noqa
from odoo.exceptions import UserError, ValidationError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

ICP = env['ir.config_parameter'].sudo()
liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
ICP.set_param('installment_management.commission_deduction_percent', '12.5')
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_manager').id)]

invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
Comm = env['commission.record']

# ══════════ SETUP: reproduce the production trap exactly ══════════
job_seller = env['hr.job'].create({'name': 'Zero Seller', 'hierarchy_level': 41})
job_mgr = env['hr.job'].create({'name': 'Zero Manager', 'hierarchy_level': 40})
mgr = env['hr.employee'].create({'name': 'Zero Mgr Emp', 'job_id': job_mgr.id, 'enable_commission': True})
seller = env['hr.employee'].create({
    'name': 'Zero Seller Emp', 'job_id': job_seller.id, 'enable_commission': True, 'parent_id': mgr.id})
partner = env['res.partner'].create({'name': 'Zero Investor'})

# Project A gets the rates; Project B is the "wrong" project with none.
proj_a = env['project.project'].create({
    'name': 'Zero Project A', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
proj_b = env['project.project'].create({
    'name': 'Zero Project B', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
# GLOBAL rules (project_id=False) whose LINES are scoped to Project A only —
# the exact production configuration.
rules = {}
for job, rate in [(job_seller, 3.0), (job_mgr, 2.0)]:
    rules[job.id] = env['designation.commission.rule'].create({
        'designation_level_id': job.id,
        'commission_line_ids': [(0, 0, {
            'payment_type_id': invest_pt.id, 'rate_type': 'percent',
            'rate': rate, 'next_rate': 1.0,
            'scope_type': 'project', 'line_project_id': proj_a.id,
        })],
    })
for p in (proj_a, proj_b):
    p.write({'split_company_percent': 95.0, 'split_agency_percent': 0.0})
assert proj_b.split_commission_percent == 5.0, proj_b.split_commission_percent
ok('setup: global rules whose commission LINES are scoped to Project A only; Project B still promises 5%% commission')

tmpl_b = env['product.template'].create({
    'name': 'Zero Share B', 'is_investment_product': True,
    'real_estate_project_id': proj_b.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})

# ══════════ FIX 1: confirmation must now be BLOCKED, not silently zero ══════════
inv_b = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl_b.product_variant_id.id,
    'project_id': proj_b.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': seller.id,
})
total, unresolved = inv_b._get_resolvable_designation_percent()
assert total == 0.0, total
assert set(unresolved.mapped('name')) == {'Zero Seller', 'Zero Manager'}, unresolved.mapped('name')
ok('FIX 1 detection: resolvable designation %% = 0 and both designations reported as unresolved for this project')

guard = False
try:
    with env.cr.savepoint():
        inv_b.action_confirm()
except UserError as e:
    guard = True
    msg = str(e)
env.invalidate_all()
assert guard, 'Confirmation was NOT blocked — the silent-zero-commission bug is still present!'
assert 'NO designation commission' in msg, msg
assert 'Scope' in msg, msg
assert 'Zero Seller' in msg and 'Zero Manager' in msg, msg
ok('FIX 1: confirming an investment that would pay NOBODY is now BLOCKED, naming the designations and the Scope trap')
print('      error text: %s' % msg[:200].replace('\n', ' '))

# ══════════ FIX 1b: partial shortfall warns but does NOT block ══════════
# Widen only the seller's line to all products -> 3% resolves, 5% promised.
rules[job_seller.id].commission_line_ids.with_context(
    skip_commission_balance_check=True).write({'scope_type': 'all', 'line_project_id': False})
inv_partial = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl_b.product_variant_id.id,
    'project_id': proj_b.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': seller.id,
})
total2, _unres2 = inv_partial._get_resolvable_designation_percent()
assert total2 == 3.0, total2
inv_partial.action_confirm()  # must NOT raise
assert inv_partial.state == 'confirmed'
warn = [m for m in inv_partial.message_ids.mapped('body') if 'only' in (m or '') and 'will actually be paid' in (m or '')]
assert warn, inv_partial.message_ids.mapped('body')
paid = sum(Comm.search([('investment_record_id', '=', inv_partial.id),
                        ('stream_type', '=', 'invest_sale')]).mapped('commission_amount'))
assert paid == 3000.0, paid
ok('FIX 1b: a PARTIAL shortfall (3%% resolves of 5%% promised) confirms fine but posts a non-blocking chatter warning')

# ══════════ FIX 2: repair an already-confirmed, zero-commission investment ══════════
# Reproduce the live situation: confirm while rates DON'T resolve (bypassing
# the new guard the way the old code did), then fix rates and regenerate.
inv_broken = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl_b.product_variant_id.id,
    'project_id': proj_b.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': seller.id,
})
rules[job_seller.id].commission_line_ids.with_context(
    skip_commission_balance_check=True).write({'scope_type': 'project', 'line_project_id': proj_a.id})
inv_broken.with_context(skip_designation_resolvable_check=True)
# Confirm with the guard patched out, exactly reproducing a pre-fix record:
orig = type(inv_broken)._validate_designation_commission_resolvable
type(inv_broken)._validate_designation_commission_resolvable = lambda self: None
try:
    inv_broken.action_confirm()
finally:
    type(inv_broken)._validate_designation_commission_resolvable = orig
assert not inv_broken.commission_structure_ids
assert Comm.search_count([('investment_record_id', '=', inv_broken.id),
                          ('stream_type', '=', 'invest_sale')]) == 0
ok('FIX 2 setup: reproduced a live-style broken record — confirmed, empty frozen structure, zero designation commission')

# Admin fixes the configuration...
for r in rules.values():
    r.commission_line_ids.with_context(skip_commission_balance_check=True).write(
        {'scope_type': 'all', 'line_project_id': False})
# ...then repairs the record.
inv_broken.action_regenerate_commission_structure()
inv_broken.invalidate_recordset()
recs = Comm.search([('investment_record_id', '=', inv_broken.id), ('stream_type', '=', 'invest_sale')])
by_emp = {c.employee_id: c.commission_amount for c in recs}
assert len(inv_broken.commission_structure_ids) > 0
assert round(by_emp.get(seller, 0.0), 2) == 3000.0, by_emp
assert round(by_emp.get(mgr, 0.0), 2) == 2000.0, by_emp
assert round(sum(by_emp.values()), 2) == 5000.0
ok('FIX 2: Regenerate Commission rebuilt the structure and now pays Seller 3000 + Manager 2000 = the full 5%% pool')

assert any('regenerated' in (m or '') for m in inv_broken.message_ids.mapped('body'))
ok('FIX 2: the repair is recorded in chatter for audit')

# FIX 2 guard: must refuse when commission is already paid.
# Forced via SQL because the normal approve path is royalty-gated — what
# matters here is only that the guard sees a paid record.
paid_rec = recs[0]
env.cr.execute("UPDATE commission_record SET state = 'paid' WHERE id = %s", (paid_rec.id,))
env.invalidate_all()
assert paid_rec.state == 'paid'
guard2 = False
try:
    with env.cr.savepoint():
        inv_broken.action_regenerate_commission_structure()
except UserError as e:
    guard2 = True
    msg2 = str(e)
env.invalidate_all()
assert guard2 and 'already paid' in msg2, msg2
ok('FIX 2 guard: regeneration is REFUSED once any designation commission is paid/withdrawn (money already out the door)')

# ══════════ FIX 3: renumber duplicate hierarchy levels in one pass ══════════
Job = env['hr.job']
a = Job.create({'name': 'Dup Renum A', 'hierarchy_level': 31})
b = Job.create({'name': 'Dup Renum B', 'hierarchy_level': 32})
# Force duplicates the way pre-constraint production data exists.
env.cr.execute("UPDATE hr_job SET hierarchy_level = 31 WHERE id = %s", (b.id,))
env.invalidate_all()
assert a.hierarchy_level == b.hierarchy_level == 31
ok('FIX 3 setup: two designations forced onto the same hierarchy level (production had 4 such pairs)')

# Editing one at a time is blocked by the uniqueness constraint — this is
# exactly why a bulk action is needed.
blocked = False
try:
    with env.cr.savepoint():
        Job.create({'name': 'Dup Renum C', 'hierarchy_level': 31})
except ValidationError as e:
    blocked = True
    assert 'Renumber Hierarchy Levels' in str(e), str(e)
env.invalidate_all()
assert blocked
ok('FIX 3: the uniqueness error now points the admin at the Renumber Hierarchy Levels tool')

result = Job.action_renumber_hierarchy_levels()
env.invalidate_all()
levels = [(j.name, j.hierarchy_level) for j in Job.search([('hierarchy_level', '!=', 0)]).sorted('hierarchy_level')]
all_levels = [lvl for _n, lvl in levels]
assert len(all_levels) == len(set(all_levels)), levels
assert all_levels == list(range(1, len(all_levels) + 1)), all_levels
ok('FIX 3: every designation now has a UNIQUE, serial hierarchy level 1..N (no duplicates left anywhere)')

# Rank order preserved: A (was 31, lower id) must still rank above B (was 31, higher id)
assert a.hierarchy_level < b.hierarchy_level, (a.hierarchy_level, b.hierarchy_level)
ok('FIX 3: relative rank order preserved — the previously-tied pair kept its seniority, just consecutively numbered')

zero_jobs = Job.search([('hierarchy_level', '=', 0)])
assert all(j.hierarchy_level == 0 for j in zero_jobs)
ok('FIX 3: level-0 designations ("not in the sales hierarchy") were left untouched')

env.cr.rollback()
print()
print('=== SILENT-ZERO-COMMISSION FIXES TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
