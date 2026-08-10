# Functional test: migrations/19.0.2.1.17/post-migrate.py — backfills the
# missing Investment Sale / Renewal designation commission for already-
# confirmed investments whose frozen commission structure came out EMPTY
# because the designation rates weren't configured at confirmation time
# (the real production bug: an investment referred directly by a Deputy
# Director whose designations had rules but no INVEST commission line).
#
# Run on the scratch DB via odoo shell; rolls back.
env = env  # noqa
import importlib.util
from pathlib import Path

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

# Load the migration module directly by path (its folder/file names aren't
# valid Python identifiers, so a normal import won't work).
from odoo.modules.module import get_module_path
mig_path = Path(get_module_path('installment_management')) / 'migrations' / '19.0.2.1.17' / 'post-migrate.py'
spec = importlib.util.spec_from_file_location('mig_19_0_2_1_17', mig_path)
mig = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mig)

# ── Reproduce the bug: rules exist (so SB dedup still works) but with NO
#    commission lines at all — the exact live scenario. ──
job_dd = env['hr.job'].create({'name': 'Backfill Deputy Director'})
job_jd = env['hr.job'].create({'name': 'Backfill Joint Director'})
manager = env['hr.employee'].create({'name': 'Backfill JD Manager', 'job_id': job_jd.id, 'enable_commission': True})
referrer = env['hr.employee'].create({
    'name': 'Backfill DD Referrer', 'job_id': job_dd.id, 'enable_commission': True,
    'parent_id': manager.id})
rule_dd = env['designation.commission.rule'].create({'designation_level_id': job_dd.id})
rule_jd = env['designation.commission.rule'].create({'designation_level_id': job_jd.id})
assert not rule_dd.commission_line_ids and not rule_jd.commission_line_ids
ok('setup: rules exist for Deputy Director/Joint Director, but with ZERO commission lines (the live bug)')

partner = env['res.partner'].create({'name': 'Backfill Investor'})
project = env['project.project'].create({
    'name': 'Backfill Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
    'split_company_percent': 95.0, 'split_agency_percent': 5.0,
})
tmpl = env['product.template'].create({
    'name': 'Backfill Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})
inv = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': referrer.id,
})
inv.action_confirm()
assert not inv.commission_structure_ids
Comm = env['commission.record']
assert Comm.search_count([('investment_record_id', '=', inv.id), ('stream_type', 'in', ('invest_sale', 'referral'))]) == 0
ok('confirmed with no rates configured: frozen structure empty, zero Year-1 commission — reproduces the live bug')

ren2 = inv.renewal_line_ids.filtered(lambda l: l.year_number == 2)
assert ren2.state == 'due'
assert Comm.search_count([('renewal_line_id', '=', ren2.id), ('stream_type', '=', 'invest_renewal')]) == 0
ok('renewal year-2 already advanced to "due" with zero designation commission (same bug, per-year)')

# ── Fix the rates on the live server (what the admin does before upgrading) ──
rule_dd.write({'commission_line_ids': [(0, 0, {
    'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': 2.0, 'next_rate': 1.0})]})
rule_jd.write({'commission_line_ids': [(0, 0, {
    'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': 2.0, 'next_rate': 1.0})]})
ok('admin fixes the missing rates (Deputy Director 2%%, Joint Director 2%%)')

# ── Run the migration ──
mig.migrate(env.cr, '19.0.2.1.16')  # any truthy "version" simulates a real upgrade, not fresh install

inv.invalidate_recordset()
assert len(inv.commission_structure_ids) == 4, inv.commission_structure_ids.mapped('payment_type_id.code')  # 2x INVEST + 2x INVEST_TRAIL
ok('migration regenerates the frozen structure now that rates exist')

year1 = Comm.search([('investment_record_id', '=', inv.id), ('stream_type', 'in', ('invest_sale', 'referral'))])
by_emp = {c.employee_id: c.commission_amount for c in year1}
assert by_emp.get(referrer) == 2000.0, by_emp
assert by_emp.get(manager) == 2000.0, by_emp
ok('migration backfills Year-1 designation commission: referrer 2000, manager 2000 (2%% each of 100000)')

ren2.invalidate_recordset()
renewal2 = Comm.search([('renewal_line_id', '=', ren2.id), ('stream_type', '=', 'invest_renewal')])
by_emp_r2 = {c.employee_id: c.commission_amount for c in renewal2}
assert by_emp_r2.get(referrer) == 1000.0, by_emp_r2
assert by_emp_r2.get(manager) == 1000.0, by_emp_r2
ok('migration backfills renewal year-2 designation commission too (1000 each, next_rate)')

assert any('Migration 19.0.2.1.17' in (m or '') for m in inv.message_ids.mapped('body'))
ok('chatter records the backfill for admin review')

# ── Regression: an investment that already has SOME Year-1 commission is never touched ──
job_mm2 = env['hr.job'].create({'name': 'Backfill Untouched Marketer'})
seller2 = env['hr.employee'].create({'name': 'Backfill Untouched Seller', 'job_id': job_mm2.id, 'enable_commission': True})
env['designation.commission.rule'].create({
    'designation_level_id': job_mm2.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': 3.0})]})
inv2 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 50000.0, 'duration_years': 1,
    'referrer_employee_id': seller2.id,
})
inv2.action_confirm()
before = Comm.search([('investment_record_id', '=', inv2.id)])
mig.migrate(env.cr, '19.0.2.1.16')
inv2.invalidate_recordset()
after = Comm.search([('investment_record_id', '=', inv2.id)])
assert before == after, (before.ids, after.ids)
ok('regression: a normal investment that already earned Year-1 commission is completely untouched by the migration')

# ── Regression: rates still missing at migration time -> left untouched, no crash ──
job_dd3 = env['hr.job'].create({'name': 'Backfill Still Broken Deputy Director'})
seller3 = env['hr.employee'].create({'name': 'Backfill Still Broken Seller', 'job_id': job_dd3.id, 'enable_commission': True})
env['designation.commission.rule'].create({'designation_level_id': job_dd3.id})  # still no lines
inv3 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 50000.0, 'duration_years': 1,
    'referrer_employee_id': seller3.id,
})
inv3.action_confirm()
mig.migrate(env.cr, '19.0.2.1.16')
inv3.invalidate_recordset()
assert not inv3.commission_structure_ids
ok('regression: investment whose rates are STILL not fixed is left untouched (no crash, no fake data)')

env.cr.rollback()
print()
print('=== BACKFILL MIGRATION (19.0.2.1.17) TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
