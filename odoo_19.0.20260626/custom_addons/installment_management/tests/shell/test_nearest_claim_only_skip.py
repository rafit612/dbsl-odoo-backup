# Functional test: nearest-claim-only rule for skipped designations (v19.0.2.1.24).
#
# Real production correction from the owner, on the exact Md. Almas Ali chain:
# Md. Rafiqul Islam (Joint Director) is rank-inverted against Jushna Islam
# below him and correctly becomes SB-eligible (v19.0.2.1.21) — but the OLD
# resolve_designation_winners() then let Md. Abdul Kadir Sikder, a SECOND
# Joint Director much further up the same chain, win the normal commission
# instead, simply because he personally wasn't rank-inverted. The owner's
# explicit correction: only the NEAREST occurrence of a designation ever
# decides its fate. Once the nearest is skipped (duplicate OR rank
# inversion), the designation's money bridges straight down to the nearest
# real winner below it — exactly like a genuinely-missing designation
# already did — and every occurrence of that designation, near or far,
# becomes Special-Bonus-eligible. It must never hop past the skip to let a
# distant, unrelated holder of the same title collect it instead.
#
# This mirrors test_rank_inversion_sb.py's chain but adds a SECOND Joint
# Director further up, which is the exact shape that exposed the bug.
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

# ── Chain: Almas(MM,10) -> Babul(DD,7) -> Masud(DD,dup) -> Anwar(DD,dup) ->
#           Kasem(AD,9,rank-inverted) -> Jushna(DD,dup) -> Rafiqul(JD,8,rank-inverted) ->
#           AbdulKadir(JD,8, SECOND occurrence — must also be skipped, not win) -> Rimon(Director,6) ──
job_mm = env['hr.job'].create({'name': 'NearestClaim MM', 'hierarchy_level': 15})
job_dd = env['hr.job'].create({'name': 'NearestClaim DD', 'hierarchy_level': 12})
job_jd = env['hr.job'].create({'name': 'NearestClaim JD', 'hierarchy_level': 13})
job_ad = env['hr.job'].create({'name': 'NearestClaim AD', 'hierarchy_level': 14})
job_dir = env['hr.job'].create({'name': 'NearestClaim Director', 'hierarchy_level': 11})

rimon = env['hr.employee'].create({'name': 'NearestClaim Rimon Director', 'job_id': job_dir.id, 'enable_commission': True})
abdul_kadir = env['hr.employee'].create({'name': 'NearestClaim Abdul Kadir JD', 'job_id': job_jd.id, 'enable_commission': True, 'parent_id': rimon.id})
rafiqul = env['hr.employee'].create({'name': 'NearestClaim Rafiqul JD', 'job_id': job_jd.id, 'enable_commission': True, 'parent_id': abdul_kadir.id})
jushna = env['hr.employee'].create({'name': 'NearestClaim Jushna DD', 'job_id': job_dd.id, 'enable_commission': True, 'parent_id': rafiqul.id})
kasem = env['hr.employee'].create({'name': 'NearestClaim Kasem AD', 'job_id': job_ad.id, 'enable_commission': True, 'parent_id': jushna.id})
anwar = env['hr.employee'].create({'name': 'NearestClaim Anwar DD', 'job_id': job_dd.id, 'enable_commission': True, 'parent_id': kasem.id})
masud = env['hr.employee'].create({'name': 'NearestClaim Masud DD', 'job_id': job_dd.id, 'enable_commission': True, 'parent_id': anwar.id})
babul = env['hr.employee'].create({'name': 'NearestClaim Babul DD', 'job_id': job_dd.id, 'enable_commission': True, 'parent_id': masud.id})
almas = env['hr.employee'].create({'name': 'NearestClaim Almas MM', 'job_id': job_mm.id, 'enable_commission': True, 'parent_id': babul.id})

partner = env['res.partner'].create({'name': 'NearestClaim Investor'})
project = env['project.project'].create({
    'name': 'NearestClaim Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 1, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
for job, rate in [(job_mm, 3.5), (job_dd, 1.5), (job_jd, 1.5), (job_ad, 1.5), (job_dir, 2.0)]:
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': project.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': rate})]})
project.write({'split_company_percent': 89.25, 'split_agency_percent': 0.0, 'split_special_bonus_percent': 0.75})
assert round(project.split_commission_percent, 2) == 10.0, project.split_commission_percent
ok('setup: 5 designations (MM 3.5, DD 1.5, JD 1.5, AD 1.5, Director 2.0), Commission %% = 10.0, SB %% = 0.75')

tmpl = env['product.template'].create({
    'name': 'NearestClaim Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})

inv = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': almas.id, 'sb_percent': 0.75,
})
inv.action_confirm()

struct = inv.commission_structure_ids.filtered(lambda s: s.payment_type_id == invest_pt)
by_emp_desig = {(s.employee_id.id, s.designation_id.id): s.rate for s in struct}

# ── The core fix: Babul absorbs his own DD + BOTH bridged JD and AD ──
assert by_emp_desig.get((babul.id, job_dd.id)) == 1.5, by_emp_desig
assert by_emp_desig.get((babul.id, job_jd.id)) == 1.5, by_emp_desig
assert by_emp_desig.get((babul.id, job_ad.id)) == 1.5, by_emp_desig
assert len(struct) == 5, struct.mapped(lambda s: (s.employee_id.name, s.designation_id.name))  # Almas + Babul(x3) + Rimon
ok('frozen structure: Babul absorbs own DD (1.5%%) + BOTH bridged JD (1.5%%) + bridged AD (1.5%%) — 3 rows total')

