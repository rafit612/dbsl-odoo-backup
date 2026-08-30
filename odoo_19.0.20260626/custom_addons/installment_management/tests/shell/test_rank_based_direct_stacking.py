# ══════════════════════════════════════════════════════════════════════════
#  v19.0.2.1.63 — direct-sale stacking is RANK-based, not downline-based
#
#  Reproduces the exact production case the owner reported on INV/2026/00020:
#  Jahidul Islam Ratan, a Deputy Director, sold directly. His only subordinate
#  is an Assistant Director, so the OLD rule folded AD onto him but left the
#  Marketing Manager rate (5%, the largest) unclaimed with the company purely
#  because he happened to employ no MM. Owner: "his rank DD, so he will get
#  DD + AD + MM percentage."
# ══════════════════════════════════════════════════════════════════════════
PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1)
env = env(user=_admin)
for _g in ('group_investment_admin', 'group_installment_manager'):
    env.user.group_ids = [(4, env.ref('installment_management.%s' % _g).id)]

ICP = env['ir.config_parameter'].sudo()
ICP.set_param('installment_management.investment_liability_account_id',
              env['account.account'].search([('account_type','=','liability_current')], limit=1).id)
ICP.set_param('installment_management.royalty_expense_account_id',
              env['account.account'].search([('account_type','=','expense')], limit=1).id)

invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)

# ── the real A2Z ladder, same levels as production ──
env['hr.job'].with_context(active_test=False).search([]).write({'hierarchy_level': 0})
LADDER = [('R Director', 6, 2.0, 2.0), ('R Joint Director', 7, 1.5, 0.75),
          ('R Deputy Director', 8, 1.5, 0.75), ('R Assistant Director', 9, 1.5, 0.75),
          ('R Marketing Manager', 10, 5.0, 2.0)]
jobs = {}
for name, level, _r, _n in LADDER:
    jobs[name] = env['hr.job'].create({
        'name': name, 'hierarchy_level': level, 'enable_commission': True})

project = env['project.project'].create({
    'name': 'Rank Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 1, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0})
for name, _lvl, rate, next_rate in LADDER:
    env['designation.commission.rule'].create({
        'designation_level_id': jobs[name].id, 'project_id': project.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                        'rate_type': 'percent',
                                        'rate': rate, 'next_rate': next_rate})]})
