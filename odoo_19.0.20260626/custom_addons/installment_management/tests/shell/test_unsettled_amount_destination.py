# Functional test: Unsettled Amount Destination (Company/Agency, default
# Company) + non-blocking designation-vs-Commission% status on project/product
# (v19.0.2.1.5). Run on the scratch DB via odoo shell; rolls back at the end.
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

invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)

# Hooks.py auto-provisions the accounts action_post/reclassification needs
# (unallocated_incharge_payable, employee_commission_payable, agency_payable,
# commission_retention_income) — verify they're actually configured, since
# this feature has never been exercised by the shell suite before.
for key in ('unallocated_incharge_payable_account_id', 'employee_commission_payable_account_id',
           'agency_payable_account_id', 'commission_retention_income_account_id'):
    assert ICP.get_param('installment_management.%s' % key), key
ok('hooks.py auto-provisioned the In-charge pool accounting accounts')

# Default destination is Company, no partner needed.
assert ICP.get_param('installment_management.unsettled_amount_destination', 'company') == 'company'
ok('default Unsettled Amount Destination is Company')

job = env['hr.job'].create({'name': 'UAD Seller'})
seller = env['hr.employee'].create({'name': 'UAD Seller Emp', 'job_id': job.id, 'enable_commission': True})
partner = env['res.partner'].create({'name': 'UAD Investor'})
agency_partner = env['res.partner'].create({'name': 'UAD Agency'})

project = env['project.project'].create({
    'name': 'UAD Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 1, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
env['designation.commission.rule'].create({
    'designation_level_id': job.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                    'rate_type': 'percent', 'rate': 10.0})]})
project.write({'split_company_percent': 85.0, 'split_agency_percent': 5.0})
assert project.split_commission_percent == 10.0, project.split_commission_percent  # 100-85-5-0-0=10
ok('project set up: company 85 + agency 5 (commission auto-fills to 10, matching the 10%% rule)')

tmpl = env['product.template'].create({
    'name': 'UAD Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})

# ── 1. SB leftover routes to Company by default ──
inv1 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': seller.id, 'sb_percent': 1.0,
})
inv1.action_confirm()
inv1.action_register_funding()
adj1 = env['investment.amount.split'].search([
    ('investment_record_id', '=', inv1.id), ('split_type', '=', 'sb_adjustment')])
assert adj1 and adj1.company_amount == 1000.0 and adj1.agency_amount == 0.0
ok('SB leftover (no recipients, whole 1000 pool) routes to Company by default')

# ── 2. Switch destination to Agency, verify SB leftover follows ──
ICP.set_param('installment_management.unsettled_amount_destination', 'agency')
inv2 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': seller.id, 'sb_percent': 1.0,
})
inv2.action_confirm()
inv2.action_register_funding()
adj2 = env['investment.amount.split'].search([
    ('investment_record_id', '=', inv2.id), ('split_type', '=', 'sb_adjustment')])
assert adj2 and adj2.agency_amount == 1000.0 and adj2.company_amount == 0.0
ok('setting switched to Agency: SB leftover (1000) now routes to Agency, Company gets 0')

# ── 3. In-charge no-recipient pool: Agency destination WITHOUT a configured
#      default partner is blocked with a clear error ──
tmpl_inch = env['product.template'].create({
    'name': 'UAD Incharge Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
    'incharge_type': 'percent', 'incharge_percent': 1.0,
})
inv3 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl_inch.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': seller.id,
})
inv3.action_confirm()
assert inv3.unallocated_incharge_pool_ids, 'no recipient selected -> pool must exist'
guard = False
try:
    with env.cr.savepoint():
        inv3.action_register_funding()
except UserError:
    guard = True
env.invalidate_all()
assert guard
ok('In-charge pool auto-routing to Agency is BLOCKED without a Default Agency Partner configured')

# ── 4. Configure the default agency partner: funding now auto-allocates ──
ICP.set_param('installment_management.unsettled_agency_partner_id', agency_partner.id)
inv3.action_register_funding()
pool3 = inv3.unallocated_incharge_pool_ids
assert pool3.state == 'allocated', pool3.state
assert pool3.remaining_amount == 0.0
alloc3 = pool3.allocation_ids
assert len(alloc3) == 1 and alloc3.recipient_type == 'agency'
assert alloc3.agency_partner_id == agency_partner
assert alloc3.state == 'posted'
assert alloc3.move_id and alloc3.move_id.state == 'posted'
ok('In-charge pool with a configured Default Agency Partner auto-allocates + auto-posts to Agency on funding')

# ── 5. Switch back to Company: no-recipient pool auto-allocates to Company, no partner needed ──
ICP.set_param('installment_management.unsettled_amount_destination', 'company')
inv4 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl_inch.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': seller.id,
})
inv4.action_confirm()
inv4.action_register_funding()
pool4 = inv4.unallocated_incharge_pool_ids
assert pool4.state == 'allocated'
alloc4 = pool4.allocation_ids
assert len(alloc4) == 1 and alloc4.recipient_type == 'company'
assert alloc4.state == 'posted'
ok('In-charge pool auto-allocates + auto-posts to Company by default (no partner needed)')

# ── 6. Project/product designation-mismatch is now informational only ──
job2 = env['hr.job'].create({'name': 'UAD Mismatch Job'})
project2 = env['project.project'].create({'name': 'UAD Mismatch Project', 'is_real_estate': True})
env['designation.commission.rule'].create({
    'designation_level_id': job2.id, 'project_id': project2.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                    'rate_type': 'percent', 'rate': 5.0})]})
# Company+Agency alone -> Commission auto-fills to 15 (100-80-5), but rules total only 5.
project2.write({'split_company_percent': 80.0, 'split_agency_percent': 5.0})
assert project2.split_commission_percent == 15.0
assert project2.designation_commission_total == 5.0
assert 'BELOW' in project2.designation_commission_status
ok('saving a project with a real designation mismatch (rules 5%% vs Commission 15%%) is NOT blocked; '
   'shown as informational status only')

env.cr.rollback()
print()
print('=== UNSETTLED AMOUNT DESTINATION TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
