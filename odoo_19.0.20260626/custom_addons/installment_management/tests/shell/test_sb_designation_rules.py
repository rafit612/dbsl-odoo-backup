# Functional test: per-designation Special Bonus Rules (v19.0.2.1.27).
#
# Owner's redesign request: Special Bonus should work like designation
# commission — a per-(designation, project) rate table (designation.sb.rule,
# with a global fallback), fully automatic (no manual recipient picking).
# Eligibility logic (who is SB-eligible — resolve_designation_winners'
# duplicate/rank-inversion skip detection) is UNCHANGED; what changed is how
# the pool money is divided: each designation's configured rate is split
# EQUALLY among however many eligible employees of that designation exist on
# THIS SALE's chain (owner's own example: Deputy Director SB=1.5%, 10 people
# skipped on this chain -> each gets 0.15%).
#
# This test also proves the additive, zero-migration backward-compatibility
# design: OLD-style investment.sb.line rows (share_percent, manually picked,
# pre-v19.0.2.1.27) are NEVER touched and keep paying via the exact old
# pool/share formula, coexisting with NEW-style rows (sb_rate, system
# computed) on the same commission engine method.
#
# Run on the scratch DB via odoo shell; rolls back.
env = env  # noqa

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
book_pt = env['installment.payment.type'].search([('code', '=', 'BOOK')], limit=1)
SbRule = env['designation.sb.rule']

# ══════════════════ SETUP: chain with 3 Deputy Director duplicates + 1 rank-inverted Assistant Director ══════════════════
job_mm = env['hr.job'].create({'name': 'SBRule MM', 'hierarchy_level': 47})
job_dd = env['hr.job'].create({'name': 'SBRule DD', 'hierarchy_level': 44})
job_ad = env['hr.job'].create({'name': 'SBRule AD', 'hierarchy_level': 46})
job_dir = env['hr.job'].create({'name': 'SBRule Director', 'hierarchy_level': 43})

# Chain (nearest to farthest from the sale): Almas(MM) -> Babul(DD,winner) ->
# Masud(DD,dup) -> Jamal(DD,dup) -> Anwar(DD,dup) -> Kasem(AD,rank-inverted) -> Rimon(Director,winner)
kasem = env['hr.employee'].create({'name': 'SBRule Kasem AD', 'job_id': job_ad.id, 'enable_commission': True})
anwar = env['hr.employee'].create({'name': 'SBRule Anwar DD', 'job_id': job_dd.id, 'enable_commission': True, 'parent_id': kasem.id})
jamal = env['hr.employee'].create({'name': 'SBRule Jamal DD', 'job_id': job_dd.id, 'enable_commission': True, 'parent_id': anwar.id})
masud = env['hr.employee'].create({'name': 'SBRule Masud DD', 'job_id': job_dd.id, 'enable_commission': True, 'parent_id': jamal.id})
babul = env['hr.employee'].create({'name': 'SBRule Babul DD', 'job_id': job_dd.id, 'enable_commission': True, 'parent_id': masud.id})
almas = env['hr.employee'].create({'name': 'SBRule Almas MM', 'job_id': job_mm.id, 'enable_commission': True, 'parent_id': babul.id})
rimon = env['hr.employee'].create({'name': 'SBRule Rimon Director', 'job_id': job_dir.id, 'enable_commission': True})
# Put Director ABOVE Assistant Director in the chain so Kasem is genuinely rank-inverted
kasem.write({'parent_id': rimon.id})

partner = env['res.partner'].create({'name': 'SBRule Investor'})
project = env['project.project'].create({
    'name': 'SBRule Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
for job, rate in [(job_mm, 3.0), (job_dd, 2.0), (job_ad, 1.0), (job_dir, 2.0)]:
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': project.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': rate})]})
project.write({'split_company_percent': 90.4, 'split_agency_percent': 0.0, 'split_special_bonus_percent': 1.6})
assert round(project.split_commission_percent, 2) == 8.0, project.split_commission_percent

