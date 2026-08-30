from odoo import fields

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

from odoo.addons.installment_management import hooks
hooks._setup_accounting_journals(env)

ICP = env['ir.config_parameter'].sudo()
liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
expense = env['account.account'].search([('account_type', '=', 'expense')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
ICP.set_param('installment_management.royalty_expense_account_id', expense.id)
ICP.set_param('installment_management.commission_deduction_percent', '12.5')
ICP.set_param('installment_management.administration_deduction_percent', '5.0')
ICP.set_param('installment_management.min_withdrawal_amount', '1.0')
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]

cash = env['account.journal'].search([('code', '=', 'CASH')], limit=1)
bank = env['account.journal'].search([('code', '=', 'DBBL')], limit=1)
bkash = env['account.journal'].search([('code', '=', 'BKASH')], limit=1)
assert cash and bank and bkash

# ══════ TEST 1: Cash is the DEFAULT journal on both sides ══════
wd_new = env['commission.withdrawal'].new({})
assert wd_new.payment_journal_id == cash, wd_new.payment_journal_id.name
ok('withdrawal defaults "Pay From" to the CASH journal (owner request)')

inv_new = env['investment.record'].new({})
assert inv_new.receipt_journal_id == cash, inv_new.receipt_journal_id.name
ok('investment defaults "Receipt Journal" to the CASH journal too (both sides consistent)')

# ══════ build a real approved withdrawal ══════
invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
job = env['hr.job'].create({'name': 'WP Seller', 'hierarchy_level': 23})
seller = env['hr.employee'].create({'name': 'WP Seller Emp', 'job_id': job.id, 'enable_commission': True})
seller.work_contact_id = env['res.partner'].create({'name': 'WP Seller Contact'}).id
partner = env['res.partner'].create({'name': 'WP Investor'})
project = env['project.project'].create({
    'name': 'WP Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
    'investment_upfront_commission': True,      # so commission approves at funding
})
env['designation.commission.rule'].create({
    'designation_level_id': job.id, 'project_id': project.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                    'rate_type': 'percent', 'rate': 3.0, 'next_rate': 1.0})]})
project.write({'split_company_percent': 96.5, 'split_agency_percent': 0.0,
               'split_administration_percent': 0.5})
tmpl = env['product.template'].create({
    'name': 'WP Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 9900000.0})
inv = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 500000.0, 'duration_years': 2,
    'referrer_employee_id': seller.id})
inv.action_confirm()
inv.action_register_funding()

wd = env['commission.withdrawal'].create({
    'employee_id': seller.id, 'withdrawal_type': 'full', 'withdrawal_amount': 1.0})
wd.withdrawal_amount = wd.available_balance
assert wd.withdrawal_amount > 0
wd.action_submit()
wd.action_approve()
assert wd.invoice_id, 'no bill created on approval'
print('   bill:', wd.invoice_id.name, '| state:', wd.invoice_id.state,
      '| payment_state:', wd.invoice_id.payment_state, '| residual:', wd.invoice_id.amount_residual)
ok('withdrawal approved: bill %s created and posted, still UNPAID (residual %.2f)'
   % (wd.invoice_id.name, wd.invoice_id.amount_residual))

# ══════ TEST 2: soft-warn popup when bank details missing ══════
wd.payment_journal_id = bank.id
warn = wd._get_payment_detail_warnings()
print('   warnings:', warn)
assert any('Account Number' in w for w in warn) and any('Branch' in w for w in warn)
assert not any('Transfer Method' in w for w in warn), 'method must stay OPTIONAL'
res = wd.action_mark_paid_ui()
assert isinstance(res, dict) and res.get('res_model') == 'commission.withdrawal.payment.wizard', res
assert wd.state == 'approved', wd.state
ok('bank journal with blank details -> soft-warn POPUP returned, nothing paid yet; Transfer Method correctly NOT warned (optional)')

# ══════ TEST 3: MFS journal switches the questions ══════
wd.payment_journal_id = bkash.id
warn = wd._get_payment_detail_warnings()
assert any('Transaction ID' in w for w in warn) and any('Receiver' in w for w in warn)
assert not any('Branch' in w for w in warn)
ok('MFS journal -> asks Transaction ID / Receiver Number instead of bank fields')

# ══════ TEST 4: wizard fills details, warning clears, ONE click pays it ══════
wiz = env['commission.withdrawal.payment.wizard'].with_context(
    default_withdrawal_id=wd.id).create({'withdrawal_id': wd.id})
wiz.payment_journal_id = bkash.id
wiz.payment_mfs_txn_id = 'BKH77Q2XZ1'
wiz.payment_mfs_receiver_number = '01798765432'
wiz.payment_reference = 'payout slip 9912'
wiz._compute_warning_text()
assert not (wiz.warning_text or '').strip(), wiz.warning_text
ok('typing the MFS details in the popup clears the warning live')

wiz.action_mark_paid()
wd.invalidate_recordset()
inv_move = wd.invoice_id
inv_move.invalidate_recordset(['payment_state', 'amount_residual'])
print('   after ONE click -> withdrawal state:', wd.state,
      '| bill payment_state:', inv_move.payment_state,
      '| residual:', inv_move.amount_residual)
assert wd.state == 'paid', wd.state
assert inv_move.payment_state in ('paid', 'in_payment'), inv_move.payment_state
assert abs(inv_move.amount_residual) < 0.01, inv_move.amount_residual
ok('ONE click on Mark as Paid: bill auto-settled to %s (residual 0.00) and withdrawal is PAID — no manual invoice payment step'
   % inv_move.payment_state)

# ══════ TEST 5: a real account.payment exists on the chosen journal ══════
payments = env['account.payment'].search([('partner_id', '=', seller.work_contact_id.id)])
print('   payments:', [(p.name, p.journal_id.name, p.amount) for p in payments])
assert payments, 'no account.payment created'
assert any(p.journal_id == bkash for p in payments), [p.journal_id.name for p in payments]
ok('a real account.payment was posted from the CHOSEN journal (%s) — accounting recognises it' % bkash.name)

# ══════ TEST 6: details written onto the accounting for traceability ══════
nar = inv_move.narration or ''
for needle in ['BKH77Q2XZ1', '01798765432', 'payout slip 9912', 'bKash']:
    assert needle in nar, (needle, nar[:400])
ok('TrxID + receiver + reference + wallet all written onto the bill narration (accounts officer can trace it)')

# ══════ TEST 7: commissions marked paid ══════
assert all(c.state == 'paid' for c in wd.commission_record_ids), wd.commission_record_ids.mapped('state')
seller.invalidate_recordset()
ok('all linked commission records flipped to Paid; seller balance now %.2f' % seller.commission_balance)

# ══════ TEST 8: complete details skip the popup entirely ══════
wd2 = env['commission.withdrawal'].new({
    'employee_id': seller.id, 'withdrawal_type': 'partial', 'withdrawal_amount': 1.0,
    'payment_journal_id': cash.id})
assert wd2._get_payment_detail_warnings() == [], wd2._get_payment_detail_warnings()
ok('a CASH journal needs no bank/MFS paperwork -> no warning, no popup (straight through)')

print()
print('=== WITHDRAWAL PAYMENT / JOURNAL / AUTO-PAY: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
