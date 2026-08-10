# Functional test: rank-inversion Special Bonus (v19.0.2.1.21).
#
# Real production scenario: Kasem Sikder (Assistant Director) is the actual
# upline/manager of several Deputy Directors — but by hierarchy_level,
# Assistant Director (9) is numerically MORE JUNIOR than Deputy Director (7).
# His title doesn't reflect real seniority over the person he manages here,
# so he does not win his own designation slot normally — he becomes
# Special-Bonus-eligible instead (like a duplicate-designation skip), and
# his designation is freed up for hierarchy-level-gap bridging onto whoever
# the properly-ranked senior winner turns out to be (Babul, the nearest
# Deputy Director). This is safe because SB draws from a SEPARATE pool
# (carved from Company) — Assistant Director's Commission-pool share goes to
# Babul once, Kasem's SB share comes from an entirely different bucket, so
# nothing is ever paid twice for the same money.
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

invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
book_pt = env['installment.payment.type'].search([('code', '=', 'BOOK')], limit=1)

# ── Exact real chain: Almas(MM) -> Babul(DD) -> Masud(DD,dup) -> Anwar(DD,dup) -> Kasem(AD, rank-inverted) ──
job_mm = env['hr.job'].create({'name': 'RankInv MM', 'hierarchy_level': 10})
job_dd = env['hr.job'].create({'name': 'RankInv DD', 'hierarchy_level': 7})
job_jd = env['hr.job'].create({'name': 'RankInv JD', 'hierarchy_level': 8})
job_ad = env['hr.job'].create({'name': 'RankInv AD', 'hierarchy_level': 9})  # numerically junior to DD, yet manages DDs

kasem = env['hr.employee'].create({'name': 'RankInv Kasem AD', 'job_id': job_ad.id, 'enable_commission': True})
anwar = env['hr.employee'].create({'name': 'RankInv Anwar DD', 'job_id': job_dd.id, 'enable_commission': True, 'parent_id': kasem.id})
masud = env['hr.employee'].create({'name': 'RankInv Masud DD', 'job_id': job_dd.id, 'enable_commission': True, 'parent_id': anwar.id})
babul = env['hr.employee'].create({'name': 'RankInv Babul DD', 'job_id': job_dd.id, 'enable_commission': True, 'parent_id': masud.id})
almas = env['hr.employee'].create({'name': 'RankInv Almas MM', 'job_id': job_mm.id, 'enable_commission': True, 'parent_id': babul.id})

partner = env['res.partner'].create({'name': 'RankInv Investor'})
project = env['project.project'].create({
    'name': 'RankInv Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 1, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
for job, rate in [(job_mm, 3.0), (job_dd, 2.0), (job_jd, 1.5), (job_ad, 1.0)]:
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': project.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': rate})]})
project.write({
    'split_company_percent': 91.5, 'split_agency_percent': 0.0,
    'split_special_bonus_percent': 1.0,
})
assert project.split_commission_percent == 7.5, project.split_commission_percent
ok('setup: 4 designations (MM 3, DD 2, JD 1.5, AD 1), Commission %% = 7.5, SB %% = 1')

tmpl = env['product.template'].create({
    'name': 'RankInv Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})

# ── Draft-time eligibility (before confirm) already reflects rank inversion ──
inv = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': almas.id, 'sb_percent': 1.0,
})
elig = inv._get_sb_eligible_employee_ids()
assert elig == {masud.id, anwar.id, kasem.id}, elig
ok('draft: SB-eligible = Masud + Anwar (duplicate DD) + Kasem (rank inversion) — all three, before confirm')