# ── Abdul Kadir Sikder must NOT win Joint Director — he never appears in the structure ──
assert (abdul_kadir.id, job_jd.id) not in by_emp_desig, by_emp_desig
assert not struct.filtered(lambda s: s.employee_id == abdul_kadir)
ok('Md. Abdul Kadir Sikder (2nd Joint Director, further up the chain) does NOT win normal commission — the fix')

Comm = env['commission.record']
invest_sale = Comm.search([('investment_record_id', '=', inv.id), ('stream_type', '=', 'invest_sale')])
by_emp = {}
for c in invest_sale:
    by_emp.setdefault(c.employee_id, 0.0)
    by_emp[c.employee_id] += c.commission_amount
assert round(by_emp.get(babul, 0.0), 2) == 4500.0, by_emp  # 1500 + 1500 + 1500
assert round(by_emp.get(almas, 0.0), 2) == 3500.0, by_emp
assert round(by_emp.get(rimon, 0.0), 2) == 2000.0, by_emp
assert kasem not in by_emp
assert rafiqul not in by_emp
assert abdul_kadir not in by_emp
assert round(sum(by_emp.values()), 2) == 10000.0  # exactly the 10%% Commission pool
ok('Babul 4500 + Almas 3500 + Rimon 2000 = 10000 exactly the 10%% pool; nobody else earns normal commission')

# ── Both Joint Director occurrences are SB-eligible, plus the usual duplicates and rank inversions ──
elig = inv._get_sb_eligible_employee_ids()
assert elig == {masud.id, anwar.id, kasem.id, jushna.id, rafiqul.id, abdul_kadir.id}, elig
ok('SB-eligible = Masud+Anwar+Jushna (duplicate DD), Kasem (rank inversion AD), Rafiqul (rank inversion JD), '
   'AND Abdul Kadir (duplicate JD, blocked by Rafiqul) — 6 people, matching the real fix')

rafiqul_candidate = inv.sb_candidate_ids.filtered(lambda c: c.employee_id == rafiqul)
assert rafiqul_candidate.reason_type == 'rank_inversion'
assert rafiqul_candidate.blocker_employee_id == jushna
ok('Rafiqul frozen as SB candidate: reason_type=rank_inversion, blocker=Jushna (his junior report)')

abdul_kadir_candidate = inv.sb_candidate_ids.filtered(lambda c: c.employee_id == abdul_kadir)
assert abdul_kadir_candidate.reason_type == 'duplicate'
assert abdul_kadir_candidate.blocker_employee_id == rafiqul
assert 'claims this designation slot' in abdul_kadir_candidate.reason
ok('Abdul Kadir frozen as SB candidate: reason_type=duplicate, blocker=Rafiqul (nearest JD claimant, even though HE was skipped too) '
   '— and the reason text no longer falsely implies Rafiqul "received" the commission')

# ══════════════════ REGRESSION: single occurrence of a designation, itself rank-inverted, still bridges normally ══════════════════
# (i.e. the ORIGINAL Kasem-only scenario from test_rank_inversion_sb.py must be untouched by this change)
job_dd2 = env['hr.job'].create({'name': 'NearestClaim2 DD', 'hierarchy_level': 43})
job_ad2 = env['hr.job'].create({'name': 'NearestClaim2 AD', 'hierarchy_level': 44})
job_mm2 = env['hr.job'].create({'name': 'NearestClaim2 MM', 'hierarchy_level': 45})
kasem2 = env['hr.employee'].create({'name': 'NearestClaim2 Kasem AD', 'job_id': job_ad2.id, 'enable_commission': True})
babul2 = env['hr.employee'].create({'name': 'NearestClaim2 Babul DD', 'job_id': job_dd2.id, 'enable_commission': True, 'parent_id': kasem2.id})
almas2 = env['hr.employee'].create({'name': 'NearestClaim2 Almas MM', 'job_id': job_mm2.id, 'enable_commission': True, 'parent_id': babul2.id})
project3 = env['project.project'].create({
    'name': 'NearestClaim2 Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 1, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
for job, rate in [(job_mm2, 3.0), (job_dd2, 2.0), (job_ad2, 1.0)]:
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': project3.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': rate})]})
project3.write({'split_company_percent': 94.0, 'split_agency_percent': 0.0})
tmpl3 = env['product.template'].create({
    'name': 'NearestClaim2 Share', 'is_investment_product': True,
    'real_estate_project_id': project3.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})
inv3 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl3.product_variant_id.id,
    'project_id': project3.id, 'amount': 50000.0, 'duration_years': 1,
    'referrer_employee_id': almas2.id,
})
inv3.action_confirm()
struct3 = inv3.commission_structure_ids.filtered(lambda s: s.payment_type_id == invest_pt)
by_emp_desig3 = {(s.employee_id.id, s.designation_id.id): s.rate for s in struct3}
assert by_emp_desig3.get((babul2.id, job_dd2.id)) == 2.0, by_emp_desig3
assert by_emp_desig3.get((babul2.id, job_ad2.id)) == 1.0, by_emp_desig3
assert (kasem2.id, job_ad2.id) not in by_emp_desig3
ok('regression: single-occurrence rank-inversion (no farther same-designation holder) still bridges to Babul exactly as before')

env.cr.rollback()
print()
print('=== NEAREST-CLAIM-ONLY SKIP TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