tmpl = env['product.template'].create({
    'name': 'SBRule Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})

# ══════════════════ 1. find_rule: global fallback, then project-specific override ══════════════════
rule_dd_global = SbRule.create({'designation_level_id': job_dd.id, 'sb_rate': 9.99, 'sb_renewal_rate': 0.5})
found = SbRule.find_rule(job_dd, project)
assert found == rule_dd_global, found
ok('find_rule: global rule (no project) resolves when no project-specific rule exists')

rule_dd_global.unlink()  # replace with the real project-scoped rule used below
rule_dd = SbRule.create({
    'designation_level_id': job_dd.id, 'project_id': project.id,
    'sb_rate': 1.0, 'sb_renewal_rate': 0.6})
rule_ad = SbRule.create({
    'designation_level_id': job_ad.id, 'project_id': project.id,
    'sb_rate': 0.6, 'sb_renewal_rate': 0.3})
found_project = SbRule.find_rule(job_dd, project)
assert found_project == rule_dd, found_project
ok('find_rule: project-specific rule overrides the global one for the same designation')

# ══════════════════ 2. Uniqueness constraint ══════════════════
blocked = False
try:
    with env.cr.savepoint():
        SbRule.create({'designation_level_id': job_dd.id, 'project_id': project.id, 'sb_rate': 5.0})
except Exception:
    blocked = True
assert blocked, 'duplicate (designation, project) rule was not blocked'
ok('uniqueness constraint blocks a second rule for the same (designation, project)')

# ══════════════════ 3/4/5. Confirm the investment: same-designation split, different-designation independence, unresolved note ══════════════════
inv = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': almas.id, 'sb_percent': 1.6, 'sb_renewal_percent': 0.9,
})
inv.action_confirm()

sb_lines = inv.sb_line_ids
by_emp_rate = {line.employee_id: line.sb_rate for line in sb_lines}
# 3 Deputy Director duplicates split 1.0%% three ways: 0.33 + 0.33 + 0.34 (last absorbs remainder)
dd_rates = sorted(round(by_emp_rate[e], 2) for e in (masud, jamal, anwar))
assert dd_rates == [0.33, 0.33, 0.34], dd_rates
assert round(sum(by_emp_rate[e] for e in (masud, jamal, anwar)), 4) == 1.0, by_emp_rate
ok('3-way uneven split of a 1.0%% Deputy Director rate sums back EXACTLY to 1.0%% (last absorbs remainder)')

# Assistant Director (single eligible employee) gets the FULL configured rate, independent of the DD group
assert round(by_emp_rate[kasem], 4) == 0.6, by_emp_rate
ok('single-person Assistant Director group gets its full 0.6%% rate — independent of the Deputy Director group')

for line in sb_lines.filtered(lambda l: l.employee_id in (masud, jamal, anwar)):
    assert line.designation_id == job_dd
    assert line.sb_rule_id == rule_dd
kasem_line = sb_lines.filtered(lambda l: l.employee_id == kasem)
assert kasem_line.designation_id == job_ad and kasem_line.sb_rule_id == rule_ad
ok('every line correctly freezes which designation and which rule it came from')

# No unresolved-designation note: both SB-eligible designations (DD, AD) had a configured rule
unresolved_notes = inv.message_ids.filtered(lambda m: 'no configured rate found' in (m.body or ''))
assert not unresolved_notes, unresolved_notes.mapped('body')
ok('no "unresolved designation" chatter note posted — both eligible designations had a configured rate')

Comm = env['commission.record']
sb_comm = Comm.search([
    ('investment_record_id', '=', inv.id), ('stream_type', '=', 'special_bonus'),
    ('renewal_line_id', '=', False)])
by_emp_amount = {c.employee_id: c.commission_amount for c in sb_comm}
assert round(by_emp_amount[kasem], 2) == 600.0, by_emp_amount  # 0.6%% of 100000
assert round(sum(by_emp_amount.get(e, 0.0) for e in (masud, jamal, anwar)), 2) == 1000.0, by_emp_amount  # 1.0%% of 100000
ok('actual commission.record amounts match: Kasem 600 (0.6%%), DD group totals 1000 (1.0%%) — of 100000 base')

# ══════════════════ 6. Renewal year uses sb_renewal_rate, not sb_rate ══════════════════
renewal_line = inv.renewal_line_ids.filtered(lambda r: r.year_number == 2)
assert renewal_line, 'no year-2 renewal line generated'
renewal_sb = renewal_line.sb_line_ids
by_emp_renewal_rate = {line.employee_id: line.sb_rate for line in renewal_sb}
assert round(by_emp_renewal_rate[kasem], 4) == 0.3, by_emp_renewal_rate  # AD renewal rate, not 0.6
dd_renewal_rates = sorted(round(by_emp_renewal_rate[e], 2) for e in (masud, jamal, anwar))
assert round(sum(by_emp_renewal_rate[e] for e in (masud, jamal, anwar)), 4) == 0.6, by_emp_renewal_rate  # DD renewal rate 0.6, not 1.0
ok('renewal year freezes sb_renewal_rate (Kasem 0.3%%, DD group totals 0.6%%) — different from the Year-1 rates')