# ── Confirm: Kasem is skipped, Babul absorbs DD + JD (bridged) + AD (bridged, freed by Kasem being skipped) ──
inv.action_confirm()
struct = inv.commission_structure_ids.filtered(lambda s: s.payment_type_id == invest_pt)
by_emp_desig = {(s.employee_id.id, s.designation_id.id): s.rate for s in struct}
assert by_emp_desig.get((babul.id, job_dd.id)) == 2.0, by_emp_desig
assert by_emp_desig.get((babul.id, job_jd.id)) == 1.5, by_emp_desig
assert by_emp_desig.get((babul.id, job_ad.id)) == 1.0, by_emp_desig
assert (kasem.id, job_ad.id) not in by_emp_desig
assert len(struct) == 4, struct.mapped('designation_id.name')  # Almas + Babul(x3)
ok('frozen structure: Babul has 3 rows (own DD 2%% + bridged JD 1.5%% + bridged AD 1%%, freed by Kasem being skipped)')

Comm = env['commission.record']
invest_sale = Comm.search([('investment_record_id', '=', inv.id), ('stream_type', '=', 'invest_sale')])
by_emp = {}
for c in invest_sale:
    by_emp.setdefault(c.employee_id, 0.0)
    by_emp[c.employee_id] += c.commission_amount
assert round(by_emp.get(babul, 0.0), 2) == 4500.0, by_emp  # 2000 + 1500 + 1000
assert round(by_emp.get(almas, 0.0), 2) == 3000.0, by_emp
assert kasem not in by_emp
assert round(sum(by_emp.values()), 2) == 7500.0  # exactly the 7.5% Commission pool
ok('Babul earns 4500 (2000 own + 1500 JD + 1000 AD); Almas 3000; Kasem gets ZERO normal commission — total 7500 = exactly the pool')

# ── Kasem is frozen as SB candidate with reason_type = rank_inversion ──
kasem_candidate = inv.sb_candidate_ids.filtered(lambda c: c.employee_id == kasem)
assert len(kasem_candidate) == 1
assert kasem_candidate.reason_type == 'rank_inversion'
assert kasem_candidate.blocker_employee_id == anwar  # the junior report whose level triggered it
assert 'more junior' in kasem_candidate.reason
ok('Kasem frozen as SB candidate: reason_type=rank_inversion, blocker=Anwar (his junior report)')

dup_candidates = inv.sb_candidate_ids.filtered(lambda c: c.employee_id in (masud, anwar))
assert len(dup_candidates) == 2
assert all(c.reason_type == 'duplicate' for c in dup_candidates)
ok('Masud + Anwar still frozen as classic duplicate-designation SB candidates (unchanged)')

# ── Kasem is genuinely SB-eligible: v19.0.2.1.27+ auto-generates his SB line
#    (no designation.sb.rule configured in this test, so it freezes at 0%%,
#    but the row exists — proving eligibility — and can be given a real rate
#    by configuring a Special Bonus Rule for his designation) ──
kasem_sb_line = inv.sb_line_ids.filtered(lambda l: l.employee_id == kasem)
assert kasem_sb_line and kasem_sb_line.designation_id == job_ad
ok('Kasem automatically has an SB line frozen (0%%, no rule configured) — proves he is genuinely SB-eligible, not just excluded')

# ══════════════════ INSTALLMENT PLAN SIDE: same algorithm ══════════════════
partner.write({'phone': '01700000004', 'street': 'RankInv Street'})
for job, rate in [(job_mm, 3.0), (job_dd, 2.0), (job_jd, 1.5), (job_ad, 1.0)]:
    rule = env['designation.commission.rule'].search([
        ('designation_level_id', '=', job.id), ('project_id', '=', project.id)], limit=1)
    rule.write({'commission_line_ids': [
        (0, 0, {'payment_type_id': book_pt.id, 'rate_type': 'percent', 'rate': rate})]})
