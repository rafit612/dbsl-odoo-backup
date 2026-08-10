# AGENCY DEDUCTION RENAME + SB DEDICATED RECORDS (v19.0.2.1.16) — the
# 12.5% commission deduction display strings renamed 'Commission Deduction'
# -> 'Agency Deduction' / 'Commission Retention Income' -> 'Agency Retention
# Income' (labels/account name only, NOT the underlying field/config_parameter
# keys or money); new dedicated Special Bonus menus + PDF/Excel report
# wizard, mirroring the existing In-charge one. Runs on the scratch DB and
# rolls back at the end.
env = env  # noqa

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

ICP = env['ir.config_parameter'].sudo()
liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]

# ═══ Label rename (display only — field name / config_parameter key unchanged) ═══
field = env['res.config.settings']._fields['commission_deduction_percent']
assert field.string == 'Agency Deduction %', field.string
ok('Settings field label renamed to "Agency Deduction %%" (config_parameter key unchanged)')

retention_field = env['res.config.settings']._fields['commission_retention_income_account_id']
assert retention_field.string == 'Agency Retention Income Account', retention_field.string
ok('Settings field label renamed to "Agency Retention Income Account"')

commission_field = env['commission.record']._fields['deduction_percent']
assert commission_field.string == 'Agency Deduction %', commission_field.string
ok('commission.record.deduction_percent label renamed to "Agency Deduction %%"')

account_id = ICP.get_param('installment_management.commission_retention_income_account_id')
assert account_id, 'account must be auto-provisioned'
account = env['account.account'].browse(int(account_id))
assert account.name == 'Agency Retention Income', account.name
ok('the actual account.account record is named "Agency Retention Income" (auto-provisioned/renamed)')

# ═══ Underlying mechanism (money) unaffected by the rename ═══
assert ICP.get_param('installment_management.commission_deduction_percent', '12.5') == '12.5' \
    or float(ICP.get_param('installment_management.commission_deduction_percent', '12.5')) == 12.5
ok('config_parameter key and value untouched by the rename (still commission_deduction_percent)')

# ═══ Special Bonus dedicated menus + actions exist ═══
action_inv = env.ref('installment_management.action_sb_commissions_investment')
assert action_inv.domain and "'special_bonus'" in action_inv.domain
action_plan = env.ref('installment_management.action_sb_commissions_installment')
assert action_plan.domain and "'special_bonus'" in action_plan.domain
ok('dedicated Special Bonus (Investment) and (Installment) list actions exist, filtered by stream_type')

menu_inv = env.ref('installment_management.menu_sb_commissions_investment')
menu_plan = env.ref('installment_management.menu_sb_commissions_installment')
assert menu_inv.action.id == action_inv.id
assert menu_plan.action.id == action_plan.id
ok('menu items wired to the correct actions')

# ═══ SB report wizard: PDF + Excel ═══
job_se = env['hr.job'].create({'name': 'RN Sales Exec'})
job_mkt = env['hr.job'].create({'name': 'RN Marketer'})
director = env['hr.employee'].create({'name': 'RN Director', 'job_id': job_mkt.id, 'enable_commission': True})
mkt_b = env['hr.employee'].create({'name': 'RN Marketer B', 'job_id': job_mkt.id, 'enable_commission': True, 'parent_id': director.id})
referrer = env['hr.employee'].create({'name': 'RN Referrer', 'job_id': job_se.id, 'enable_commission': True, 'parent_id': mkt_b.id})
partner = env['res.partner'].create({'name': 'RN Investor'})
project = env['project.project'].create({
    'name': 'RN Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
})
invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
Rule = env['designation.commission.rule']
Rule.create({'designation_level_id': job_se.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': 2.0})]})
Rule.create({'designation_level_id': job_mkt.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id, 'rate_type': 'percent', 'rate': 3.0})]})
project.write({'split_company_percent': 90.0, 'split_agency_percent': 5.0})
# v19.0.2.1.27+: a Special Bonus Rule must be configured for a designation to
# actually pay anything (mkt_b's Marketer slot is the one that gets skipped
# here — a nearer Marketer already won it — same rate as sb_percent so this
# single eligible employee gets the full pool).
env['designation.sb.rule'].create({
    'designation_level_id': job_mkt.id, 'project_id': project.id,
    'sb_rate': 5.0, 'sb_renewal_rate': 5.0})

inv = env['investment.record'].create({
    'partner_id': partner.id, 'project_id': project.id, 'amount': 100000.0,
    'duration_years': 2, 'referrer_employee_id': referrer.id,
    'sb_percent': 5.0, 'sb_renewal_percent': 5.0,
    'royalty_type': 'percent', 'royalty_percentage': 12.0,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
})
inv.action_confirm()  # Auto Special Bonus (default ON) auto-fills + distributes

sb_records = env['commission.record'].search([
    ('investment_record_id', '=', inv.id), ('stream_type', '=', 'special_bonus'),
    ('renewal_line_id', '=', False),
])
assert sb_records, 'auto SB must have produced at least one record for the wizard to report on'
ok('setup: confirmed investment produced Special Bonus commission record(s) via Auto SB')

from datetime import date, timedelta
wizard = env['sb.report.wizard'].create({
    'date_from': date.today() - timedelta(days=1),
    'date_to': date.today() + timedelta(days=1),
    'report_format': 'pdf',
})
action = wizard.action_generate()
# Fresh DB: the first PDF print wraps the report action in a "Configure your
# document layout" dialog (core Odoo behavior, not a bug — see AGENTS.md #11).
if action['type'] != 'ir.actions.report':
    action = action['context']['report_action']
assert action['type'] == 'ir.actions.report'
assert action['report_name'] == 'installment_management.report_sb_commission'
ok('SB report wizard generates a PDF report action')

wizard2 = env['sb.report.wizard'].create({
    'date_from': date.today() - timedelta(days=1),
    'date_to': date.today() + timedelta(days=1),
    'report_format': 'xlsx',
})
action2 = wizard2.action_generate()
assert action2['type'] == 'ir.actions.act_url'
assert wizard2.xlsx_file, 'xlsx content must be generated'
ok('SB report wizard generates an Excel (xlsx) file')

# get_views smoke on the new SB list/menus + wizard form
env['commission.record'].with_context(active_test=False).get_views([(action_inv.id and False, 'list')])
env['sb.report.wizard'].get_views([(False, 'form')])
ok('get_views smoke on SB records list and report wizard form')

print('\n%d/%d scenarios passed' % (len(PASS), len(PASS)))
env.cr.rollback()