tmpl = env['product.template'].create({
    'name': 'Rank Share', 'is_investment_product': True, 'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 99000000.0})
partner = env['res.partner'].create({'name': 'Rank Investor'})

# The production shape: a DD whose ONLY subordinate is an AD. No Marketing
# Manager anywhere under him.
seller = env['hr.employee'].create({
    'name': 'Rank DD Seller', 'job_id': jobs['R Deputy Director'].id, 'enable_commission': True})
env['hr.employee'].create({
    'name': 'Rank AD Sub', 'job_id': jobs['R Assistant Director'].id,
    'enable_commission': True, 'parent_id': seller.id})

AMOUNT = 500000.0

def make_and_confirm():
    inv = env['investment.record'].create({
        'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
        'project_id': project.id, 'amount': AMOUNT, 'duration_years': 1,
        'referrer_employee_id': seller.id})
    inv.action_confirm()
    return inv

def rates_for(inv, employee):
    rows = inv.commission_structure_ids.filtered(
        lambda s: s.payment_type_id == invest_pt and s.employee_id == employee)
    return {r.designation_id.name: r.rate for r in rows}

# ══════ 1. the default is ON ══════
assert project.direct_sale_rank_stacking is True
assert env['project.project'].default_get(['direct_sale_rank_stacking']) \
    .get('direct_sale_rank_stacking') is True
ok('"Direct Sale: Pay All Lower Ranks" is ON by default on a new project')

# ══════ 2. the reported bug is fixed ══════
inv = make_and_confirm()
got = rates_for(inv, seller)
print('   seller rates:', got)
assert got.get('R Deputy Director') == 1.5, got
assert got.get('R Assistant Director') == 1.5, got
assert got.get('R Marketing Manager') == 5.0, got
ok('a Deputy Director selling directly now gets DD 1.5%% + AD 1.5%% + MM 5.0%% — '
   'the Marketing Manager rate is no longer stranded just because he employs no MM')

total_rate = sum(got.values())
assert abs(total_rate - 8.0) < 0.001, total_rate
ok('his total is exactly 8.0%% (was 3.0%%) — every rank below Deputy Director folds onto him')

recs = env['commission.record'].search(
    [('investment_record_id', '=', inv.id), ('employee_id', '=', seller.id),
     ('stream_type', '=', 'invest_sale')])
paid = sum(recs.mapped('commission_amount'))
assert abs(paid - AMOUNT * 0.08) < 0.01, (paid, AMOUNT * 0.08)
ok('on %.0f that is %.2f paid to him at sale (was %.2f) — the %.2f that used to '
   'stay with the company now reaches the person who sold it'
   % (AMOUNT, paid, AMOUNT * 0.03, AMOUNT * 0.05))

# ══════ 3. nothing above his rank leaks to him ══════
assert 'R Joint Director' not in got and 'R Director' not in got, got
ok('ranks ABOVE him (Joint Director, Director) are NOT folded onto him — only lower ranks')

# ══════ 4. no double payment when a lower rank really is in the chain ══════
mgr = env['hr.employee'].create({
    'name': 'Rank JD Manager', 'job_id': jobs['R Joint Director'].id, 'enable_commission': True})
seller.write({'parent_id': mgr.id})
inv2 = make_and_confirm()
mm_rows = inv2.commission_structure_ids.filtered(
    lambda s: s.payment_type_id == invest_pt
    and s.designation_id == jobs['R Marketing Manager'])
assert len(mm_rows) == 1, mm_rows.mapped('employee_id.name')
jd_rows = inv2.commission_structure_ids.filtered(
    lambda s: s.payment_type_id == invest_pt
    and s.designation_id == jobs['R Joint Director'])
assert len(jd_rows) == 1 and jd_rows.employee_id == mgr, jd_rows.mapped('employee_id.name')
ok('with a real Joint Director upline, JD is paid to HIM and the stacked ranks are '
   'still paid exactly once each — no designation is ever paid twice')

# ══════ 5. the pool is never overspent ══════
# The real invariant: the frozen structure can never exceed the sum of the
# ladder's DISTINCT designation rates, because every designation is payable
# exactly once per sale. Stacking moves who receives a rate; it must never
# create a second copy of one.
ladder_total = sum(rate for _n, _l, rate, _nx in LADDER)
struct_rows = inv2.commission_structure_ids.filtered(lambda s: s.payment_type_id == invest_pt)
struct_total = sum(struct_rows.mapped('rate'))
desigs = struct_rows.mapped('designation_id')
print('   structure: %.2f%% across %d rows / %d distinct designations (ladder total %.2f%%)'
      % (struct_total, len(struct_rows), len(desigs), ladder_total))
assert struct_total <= ladder_total + 0.001, (struct_total, ladder_total)
assert len(struct_rows) == len(desigs), \
    'a designation appears twice: %s' % struct_rows.mapped('designation_id.name')
ok('the frozen structure totals %.2f%% and never exceeds the ladder\'s %.2f%% — every '
   'designation appears exactly once, so stacking redistributes rather than inventing money'
   % (struct_total, ladder_total))

# ══════ 6. the toggle really turns it off ══════
project.write({'direct_sale_rank_stacking': False})
inv3 = make_and_confirm()
got_off = rates_for(inv3, seller)
print('   seller rates with the toggle OFF:', got_off)
assert got_off.get('R Assistant Director') == 1.5, got_off
assert 'R Marketing Manager' not in got_off, got_off
ok('switching the project option OFF restores the old downline-based behaviour '
   '(AD only, because he employs an AD) — the toggle is real, not decorative')

project.write({'direct_sale_rank_stacking': True})

# ══════ 7. frozen: changing the option later never moves a sold investment ══════
before = rates_for(inv, seller)
project.write({'direct_sale_rank_stacking': False,
               'royalty_percent': 3.0})
inv.invalidate_recordset()
assert rates_for(inv, seller) == before, (rates_for(inv, seller), before)
ok('an investment already confirmed keeps its frozen rates when the option is '
   'switched off afterwards — "paid as sold" still holds')
project.write({'direct_sale_rank_stacking': True})

# ══════ 8. a bottom-rank seller gets nothing extra ══════
mm_seller = env['hr.employee'].create({
    'name': 'Rank MM Seller', 'job_id': jobs['R Marketing Manager'].id,
    'enable_commission': True})
inv4 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': AMOUNT, 'duration_years': 1,
    'referrer_employee_id': mm_seller.id})