tmpl_plan = env['product.template'].create({
    'name': 'RankInv Plot', 'is_installment_product': True, 'list_price': 600000.0,
    'real_estate_project_id': project.id,
})
plan = env['installment.plan'].create({
    'partner_id': partner.id, 'employee_id': almas.id, 'project_id': project.id,
    'installment_months': 12, 'billing_date': 5,
    'product_line_ids': [(0, 0, {'product_id': tmpl_plan.product_variant_id.id,
                                 'quantity': 1, 'price_unit': 600000.0})],
})
plan_elig = plan._get_plan_sb_eligible_employee_ids()
assert plan_elig == {masud.id, anwar.id, kasem.id}, plan_elig
ok('plan draft: same SB-eligible set (Masud + Anwar duplicate, Kasem rank inversion) before confirm')

plan.action_confirm()
plan_struct = plan.commission_structure_ids.filtered(lambda s: s.payment_type_id == book_pt)
by_emp_desig_plan = {(s.employee_id.id, s.designation_id.id): s.rate for s in plan_struct}
assert by_emp_desig_plan.get((babul.id, job_dd.id)) == 2.0, by_emp_desig_plan
assert by_emp_desig_plan.get((babul.id, job_jd.id)) == 1.5, by_emp_desig_plan
assert by_emp_desig_plan.get((babul.id, job_ad.id)) == 1.0, by_emp_desig_plan
assert (kasem.id, job_ad.id) not in by_emp_desig_plan
ok('plan frozen structure: Babul absorbs DD+JD+AD exactly like the investment side')

booked = env['mlm.commission.engine'].cascade_for_sale(plan, 'BOOK', 100000.0)
by_emp_plan = {}
for c in booked:
    by_emp_plan.setdefault(c.employee_id, 0.0)
    by_emp_plan[c.employee_id] += c.commission_amount
assert round(by_emp_plan.get(babul, 0.0), 2) == 4500.0, by_emp_plan
assert kasem not in by_emp_plan
ok('plan BOOK payment: Babul earns 4500, Kasem gets zero normal commission — same algorithm, both sides')

kasem_plan_candidate = plan.sb_candidate_ids.filtered(lambda c: c.employee_id == kasem)
assert kasem_plan_candidate.reason_type == 'rank_inversion'
ok('plan side: Kasem frozen as SB candidate with reason_type=rank_inversion too')

# ══════════════════ REGRESSION: normal (non-inverted) chain unaffected ══════════════════
job_senior = env['hr.job'].create({'name': 'RankInv Normal Senior', 'hierarchy_level': 31})
job_junior = env['hr.job'].create({'name': 'RankInv Normal Junior', 'hierarchy_level': 32})
senior_emp = env['hr.employee'].create({'name': 'RankInv Normal Senior Emp', 'job_id': job_senior.id, 'enable_commission': True})
junior_emp = env['hr.employee'].create({
    'name': 'RankInv Normal Junior Emp', 'job_id': job_junior.id, 'enable_commission': True,
    'parent_id': senior_emp.id})
project2 = env['project.project'].create({
    'name': 'RankInv Normal Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 1, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
for job, rate in [(job_senior, 2.0), (job_junior, 3.0)]:
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': project2.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': rate})]})
project2.write({'split_company_percent': 95.0, 'split_agency_percent': 0.0})
tmpl2 = env['product.template'].create({
    'name': 'RankInv Normal Share', 'is_investment_product': True,
    'real_estate_project_id': project2.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})
inv2 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl2.product_variant_id.id,
    'project_id': project2.id, 'amount': 50000.0, 'duration_years': 1,
    'referrer_employee_id': junior_emp.id,
})
inv2.action_confirm()
struct2 = inv2.commission_structure_ids.filtered(lambda s: s.payment_type_id == invest_pt)
assert len(struct2) == 2, struct2.mapped('designation_id.name')  # each gets only their own — properly ordered, no inversion
assert not inv2.sb_candidate_ids
ok('regression: a normal, properly-ranked chain (senior numerically outranks junior) has no rank-inversion skips at all')

env.cr.rollback()
print()
print('=== RANK-INVERSION SPECIAL BONUS TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