# ══════════════════ 6b. REGRESSION: renewal-year distribution must not double-pay Special
# Bonus. Real production bug (found 2026-08-11 on live investments 21-25): distribute_renewal()'s
# "legacy" branch checked only `record.sb_line_ids` truthiness, not whether those lines were
# ACTUALLY legacy (share_percent) rows — so for every v19.0.2.1.27+ investment (whose
# record.sb_line_ids are the new-style, sb_rate-populated Year-1 rows), that branch ALSO fired,
# re-paying Special Bonus at the renewal using Year-1's rate on top of the correct
# renewal_line.sb_line_ids distribution using Year-2's own rate — two full sets of commission
# records in the SAME distribute_renewal() call (already invoked once automatically by
# action_confirm() above, per the module's "whole tenure visible from day one" design — do NOT
# call distribute_renewal() again here, that would be a second, genuinely-legitimate call and
# defeat the point of this regression test). ══════════════════
renewal_sb_comm = Comm.search([
    ('investment_record_id', '=', inv.id), ('stream_type', '=', 'special_bonus'),
    ('renewal_line_id', '=', renewal_line.id)])
assert len(renewal_sb_comm) == 4, \
    'expected exactly 4 SB records at renewal (Kasem + 3 DD group members), got %d — SB paid more than once' % len(renewal_sb_comm)
by_emp_renewal_amount = {c.employee_id: c.commission_amount for c in renewal_sb_comm}
assert round(by_emp_renewal_amount[kasem], 2) == 300.0, by_emp_renewal_amount  # 0.3%% of 100000, NOT 0.6%% (Year-1's rate)
assert round(sum(by_emp_renewal_amount.get(e, 0.0) for e in (masud, jamal, anwar)), 2) == 600.0, by_emp_renewal_amount  # 0.6%%, NOT 1.0%%
ok('renewal-year Special Bonus distributes EXACTLY ONCE (4 records, Kasem 300 + DD group 600 — the '
   'renewal rate, not Year-1\'s rate doubled on top) — regression test for the production duplication bug')

# ══════════════════ 7. Unresolved designation -> 0%% + non-blocking chatter note ══════════════════
job_extra = env['hr.job'].create({'name': 'SBRule NoRule Manager', 'hierarchy_level': 45})
extra_winner = env['hr.employee'].create({'name': 'SBRule Extra Winner', 'job_id': job_extra.id, 'enable_commission': True})
extra_dup = env['hr.employee'].create({'name': 'SBRule Extra Dup', 'job_id': job_extra.id, 'enable_commission': True, 'parent_id': extra_winner.id})
almas2 = env['hr.employee'].create({'name': 'SBRule Almas2 MM', 'job_id': job_mm.id, 'enable_commission': True, 'parent_id': extra_dup.id})
project.write({'split_company_percent': 89.4})  # pre-widen the pool so adding Extra Manager's 1%% rule below keeps balance
env['designation.commission.rule'].create({
    'designation_level_id': job_extra.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': 1.0})]})
inv2 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 50000.0, 'duration_years': 1,
    'referrer_employee_id': almas2.id, 'sb_percent': 1.6,
})
inv2.action_confirm()  # never blocks, even though job_extra has NO designation.sb.rule anywhere
# extra_dup is NEARER (almas2's direct upline) so it WINS normal commission;
# extra_winner (farther) is the one skipped/SB-eligible for this designation.
extra_dup_line = inv2.sb_line_ids.filtered(lambda l: l.employee_id == extra_winner)
assert extra_dup_line and extra_dup_line.sb_rate == 0.0, extra_dup_line
note = inv2.message_ids.filtered(lambda m: 'no configured rate found' in (m.body or ''))
# One note per generation pass (Year 1, plus one more per renewal year if any
# renewal lines were generated for this investment) — never zero, never blocking.
assert note and all('SBRule NoRule Manager' in n for n in note.mapped('body')), note.mapped('body')
ok('SB-eligible designation with NO configured rule gets 0%%, confirmation still succeeds, '
   'a non-blocking chatter note names it (once per generation pass)')

# ══════════════════ 8. Backward compatibility: an OLD-style (share_percent) line is never touched ══════════════════
partner2 = env['res.partner'].create({'name': 'SBRule Legacy Investor'})
inv3 = env['investment.record'].create({
    'partner_id': partner2.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 20000.0, 'duration_years': 1,
    'referrer_employee_id': almas.id, 'sb_percent': 1.6,
})
# Simulate a pre-v19.0.2.1.27 admin having manually picked one recipient BEFORE
# confirming (draft-time eligibility is live-computed, same underlying logic).
inv3.sb_line_ids = [(0, 0, {'employee_id': kasem.id, 'share_percent': 60.0})]
inv3.action_confirm()
# The new generator must have skipped entirely (sb_line_ids was already non-empty)
assert len(inv3.sb_line_ids) == 1 and inv3.sb_line_ids.share_percent == 60.0 and not inv3.sb_line_ids.sb_rate
ok('generation method skips a record that already has a manually-created (legacy) sb_line — never overwritten')

