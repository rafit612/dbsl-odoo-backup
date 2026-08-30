# Functional test: Commission Balance Split (v19.0.2.1.33).
#
# Owner's request: split each employee's pooled commission balance into 4
# independently-tracked categories (Direct/Normal designation commission,
# In-charge, Special Bonus, Extra Commission), each withdrawable on its own
# admin-configurable cadence (Anytime/Daily/Weekly/Monthly/Custom-N-days).
# A global toggle (installment_management.use_combined_commission_balance,
# default True) controls whether this is active at all — when True (the
# default, zero-migration), everything behaves byte-identical to before this
# feature existed: one pooled balance, one withdrawal, no cadence gate.
#
# Also verifies the pre-existing Loan/Advance feature
# (commission.balance.adjustment, category='loan') is untouched — it stays
# category-agnostic even when split mode is on, per the owner's explicit
# scoping decision — and that its new printable receipt report renders.
#
# Run on the scratch DB via odoo shell; rolls back.
env = env  # noqa
from odoo.exceptions import UserError
from dateutil.relativedelta import relativedelta

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

ICP = env['ir.config_parameter'].sudo()
ICP.set_param('installment_management.commission_deduction_percent', '0')
ICP.set_param('installment_management.administration_deduction_percent', '0')
ICP.set_param('installment_management.min_withdrawal_amount', '1.0')
ICP.set_param('installment_management.allow_negative_commission_balance', 'False')
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]
if not ICP.get_param('installment_management.commission_expense_account_id'):
    exp = env['account.account'].search([('account_type', '=', 'expense')], limit=1)
    ICP.set_param('installment_management.commission_expense_account_id', exp.id)

Comm = env['commission.record']
Withdrawal = env['commission.withdrawal']
Adjustment = env['commission.balance.adjustment']
partner = env['res.partner'].create({'name': 'CBS Customer'})


def make_commission(employee, amount, stream_type):
    c = Comm.create({
        'employee_id': employee.id, 'partner_id': partner.id,
        'commission_type': 'direct', 'stream_type': stream_type,
        'base_amount': amount * 10, 'commission_rate': 10.0,
        'commission_amount': amount, 'date': '2026-07-19',
    })
    c.action_approve()
    return c


def make_employee(name):
    emp = env['hr.employee'].create({'name': name, 'enable_commission': True})
    emp.work_contact_id = env['res.partner'].create({'name': name + ' Contact'}).id
    return emp


# ══════════════════ 1. Combined mode is the default — byte-identical to before this feature ══════════════════
assert ICP.get_param('installment_management.use_combined_commission_balance', 'True') == 'True', \
    'use_combined_commission_balance must default to True (unset ICP)'
emp1 = make_employee('CBS Employee Combined')
make_commission(emp1, 1000.0, 'legacy')
make_commission(emp1, 500.0, 'incharge')
make_commission(emp1, 300.0, 'special_bonus')
make_commission(emp1, 200.0, 'extra_commission')
emp1.invalidate_recordset()
assert emp1.commission_balance == 2000.0, emp1.commission_balance
assert emp1.use_combined_commission_balance is True
# Per-category fields are always computed (cheap), regardless of the toggle —
# they must still sum back to the grand total.
assert round(emp1.commission_balance_direct + emp1.commission_balance_incharge
             + emp1.commission_balance_special_bonus + emp1.commission_balance_extra_commission, 2) == 2000.0
ok('combined mode (default): balance pools every stream type (2000 total); per-category fields still sum to it exactly')

wd1 = Withdrawal.create({'employee_id': emp1.id, 'withdrawal_type': 'full', 'withdrawal_amount': 2000.0})
assert wd1.balance_category is False
wd1.action_submit()  # must NOT raise — no cadence gate in combined mode
wd1.action_approve()
assert wd1.state == 'approved'
linked_streams = set(wd1.commission_record_ids.mapped('stream_type'))
assert linked_streams == {'legacy', 'incharge', 'special_bonus', 'extra_commission'}, linked_streams
ok('combined-mode withdrawal pulls from ALL stream types with no cadence restriction, exactly as before this feature')

