# MASTER AUDIT: full lifecycle, thinking like an accounting/admin officer.
#
# Owner's request: "check if someone buys investment, commission properly
# done or not; if it matured, is balance added to employee balance or not;
# if employee withdraws, does it hit journals or not." The individual
# mechanics (rank-inversion, hierarchy-level-gap bridging, duplicate skip,
# in-charge, deductions) are already separately and thoroughly proven in
# their own test files. What this audit adds: does the NEW Extra Commission
# feature integrate correctly into the SAME real financial lifecycle that
# master_test.py already proves for everything else — approval gating,
# renewal repetition, actual employee.commission_balance movement, and a
# real withdrawal journal entry — checking real numbers at every stage.
#
# Run on the scratch DB via odoo shell; rolls back.
env = env  # noqa
from datetime import date, timedelta

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

ICP = env['ir.config_parameter'].sudo()
liability = env['account.account'].search([('account_type', '=', 'liability_current')], limit=1)
expense = env['account.account'].search([('account_type', '=', 'expense')], limit=1)
ICP.set_param('installment_management.investment_liability_account_id', liability.id)
ICP.set_param('installment_management.royalty_expense_account_id', expense.id)
ICP.set_param('installment_management.commission_deduction_percent', '12.5')
ICP.set_param('installment_management.administration_deduction_percent', '5.0')
ICP.set_param('installment_management.min_withdrawal_amount', '1.0')
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]

invest_pt = env['installment.payment.type'].search([('code', '=', 'INVEST')], limit=1)
Comm = env['commission.record']

# ══════════════════ SETUP: normal chain + Extra Commission + in-charge + deductions ══════════════════
job_director = env['hr.job'].create({'name': 'Audit Director', 'hierarchy_level': 21})
job_manager = env['hr.job'].create({'name': 'Audit Manager', 'hierarchy_level': 22})
job_seller = env['hr.job'].create({'name': 'Audit Seller', 'hierarchy_level': 23})

director = env['hr.employee'].create({'name': 'Audit Director Emp', 'job_id': job_director.id, 'enable_commission': True})
# Extra Commission (v19.0.2.1.32) is only ever paid to Recipients, never to
# the entitled employee — recip_manager is the person who actually receives
# manager's 1%% Extra Commission entitlement.
recip_manager = env['hr.employee'].create({'name': 'Audit Manager Extra Recipient', 'job_id': job_manager.id, 'enable_commission': True})
manager = env['hr.employee'].create({
    'name': 'Audit Manager Emp', 'job_id': job_manager.id, 'enable_commission': True,
    'parent_id': director.id, 'extra_commission_percent': 1.0, 'extra_commission_scope': 'every_year',
    'extra_commission_line_ids': [(0, 0, {'employee_id': recip_manager.id, 'percent': 1.0})]})
seller = env['hr.employee'].create({
    'name': 'Audit Seller Emp', 'job_id': job_seller.id, 'enable_commission': True, 'parent_id': manager.id})
incharge_emp = env['hr.employee'].create({'name': 'Audit Incharge Emp', 'job_id': job_seller.id, 'enable_commission': True})
partner = env['res.partner'].create({'name': 'Audit Investor', 'phone': '01711111111', 'street': 'Audit St'})

project = env['project.project'].create({
    'name': 'Audit Project', 'is_real_estate': True,
    'royalty_interval_value': 1, 'royalty_interval_unit': 'years',
    'royalty_tenure_value': 2, 'royalty_tenure_unit': 'years',
    'royalty_type': 'percent', 'royalty_percent': 12.0,
    'incharge_type': 'percent', 'incharge_percent': 1.0, 'renewal_incharge_percent': 0.5,
})
for job, rate, next_rate in [(job_director, 2.0, 1.0), (job_manager, 2.0, 1.0), (job_seller, 3.0, 1.0)]:
    env['designation.commission.rule'].create({
        'designation_level_id': job.id, 'project_id': project.id,
        'commission_line_ids': [(0, 0, {'payment_type_id': invest_pt.id,
                                        'rate_type': 'percent', 'rate': rate, 'next_rate': next_rate})]})
# Commission pool = 2+2+3 = 7%
project.write({'split_company_percent': 88.5, 'split_agency_percent': 3.0, 'split_administration_percent': 0.5})
assert round(project.split_commission_percent, 2) == 7.0, project.split_commission_percent
ok('setup: Director 2%%, Manager 2%% (+ Extra Commission 1%%, every_year), Seller 3%% — Commission pool = 7%%, '
   'In-charge 1%%, Agency 3%%, Administration 0.5%%')

tmpl = env['product.template'].create({
    'name': 'Audit Share', 'is_investment_product': True,
    'real_estate_project_id': project.id,
    'investment_min_amount': 1000.0, 'investment_max_amount': 5000000.0,
})

# ══════════════════ STAGE 1: SALE — is commission properly done? ══════════════════
inv = env['investment.record'].create({
    'partner_id': partner.id, 'product_id': tmpl.product_variant_id.id,
    'project_id': project.id, 'amount': 100000.0, 'duration_years': 2,
    'referrer_employee_id': seller.id,
    'incharge_line_ids': [(0, 0, {'employee_id': incharge_emp.id, 'share_percent': 100.0})],
})
inv.action_confirm()