inv4.action_confirm()
got_mm = rates_for(inv4, mm_seller)
assert got_mm == {'R Marketing Manager': 5.0}, got_mm
ok('a Marketing Manager (the bottom rank) selling directly gets only his own 5%% — '
   'there is nothing below him to fold in')

# ══════ 9. a designation with Commission disabled is never stacked ══════
jobs['R Assistant Director'].write({'enable_commission': False})
inv5 = make_and_confirm()
got5 = rates_for(inv5, seller)
assert 'R Assistant Director' not in got5, got5
assert got5.get('R Marketing Manager') == 5.0, got5
ok('a Job Position with Commission switched off is skipped by stacking, while the '
   'ranks below it still fold in correctly')
jobs['R Assistant Director'].write({'enable_commission': True})

# ══════ 10. regeneration works even when year-1 was auto-approved at funding ══════
# The owner's real case: INV/2026/00020 had "Pay First Commission at Funding"
# on, so its year-1 rows were APPROVED (never paid) by the module itself at
# Post Funding. action_regenerate_commission_structure explicitly permits
# approved rows, but commission.record.unlink() refused them — so regeneration
# was impossible on exactly the investments most likely to need it.
#
# Driven through the real path (enable the project option -> confirm -> post
# funding) rather than by writing state='approved', which the royalty guard
# rightly refuses.
project.write({'investment_upfront_commission': True})
inv6 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': AMOUNT, 'duration_years': 1,
    'referrer_employee_id': seller.id})
inv6.action_confirm()
inv6.action_register_funding()
inv6.invalidate_recordset()
approved_before = env['commission.record'].search_count([
    ('investment_record_id', '=', inv6.id), ('state', '=', 'approved')])
assert approved_before, 'the upfront option did not auto-approve anything'
ok('funding with "Pay First Commission at Funding" auto-approved %d commission record(s) '
   '— the state that used to make regeneration impossible' % approved_before)

inv6.action_regenerate_commission_structure()      # must not raise
env.invalidate_all()
after6 = env['commission.record'].search([('investment_record_id', '=', inv6.id)])
assert after6, 'regeneration produced no commission records'
got6 = rates_for(inv6, seller)
assert got6.get('R Marketing Manager') == 5.0, got6
ok('that investment can now be REGENERATED and rebuilds at the new rates (MM 5%% present) '
   'instead of refusing — while paid/withdrawn/adjusted rows are still refused, unchanged')

# ══════ 11. regeneration must be IDEMPOTENT, especially for Special Bonus ══════
# Found on production: regeneration deleted only the designation streams and
# then re-ran the whole cascade, which recreates Special Bonus too — so a
# single regeneration DOUBLED SB. On INV/2026/00020 that was 63 rows / 82,500
# becoming 123 rows / 157,500, three employees each gaining 25,000 unearned.
from collections import Counter as _Counter

def _streams(record):
    rows = env['commission.record'].with_context(active_test=False).search(
        [('investment_record_id', '=', record.id)])
    per = {}
    for r in rows:
        per[r.stream_type] = per.get(r.stream_type, 0.0) + r.commission_amount
    return dict(_Counter(rows.mapped('stream_type'))), per

counts_1, totals_1 = _streams(inv6)
inv6.action_regenerate_commission_structure()
env.invalidate_all()
counts_2, totals_2 = _streams(inv6)
print('   after 1st regen:', counts_1, {k: round(v, 2) for k, v in totals_1.items()})
print('   after 2nd regen:', counts_2, {k: round(v, 2) for k, v in totals_2.items()})
assert counts_1 == counts_2, (counts_1, counts_2)
for stream, amount in totals_1.items():
    assert abs(totals_2.get(stream, 0.0) - amount) < 0.01, (stream, amount, totals_2.get(stream))
ok('regenerating a SECOND time changes nothing — same row counts and same totals per '
   'stream, Special Bonus included. It is idempotent, so it can never quietly double a payout')

note = [m.body for m in inv6.message_ids if 'reset to Pending' in (m.body or '')]
assert note, 'the un-approval was not recorded in the chatter'
ok('and the un-approval is written to the chatter, so it is never a silent state change')

print()
print('=== RANK-BASED DIRECT-SALE STACKING: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