# ══════════════════ 2. Split mode: 4-category sum invariant, including adjustments ══════════════════
ICP.set_param('installment_management.use_combined_commission_balance', 'False')
emp2 = make_employee('CBS Employee Split')
make_commission(emp2, 1000.0, 'booking')       # direct bucket
make_commission(emp2, 400.0, 'incharge')
make_commission(emp2, 300.0, 'special_bonus')
make_commission(emp2, 200.0, 'extra_commission')
Adjustment.create({
    'employee_id': emp2.id, 'adjustment_type': 'credit', 'category': 'bonus',
    'amount': 150.0, 'reason': 'test credit',
}).action_confirm()
emp2.invalidate_recordset()
assert emp2.use_combined_commission_balance is False
total = emp2.commission_balance
by_cat = (emp2.commission_balance_direct + emp2.commission_balance_incharge
          + emp2.commission_balance_special_bonus + emp2.commission_balance_extra_commission)
assert round(by_cat, 2) == round(total, 2), (by_cat, total)
assert round(emp2.commission_balance_direct, 2) == 1150.0, emp2.commission_balance_direct  # 1000 + 150 credit
assert round(emp2.commission_balance_incharge, 2) == 400.0
assert round(emp2.commission_balance_special_bonus, 2) == 300.0
assert round(emp2.commission_balance_extra_commission, 2) == 200.0
ok('split mode: 4 category balances (1150 direct incl. open credit adjustment, 400 incharge, 300 SB, 200 extra) '
   'sum back to the grand total exactly (2050)')

# balance_category is now required on new withdrawals
raised = False
try:
    with env.cr.savepoint():
        Withdrawal.create({'employee_id': emp2.id, 'withdrawal_type': 'partial', 'withdrawal_amount': 10.0})
except Exception:
    raised = True
assert raised
ok('split mode: creating a withdrawal without balance_category is rejected')

# ══════════════════ 3. Cadence blocks a same-category repeat; a different category is unaffected ══════════════════
ICP.set_param('installment_management.balance_cadence_incharge', 'monthly')
emp3 = make_employee('CBS Employee Cadence')
make_commission(emp3, 300.0, 'incharge')
make_commission(emp3, 300.0, 'incharge')
make_commission(emp3, 500.0, 'legacy')

wd_inc1 = Withdrawal.create({
    'employee_id': emp3.id, 'balance_category': 'incharge',
    'withdrawal_type': 'partial', 'withdrawal_amount': 300.0,
})
wd_inc1.action_submit()
wd_inc1.action_approve()
if not wd_inc1.invoice_id:
    wd_inc1.action_create_invoice()
wd_inc1.invoice_id.action_post()
wd_inc1.commission_record_ids.action_mark_paid()
wd_inc1.payment_date = '2026-07-19'
wd_inc1.state = 'paid'

wd_inc2 = Withdrawal.create({
    'employee_id': emp3.id, 'balance_category': 'incharge',
    'withdrawal_type': 'partial', 'withdrawal_amount': 300.0,
})
blocked = False
try:
    with env.cr.savepoint():
        wd_inc2.action_submit()
except UserError as e:
    blocked = True
    assert 'In-charge' in str(e) and '2026-08-19' in str(e), str(e)
assert blocked
ok('monthly cadence blocks a second In-charge withdrawal within the same month, error names the exact next eligible date')

wd_direct = Withdrawal.create({
    'employee_id': emp3.id, 'balance_category': 'direct',
    'withdrawal_type': 'partial', 'withdrawal_amount': 500.0,
})
wd_direct.action_submit()  # anytime cadence (default) — must NOT raise
wd_direct.action_approve()
ok('a DIFFERENT category (direct, cadence=anytime) is completely unaffected by In-charge being in cooldown')

