# ADMINISTRATION ACCOUNT — new 6th bucket in the investment funding split
# (Company + Agency + Administration + Commission + In-charge + SB = 100) and
# a uniform Administration Deduction on commission payouts (installment AND
# investment), same mechanism as Company Commission Deduction. Runs on the
# scratch DB and rolls back at the end.
env = env  # noqa
from datetime import date

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

ICP = env['ir.config_parameter'].sudo()
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]

# ═══ Accounts auto-provisioned by hooks.py ═══
admin_payable_id = ICP.get_param('installment_management.administration_payable_account_id')
admin_retention_id = ICP.get_param('installment_management.administration_retention_income_account_id')
assert admin_payable_id and env['account.account'].browse(int(admin_payable_id)).exists(), \
    'Administration Payable account must be auto-provisioned'
assert admin_retention_id and env['account.account'].browse(int(admin_retention_id)).exists(), \
    'Administration Retention Income account must be auto-provisioned'
ok('Administration Payable + Retention Income accounts auto-provisioned')

admin_deduction_default = env['commission.record']._resolve_administration_deduction_percent()
assert admin_deduction_default == 0.0, 'system default Administration Deduction %% must be 0'
ok('system default Administration Deduction %% is 0 (no retroactive change)')

# ═══ Investment split: Company + Agency + Administration + Commission + In-charge + SB = 100 ═══
job_se = env['hr.job'].create({'name': 'AA Sales Exec'})
e_se = env['hr.employee'].create({'name': 'AA Seller', 'job_id': job_se.id, 'enable_commission': True})
partner = env['res.partner'].create({'name': 'AA Investor', 'company_type': 'person'})

project = env['project.project'].create({
    'name': 'AA Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
    'split_company_percent': 79.0,
    'split_agency_percent': 6.0,
    'split_administration_percent': 3.0,
    # split_commission_percent auto-computes to 100 - 79 - 6 - 3 = 12
})
project.invalidate_recordset()
assert abs(project.split_commission_percent - 12.0) < 0.01, \
    'Commission %% must auto-compute as 100 - Company - Agency - Administration (- In-charge - SB)'
ok('split_commission_percent auto-computes correctly with Administration in the equation')

Rule = env['designation.commission.rule']
Rule.create({'designation_level_id': job_se.id, 'project_id': project.id,
    'commission_line_ids': [
        (0, 0, {'payment_type_id': env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1).id,
                'rate_type': 'percent', 'rate': 12.0}),
    ]})

investment = env['investment.record'].create({
    'partner_id': partner.id,
    'project_id': project.id,
    'amount': 1000000.0,
    'duration_years': 3,
    'royalty_type': 'percent',
    'royalty_percentage': 12.0,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'referrer_employee_id': e_se.id,
})
investment.action_confirm()
investment.action_register_funding()

split = env['investment.amount.split'].search([
    ('investment_record_id', '=', investment.id), ('split_type', '=', 'initial'),
], limit=1)
assert split, 'initial amount split must be created at funding'
assert abs(split.administration_percent - 3.0) < 0.01
assert abs(split.administration_amount - 30000.0) < 0.01, \
    'Administration amount must be 3%% of 1,000,000 = 30,000'
total_check = (split.company_amount + split.agency_amount + split.administration_amount
               + split.commission_amount + split.incharge_amount + split.special_bonus_amount)
assert abs(total_check - investment.amount) < 0.01, \
    'all six buckets must sum to exactly the investment amount'
ok('Administration bucket recorded correctly on the amount split; six buckets sum to 100%%')

move = investment.receipt_move_id
admin_lines = move.line_ids.filtered(lambda l: l.account_id.id == int(admin_payable_id))
assert admin_lines, 'funding move must have a line crediting the Administration Payable account'
assert abs(sum(admin_lines.mapped('credit')) - 30000.0) < 0.01, \
    'Administration Payable credit must equal the Administration amount'
assert move.state == 'posted'
ok('funding move reclassifies the Administration amount into Administration Payable at posting time')

# ═══ Existing project WITHOUT Administration % configured: unaffected ═══
project2 = env['project.project'].create({
    'name': 'AA Project No Admin', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 3, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
    'split_company_percent': 82.0,
    'split_agency_percent': 6.0,
})
assert project2.split_administration_percent == 0.0
project2.invalidate_recordset()
assert abs(project2.split_commission_percent - 12.0) < 0.01, \
    'a project with no Administration %% configured must be completely unaffected (12%% as before)'
ok('project without Administration %% configured is completely unaffected (backward-compatible)')

# ═══ Commission-side: Administration Deduction (mirrors Company Commission Deduction) ═══
project.write({'administration_deduction_percent': 5.0})
commission = env['commission.record'].create({
    'employee_id': e_se.id,
    'project_id': project.id,
    'investment_record_id': investment.id,
    'commission_amount': 1000.0,
    'base_amount': 1000.0,
    'commission_rate': 12.0,
    'commission_type': 'hierarchy',
    'stream_type': 'invest_sale',
    'state': 'approved',
})
assert abs(commission.administration_deduction_percent - 5.0) < 0.01
assert abs(commission.administration_deduction_amount - 50.0) < 0.01, \
    'Administration deduction must be frozen at 5%% of 1000 = 50 at earn time'
assert abs(commission.net_amount - (1000.0 - commission.deduction_amount - 50.0)) < 0.01, \
    'net_amount must subtract BOTH Company deduction and Administration deduction'
ok('commission.record freezes Administration Deduction %%/amount at create time; net_amount subtracts both')

# A later config change never touches an already-earned commission (frozen).
project.write({'administration_deduction_percent': 20.0})
commission.invalidate_recordset()
assert abs(commission.administration_deduction_percent - 5.0) < 0.01, \
    'already-earned commission must stay frozen at 5%% even after the project config changes'
ok('already-earned commission stays frozen after a later Administration %% config change')

print('\n%d/%d scenarios passed' % (len(PASS), len(PASS)))
env.cr.rollback()