legacy_comm = Comm.search([
    ('investment_record_id', '=', inv3.id), ('stream_type', '=', 'special_bonus'),
    ('renewal_line_id', '=', False)])
# OLD formula: pool = 20000 * 1.6%% = 320; Kasem's 60%% share = 192
assert len(legacy_comm) == 1
assert round(legacy_comm.commission_amount, 2) == 192.0, legacy_comm.commission_amount
ok('legacy share_percent line pays via the EXACT old pool/share formula (320 pool x 60%% = 192) — untouched by the redesign')

# ══════════════════ 9. Installment plan: frozen once, reused unchanged across payments ══════════════════
partner.write({'phone': '01700000009', 'street': 'SBRule Street'})
for job, rate in [(job_mm, 3.0), (job_dd, 2.0)]:
    rule = env['designation.commission.rule'].search([
        ('designation_level_id', '=', job.id), ('project_id', '=', project.id)], limit=1)
    rule.write({'commission_line_ids': [
        (0, 0, {'payment_type_id': book_pt.id, 'rate_type': 'percent', 'rate': rate})]})
tmpl_plan = env['product.template'].create({
    'name': 'SBRule Plot', 'is_installment_product': True, 'list_price': 600000.0,
    'real_estate_project_id': project.id,
})
plan = env['installment.plan'].create({
    'partner_id': partner.id, 'employee_id': almas.id, 'project_id': project.id,
    'installment_months': 12, 'billing_date': 5,
    'product_line_ids': [(0, 0, {'product_id': tmpl_plan.product_variant_id.id,
                                 'quantity': 1, 'price_unit': 600000.0})],
})
plan.write({'sb_percent': 1.6})
plan.action_confirm()
plan_sb_lines = plan.sb_line_ids
plan_dd_rate_total = round(sum(l.sb_rate for l in plan_sb_lines.filtered(
    lambda l: l.employee_id in (masud, jamal, anwar))), 4)
assert plan_dd_rate_total == 1.0, plan_dd_rate_total
ok('plan confirm: same per-designation split as the investment side (DD group totals 1.0%%)')

first_payment = plan._cascade_sb_for_payment(100000.0)
first_kasem_amount = sum(c.commission_amount for c in first_payment if c.employee_id == kasem)
assert round(first_kasem_amount, 2) == 600.0, first_kasem_amount  # 0.6%% of 100000

# Now change the underlying rule AFTER the plan already confirmed — must NOT affect future payments
rule_ad.write({'sb_rate': 5.0})
second_payment = plan._cascade_sb_for_payment(100000.0)
second_kasem_amount = sum(c.commission_amount for c in second_payment if c.employee_id == kasem)
assert round(second_kasem_amount, 2) == 600.0, second_kasem_amount  # STILL 0.6%%, not 5.0%%
ok('CRITICAL: a second payment reuses the exact same frozen sb_rate even after the '
   'underlying designation.sb.rule was edited in between — never re-resolved')

# ══════════════════ 10. Soft-warning balance status — never blocks, message differs correctly ══════════════════
rule_ad.write({'sb_rate': 0.6})  # restore after scenario 9 deliberately changed it
project.write({'split_special_bonus_percent': 1.6})
assert round(project.sb_designation_total, 2) == 1.6, project.sb_designation_total  # rule_dd 1.0 + rule_ad 0.6
assert 'matching' in project.sb_designation_status, project.sb_designation_status
ok('soft-warning: rules total (1.6) exactly matches Special Bonus %% (1.6) — "matching" message')

project.write({'split_special_bonus_percent': 5.0})  # rules total (1.6) now BELOW this
assert 'BELOW' in project.sb_designation_status, project.sb_designation_status
ok('soft-warning: Special Bonus %% (5.0) raised above rules total (1.6) — "BELOW" message, save still succeeded')

project.write({'split_special_bonus_percent': 0.5})  # rules total (1.6) now ABOVE this
assert 'ABOVE' in project.sb_designation_status, project.sb_designation_status
ok('soft-warning: Special Bonus %% (0.5) lowered below rules total (1.6) — "ABOVE" message, save still succeeded '
   '(never raises, unlike the hard Commission %% balance constraint)')

env.cr.rollback()
print()
print('=== SPECIAL BONUS DESIGNATION RULES TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