# ══════════════════ 4. Custom-days boundary ══════════════════
ICP.set_param('installment_management.balance_cadence_special_bonus', 'custom')
ICP.set_param('installment_management.balance_cadence_special_bonus_custom_days', '7')
emp4 = make_employee('CBS Employee CustomDays')
make_commission(emp4, 100.0, 'special_bonus')
make_commission(emp4, 100.0, 'special_bonus')

wd_sb1 = Withdrawal.create({
    'employee_id': emp4.id, 'balance_category': 'special_bonus',
    'withdrawal_type': 'partial', 'withdrawal_amount': 100.0,
})
wd_sb1.action_submit()
wd_sb1.action_approve()
if not wd_sb1.invoice_id:
    wd_sb1.action_create_invoice()
wd_sb1.invoice_id.action_post()
wd_sb1.commission_record_ids.action_mark_paid()
wd_sb1.state = 'paid'

from odoo import fields as _f
today_date = _f.Date.context_today(env['commission.withdrawal'])

wd_sb1.payment_date = today_date - relativedelta(days=6)
wd_sb2 = Withdrawal.create({
    'employee_id': emp4.id, 'balance_category': 'special_bonus',
    'withdrawal_type': 'partial', 'withdrawal_amount': 100.0,
})
blocked = False
try:
    with env.cr.savepoint():
        wd_sb2.action_submit()
except UserError:
    blocked = True
assert blocked
ok('custom cadence (7 days): day 6 since last paid is still blocked')

wd_sb1.payment_date = today_date - relativedelta(days=7)
wd_sb2.action_submit()  # exactly day 7 -> eligible, must NOT raise
wd_sb2.action_approve()
ok('custom cadence (7 days): day 7 since last paid is eligible — boundary is inclusive')

# ══════════════════ 5. Loan/Advance settlement stays category-agnostic even in split mode ══════════════════
emp5 = make_employee('CBS Employee Loan')
make_commission(emp5, 800.0, 'special_bonus')  # ONLY a special_bonus balance, no direct balance at all
emp5.invalidate_recordset()
assert emp5.commission_balance_direct == 0.0
assert emp5.commission_balance_special_bonus == 800.0
loan = Adjustment.create({
    'employee_id': emp5.id, 'adjustment_type': 'debit', 'category': 'loan',
    'amount': 500.0, 'reason': 'cash advance',
})
loan.action_confirm()
assert loan.state == 'settled' and round(loan.settled_amount, 2) == 500.0, (loan.state, loan.settled_amount)
consumed_streams = set(loan.commission_record_ids.mapped('stream_type'))
assert consumed_streams == {'special_bonus'}, consumed_streams
ok('loan/advance recovery draws from whatever commission is available (special_bonus here) regardless of the '
   '4-way split — proves the pre-existing Loan/Advance feature was correctly left category-agnostic')

# ══════════════════ 6. Loan/Advance receipt report renders ══════════════════
report_action = 'installment_management.action_report_commission_balance_adjustment'
html, _report_type = env['ir.actions.report']._render_qweb_html(report_action, [loan.id])
assert html and len(html) > 100
ok('Loan/Advance Balance Adjustment Voucher report renders non-empty HTML without error')

# ══════════════════ 7. Withdrawn-by-category correctness ══════════════════
emp3.invalidate_recordset()
grand_withdrawn_direct_check = sum(
    Withdrawal.search([('employee_id', '=', emp3.id), ('state', '=', 'paid')]).mapped('withdrawal_amount'))
assert round(emp3.total_commission_withdrawn, 2) == round(grand_withdrawn_direct_check, 2), (
    emp3.total_commission_withdrawn, grand_withdrawn_direct_check)
incharge_only = env['commission.record']._read_balance_totals(
    [emp3.id], stream_types=('incharge',), include_adjustments=False)
assert round(incharge_only[emp3.id]['withdrawn'], 2) == 300.0, incharge_only[emp3.id]['withdrawn']
ok('grand-total withdrawn stays correct (%.2f); a per-category query isolates only the In-charge portion '
   '(300.0) of it' % emp3.total_commission_withdrawn)

env.cr.rollback()
print()
print('=== COMMISSION BALANCE SPLIT TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
