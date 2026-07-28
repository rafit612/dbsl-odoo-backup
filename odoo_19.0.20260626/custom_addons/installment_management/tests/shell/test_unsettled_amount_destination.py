# Functional test: global default -> project override -> frozen investment route.
# Run on a scratch DB via odoo shell; rolls back at the end.
env = env  # noqa
from odoo.exceptions import ValidationError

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
for key in ('unallocated_incharge_payable_account_id', 'employee_commission_payable_account_id',
            'agency_payable_account_id', 'commission_retention_income_account_id'):
    assert ICP.get_param('installment_management.%s' % key), key
ok('accounting defaults required by automatic pool routing are configured')

job = env['hr.job'].create({'name': 'UAD Seller'})
seller = env['hr.employee'].create({
    'name': 'UAD Seller Emp', 'job_id': job.id, 'enable_commission': True,
})
partner = env['res.partner'].create({'name': 'UAD Investor'})
agency_partner = env['res.partner'].create({'name': 'UAD Agency'})

# Global Settings are defaults for NEW projects only.
ICP.set_param('installment_management.unsettled_amount_destination', 'company')
ICP.set_param('installment_management.unsettled_agency_partner_id', False)
project = env['project.project'].create({
    'name': 'UAD Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 1, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
assert project.unsettled_amount_destination == 'company'
ok('new project copied the global Company destination')

ICP.set_param('installment_management.unsettled_amount_destination', 'agency')
ICP.set_param('installment_management.unsettled_agency_partner_id', agency_partner.id)
new_project = env['project.project'].create({
    'name': 'UAD New Agency Default', 'is_real_estate': True,
})
assert new_project.unsettled_amount_destination == 'agency'
assert new_project.unsettled_agency_partner_id == agency_partner
assert project.unsettled_amount_destination == 'company'
ok('changing global Settings affects new projects but does not rewrite existing projects')

# Main project business setup.
env['designation.commission.rule'].create({
    'designation_level_id': job.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {
        'payment_type_id': invest_pt.id,
        'rate_type': 'percent',
        'rate': 10.0,
    })],
})
project.write({'split_company_percent': 85.0, 'split_agency_percent': 5.0})
assert project.split_commission_percent == 10.0

tmpl = env['product.template'].create({
    'name': 'UAD Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})
tmpl_inch = env['product.template'].create({
    'name': 'UAD Incharge Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
    'incharge_type': 'percent', 'incharge_percent': 1.0,
})

# Company project -> SB remainder to company.
inv1 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': seller.id, 'sb_percent': 1.0,
})
inv1.action_confirm()
inv1.action_register_funding()
adj1 = env['investment.amount.split'].search([
    ('investment_record_id', '=', inv1.id), ('split_type', '=', 'sb_adjustment')
])
assert adj1.company_amount == 1000.0 and adj1.agency_amount == 0.0
assert adj1.unsettled_destination == 'company'
ok('Company project routes undistributed Special Bonus to Company')

# Agency project selection requires its own partner.
guarded = False
try:
    with env.cr.savepoint():
        project.write({
            'unsettled_amount_destination': 'agency',
            'unsettled_agency_partner_id': False,
        })
except ValidationError:
    guarded = True
env.invalidate_all()
assert guarded
ok('project cannot select Agency without an Unsettled Agency Partner')

project.write({
    'unsettled_amount_destination': 'agency',
    'unsettled_agency_partner_id': agency_partner.id,
})
inv2 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': seller.id, 'sb_percent': 1.0,
})
inv2.action_confirm()
inv2.action_register_funding()
adj2 = env['investment.amount.split'].search([
    ('investment_record_id', '=', inv2.id), ('split_type', '=', 'sb_adjustment')
])
assert adj2.agency_amount == 1000.0 and adj2.company_amount == 0.0
assert adj2.unsettled_destination == 'agency'
assert adj2.unsettled_agency_partner_id == agency_partner
ok('Agency project routes undistributed Special Bonus to its selected agency partner')

# Freeze test: confirm while Agency, change project afterward, then fund.
inv3 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl_inch.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': seller.id,
})
inv3.action_confirm()
assert inv3.unsettled_amount_destination == 'agency'
assert inv3.unsettled_agency_partner_id == agency_partner
project.write({
    'unsettled_amount_destination': 'company',
    'unsettled_agency_partner_id': False,
})
inv3.action_register_funding()
pool3 = inv3.unallocated_incharge_pool_ids
alloc3 = pool3.allocation_ids
assert pool3.state == 'allocated'
assert len(alloc3) == 1 and alloc3.recipient_type == 'agency'
assert alloc3.agency_partner_id == agency_partner and alloc3.state == 'posted'
ok('confirmed investment keeps the frozen Agency route after the project changes')

# New investment after project changed to Company uses Company.
inv4 = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl_inch.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 1,
    'referrer_employee_id': seller.id,
})
inv4.action_confirm()
inv4.action_register_funding()
alloc4 = inv4.unallocated_incharge_pool_ids.allocation_ids
assert len(alloc4) == 1 and alloc4.recipient_type == 'company'
assert alloc4.state == 'posted'
ok('new investment follows the project current Company route')

# Decimal Accuracy drives rate calculations/validation, not hard-coded 2dp.
dp = env['decimal.precision'].search([('name', '=', 'Commission Rate')], limit=1)
dp.digits = 4
precision_project = env['project.project'].create({
    'name': 'UAD Precision Project', 'is_real_estate': True,
    'split_company_percent': 82.1234,
    'split_agency_percent': 6.0,
    'incharge_type': 'percent',
    'incharge_percent': 1.0,
})
assert abs(precision_project.split_commission_percent - 10.8766) < 0.00001
ok('Commission remainder uses the configured 4-decimal Commission Rate precision')

env.cr.rollback()
print()
print('=== PROJECT UNSETTLED ROUTING TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