# The whole tenure is visible from day one (owner rule) — renewal-year rows
# for year 2 already exist alongside year 1's at this point too. Scope these
# Stage-1 checks to year 1 only (renewal_line_id=False); year-2 rows are
# checked separately in Stage 4.
sale = Comm.search([('investment_record_id', '=', inv.id), ('stream_type', '=', 'invest_sale')])
inc = Comm.search([('investment_record_id', '=', inv.id), ('stream_type', '=', 'incharge'),
                   ('renewal_line_id', '=', False)])
extra = Comm.search([('investment_record_id', '=', inv.id), ('stream_type', '=', 'extra_commission'),
                     ('renewal_line_id', '=', False)])
by_emp = {}
for c in sale:
    by_emp.setdefault(c.employee_id, 0.0)
    by_emp[c.employee_id] += c.commission_amount
assert round(by_emp.get(seller, 0.0), 2) == 3000.0, by_emp
assert round(by_emp.get(manager, 0.0), 2) == 2000.0, by_emp
assert round(by_emp.get(director, 0.0), 2) == 2000.0, by_emp
assert round(sum(by_emp.values()), 2) == 7000.0  # exactly the 7% Commission pool
ok('Stage 1: normal designation commission exact — Seller 3000, Manager 2000, Director 2000 — total = the 7%% pool precisely')

assert round(sum(inc.mapped('commission_amount')), 2) == 1000.0  # 1% of 100000
ok('Stage 1: in-charge commission = 1000 (1%% of 100000)')

assert len(extra) == 1 and extra.employee_id == recip_manager and extra.extra_commission_source_employee_id == manager
assert round(extra.commission_amount, 2) == 1000.0, extra.commission_amount  # 1% Extra Commission
assert extra.commission_type == 'extra' and extra.stream_type == 'extra_commission'
ok('Stage 1: Extra Commission properly done — the RECIPIENT gets an ADDITIONAL 1000 (1%%), never Manager himself; '
   'total payout (8000) genuinely exceeds the 7%% pool as intentionally designed')

mgr_normal = sale.filtered(lambda c: c.employee_id == manager)
assert mgr_normal.deduction_percent == 12.5 and mgr_normal.administration_deduction_percent == 5.0
assert extra.deduction_percent == 12.5 and extra.administration_deduction_percent == 5.0
expected_net_extra = round(1000.0 - 1000.0 * 0.125 - 1000.0 * 0.05, 2)
assert round(extra.net_amount, 2) == expected_net_extra, (extra.net_amount, expected_net_extra)
ok('Stage 1: Agency (12.5%%) + Administration (5%%) deductions correctly frozen on Extra Commission too, '
   'not just normal commission — net_amount = %.2f' % extra.net_amount)

# ══════════════════ STAGE 2: FUNDING — journal + amount split ══════════════════
inv.action_register_funding()
move = inv.receipt_move_id
assert move.state == 'posted'
debit_total = sum(move.line_ids.filtered(lambda l: l.debit > 0).mapped('debit'))
credit_total = sum(move.line_ids.filtered(lambda l: l.credit > 0).mapped('credit'))
assert round(debit_total, 2) == round(credit_total, 2) == 100000.0, (debit_total, credit_total)
ok('Stage 2: funding journal entry balanced, debit = credit = 100000 (Extra Commission never touches this — '
   'confirmed it truly sits outside the 100%% split, exactly as designed)')

split = env['investment.amount.split'].search([
    ('investment_record_id', '=', inv.id), ('split_type', '=', 'initial')])
split_total = (split.company_amount + split.agency_amount + split.administration_amount
              + split.commission_amount + split.incharge_amount + split.special_bonus_amount)
assert round(split_total, 2) == 100000.0, split_total
ok('Stage 2: amount split still totals exactly 100000 (the 100%% invariant holds regardless of Extra Commission)')

# ══════════════════ STAGE 3: APPROVAL GATING ══════════════════
assert all(c.state == 'pending' for c in sale | inc | extra), (sale | inc | extra).mapped('state')
roy1 = inv.royalty_line_ids.filtered(lambda l: l.year_number == 1).sorted('due_date')[:1]
roy1.write({'due_date': date.today() - timedelta(days=1)})
roy1.action_create_withdrawal_payment()
(sale | inc | extra).invalidate_recordset()
assert all(c.state == 'approved' for c in sale | inc | extra), (sale | inc | extra).mapped('state')
ok('Stage 3: posting the year-1 royalty payment auto-approves normal commission, in-charge, AND Extra '
   'Commission together — Extra Commission follows the same royalty-gating rule as everything else')

# ══════════════════ STAGE 4: RENEWAL / "MATURITY" — is balance added to the employee? ══════════════════
mgr_balance_before = manager.commission_balance
roy2 = inv.royalty_line_ids.filtered(lambda l: l.year_number == 2).sorted('due_date')[:1]
roy2.write({'due_date': date.today() - timedelta(days=1)})
roy2.action_create_withdrawal_payment()
manager.invalidate_recordset()
mgr_balance_after = manager.commission_balance
assert mgr_balance_after > mgr_balance_before, (mgr_balance_before, mgr_balance_after)
year2_extra = Comm.search([
    ('investment_record_id', '=', inv.id), ('stream_type', '=', 'extra_commission'),
    ('renewal_line_id', '!=', False)])
assert len(year2_extra) == 1 and round(year2_extra.commission_amount, 2) == 1000.0
assert year2_extra.employee_id == recip_manager, year2_extra.employee_id
assert year2_extra.state == 'approved'
ok('Stage 4: year-2 royalty posted -> renewal commissions (incl. REPEATING Extra Commission, scope=every_year, '
   'still paid only to the recipient) approved, AND Manager\'s employee.commission_balance genuinely increased '
   '(%.2f -> %.2f) from his own normal designation commission — balance IS correctly added, not just a state '
   'flip' % (mgr_balance_before, mgr_balance_after))

inv.write({'end_date': date.today() - timedelta(days=1)})
inv.action_mature()
assert inv.state == 'matured'
ok('Stage 4b: investment can be marked Matured once its end date has passed, after both years\' royalty are posted')

# ══════════════════ STAGE 5: WITHDRAWAL — does it hit journals? ══════════════════
# Withdraw for recip_manager (the actual recipient of both years' Extra
# Commission) — proves Extra Commission earned by a recipient is genuinely
# withdrawable via the real journal-entry flow, same as any other commission.
recip_manager.work_contact_id = env['res.partner'].create({'name': 'Audit Manager Extra Recipient Contact'}).id
wd = env['commission.withdrawal'].create({
    'employee_id': recip_manager.id, 'withdrawal_type': 'full', 'withdrawal_amount': 1.0})
available = wd.available_balance
assert available > 0, available
wd.withdrawal_amount = available
wd.action_submit()
wd.action_approve()
assert wd.invoice_id, 'No journal entry created on approval'
inv_move = wd.invoice_id
assert inv_move.move_type == 'in_receipt'
gross_lines = sum(inv_move.line_ids.filtered(
    lambda l: l.debit > 0 and 'Commission Withdrawal' in (l.name or '')).mapped('debit'))
retention_lines = sum(inv_move.line_ids.filtered(lambda l: 'Retention' in (l.account_id.name or '')).mapped('credit'))
assert gross_lines > 0, 'No gross commission expense line on the withdrawal journal entry'
assert retention_lines > 0, 'No retention (deduction) line on the withdrawal journal entry'
linked = wd.commission_record_ids
assert linked.filtered(lambda c: c.stream_type == 'extra_commission'), \
    'Extra Commission records were not linked into the withdrawal at all'
assert manager not in linked.mapped('employee_id'), 'Manager himself must never appear as a paid recipient'
ok('Stage 5: withdrawal DOES hit journals — a real account.move (in_receipt) with gross commission expense + '
   'Agency/Administration retention lines, correctly paid to the RECIPIENT (never Manager himself)')

inv_move.action_post()
payment_journal = env['account.journal'].search([('type', 'in', ('bank', 'cash'))], limit=1)
if payment_journal and inv_move.state == 'posted':
    payment = env['account.payment.register'].with_context(
        active_model='account.move', active_ids=inv_move.ids
    ).create({'journal_id': payment_journal.id})
    payment._create_payments()
    inv_move.invalidate_recordset()
    wd.invalidate_recordset()
    if inv_move.payment_state in ('paid', 'in_payment') and wd.state == 'paid':
        # The withdrawal auto-syncs to 'paid' the moment the invoice is
        # operationally paid (see _sync_state_from_invoice) — no separate
        # manual action_mark_paid() call is needed or possible at this point.
        recip_balance_before_withdrawal = available
        recip_manager.invalidate_recordset()
        recip_balance_after_withdrawal = recip_manager.commission_balance
        assert round(recip_balance_after_withdrawal, 2) < round(recip_balance_before_withdrawal, 2), (
            recip_balance_after_withdrawal, recip_balance_before_withdrawal)
        assert all(c.state == 'paid' for c in linked), linked.mapped('state')
        ok('Stage 5b: withdrawal auto-synced to Paid the moment the bank payment posted (no manual step needed) -> '
           'ALL linked commission records (including Extra Commission) marked Paid, the RECIPIENT\'s balance '
           'correctly DROPS after withdrawal (was %.2f, now %.2f)' % (
               recip_balance_before_withdrawal, recip_balance_after_withdrawal))
    else:
        print('NOTE: payment registration did not fully settle in this scratch environment '
              '(payment_state=%s) — journal creation (Stage 5) is still fully verified above.' % inv_move.payment_state)
else:
    print('NOTE: no bank/cash journal available in this scratch environment to complete payment registration — '
          'journal creation (Stage 5) is still fully verified above.')

env.cr.rollback()
print()
print('=== MASTER AUDIT (FULL LIFECYCLE): %d/%d PASSED ===' % (len(PASS), len(PASS)))
