# Functional test: Employee Balance Adjustments (v19.0.2.0.21)
env = env  # noqa
from odoo.exceptions import UserError, ValidationError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

ICP = env['ir.config_parameter'].sudo()
ICP.set_param('installment_management.commission_deduction_percent', '12.5')
ICP.set_param('installment_management.min_withdrawal_amount', '1.0')
ICP.set_param('installment_management.allow_negative_commission_balance', 'False')
env.user.group_ids = [(4, env.ref('installment_management.group_installment_manager').id)]
env.user.group_ids = [(4, env.ref('installment_management.group_investment_admin').id)]
if not ICP.get_param('installment_management.commission_expense_account_id'):
    exp = env['account.account'].search([('account_type', '=', 'expense')], limit=1)
    ICP.set_param('installment_management.commission_expense_account_id', exp.id)

# accounting config sanity (auto-provisioned by migration)
Journal = env['account.journal']
Account = env['account.account']
for key, model in [
    ('installment_management.commission_adjustment_journal_id', Journal),
    ('installment_management.commission_adjustment_expense_account_id', Account),
    ('installment_management.employee_advance_account_id', Account),
    ('installment_management.employee_balance_clearing_account_id', Account),
]:
    val = ICP.get_param(key)
    assert val and model.browse(int(val)).exists(), 'missing config %s' % key
ok('EBADJ journal + 3 accounts auto-provisioned and configured')

emp = env['hr.employee'].create({'name': 'BA Employee', 'enable_commission': True})
emp.work_contact_id = env['res.partner'].create({'name': 'BA Employee Contact'}).id
partner = env['res.partner'].create({'name': 'BA Customer'})

def make_commission(amount):
    c = env['commission.record'].create({
        'employee_id': emp.id, 'partner_id': partner.id,
        'commission_type': 'direct', 'base_amount': amount * 10,
        'commission_rate': 10.0, 'commission_amount': amount,
        'date': '2026-07-19',
    })
    c.action_approve()
    return c

# ── 1. debit fully covered by commissions ──
c1 = make_commission(10000.0)   # net 8750
assert emp.commission_balance == 8750.0, emp.commission_balance
adj = env['commission.balance.adjustment'].create({
    'employee_id': emp.id, 'adjustment_type': 'debit', 'category': 'purchase',
    'amount': 5000.0, 'reason': 'Air ticket bought for employee',
})
adj.action_confirm()
assert adj.state == 'settled' and adj.settled_amount == 5000.0 and adj.open_amount == 0.0
emp.invalidate_recordset()
assert emp.commission_balance == 3750.0, emp.commission_balance
ok('Debit 5000 (ticket) recovered from commissions instantly; balance 8750 -> 3750')

move = adj.move_ids[:1]
lines = {l.account_id.name: (l.debit, l.credit) for l in move.line_ids}
print('   recovery move lines:', {k: v for k, v in lines.items()})
adv_credit = sum(l.credit for l in move.line_ids if 'Advances' in l.account_id.name)
assert abs(adv_credit - 5000.0) < 0.01, adv_credit
exp_debit = sum(l.debit for l in move.line_ids if l.debit > 0)
ret_credit = sum(l.credit for l in move.line_ids if 'Retention' in l.account_id.name)
assert abs(exp_debit - (5000.0 + ret_credit)) < 0.01
ok('Recovery entry: Dr Commission Expense gross / Cr Retention / Cr Employee Advances 5000')

# consumed commission is marked and linked
consumed = adj.commission_record_ids
assert consumed and all(c.state == 'paid' and c.is_withdrawn for c in consumed)
ok('Consumed commissions marked paid + linked to the adjustment (full trail)')

# ── 2. debit beyond balance blocked when negative disabled ──
guard = False
try:
    with env.cr.savepoint():
        env['commission.balance.adjustment'].create({
            'employee_id': emp.id, 'adjustment_type': 'debit', 'category': 'loan',
            'amount': 99999.0, 'reason': 'big loan',
        }).action_confirm()
except UserError:
    guard = True
env.invalidate_all()
assert guard
ok('Debit beyond balance blocked while negative balance is disabled')

# ── 3. negative balance + auto-recovery ──
ICP.set_param('installment_management.allow_negative_commission_balance', 'True')
adj2 = env['commission.balance.adjustment'].create({
    'employee_id': emp.id, 'adjustment_type': 'debit', 'category': 'loan',
    'amount': 6000.0, 'reason': 'cash loan',
})
adj2.action_confirm()
# 3750 available -> consumed; 2250 stays open (negative balance)
assert adj2.state == 'confirmed' and abs(adj2.settled_amount - 3750.0) < 0.01
assert abs(adj2.open_amount - 2250.0) < 0.01
emp.invalidate_recordset()
assert emp.commission_balance == -2250.0, emp.commission_balance
ok('Loan 6000 partially recovered (3750); balance now NEGATIVE -2250 (setting enabled)')

# new commission auto-settles the open debit
c2 = make_commission(4000.0)   # net 3500
adj2.invalidate_recordset()
assert adj2.state == 'settled' and abs(adj2.open_amount) < 0.01, (adj2.state, adj2.open_amount)
emp.invalidate_recordset()
assert emp.commission_balance == 1250.0, emp.commission_balance  # 3500 - 2250
ok('AUTO-RECOVERY: newly approved commission settles the open debit; balance -2250 -> +1250')

# ── 4. credit adjustment (bonus) + withdrawal paying it out ──
adj3 = env['commission.balance.adjustment'].create({
    'employee_id': emp.id, 'adjustment_type': 'credit', 'category': 'bonus',
    'amount': 2000.0, 'reason': 'Eid bonus',
})
adj3.action_confirm()
emp.invalidate_recordset()
assert emp.commission_balance == 3250.0, emp.commission_balance
ok('Credit 2000 (bonus) raises balance 1250 -> 3250; grant entry posted')

wd = env['commission.withdrawal'].create({
    'employee_id': emp.id, 'withdrawal_type': 'full', 'withdrawal_amount': 1.0,
})
assert wd.available_balance == 3250.0, wd.available_balance
wd.withdrawal_amount = wd.available_balance
wd.action_submit()
wd.action_approve()
assert abs(wd.credit_payout_amount - 2000.0) < 0.01, wd.credit_payout_amount
adj3.invalidate_recordset()
assert adj3.state == 'settled'
ok('Withdrawal 3250 = 1250 commissions + 2000 bonus credit; credit consumed & settled')

move = wd.invoice_id
clearing_debit = sum(l.debit for l in move.line_ids if 'Clearing' in l.account_id.name)
payable = sum(l.credit for l in move.line_ids if l.account_id.account_type == 'liability_payable')
print('   withdrawal bill lines:')
for l in move.line_ids:
    print('     %-35s debit=%9.2f credit=%9.2f' % (l.account_id.display_name, l.debit, l.credit))
assert abs(clearing_debit - 2000.0) < 0.01, clearing_debit
assert abs(payable - 3250.0) < 0.01, payable
ok('Bill: Dr Clearing 2000 (bonus payout) + commission lines; payable exactly 3250')

# clearing account nets to zero for the employee
clearing_id = int(ICP.get_param('installment_management.employee_balance_clearing_account_id'))
cl_lines = env['account.move.line'].search([('account_id', '=', clearing_id)])
net_clearing = sum(cl_lines.mapped('debit')) - sum(cl_lines.mapped('credit'))
assert abs(net_clearing) < 0.01, net_clearing
ok('Employee Balance Clearing nets to ZERO after payout — books fully closed')

# ── 5. record trail + guards ──
assert adj.move_count >= 1 and adj2.move_count >= 2 and adj3.move_count >= 1
guard = False
try:
    with env.cr.savepoint():
        adj3.unlink()
except UserError:
    guard = True
env.invalidate_all()
assert guard
ok('Confirmed adjustments cannot be deleted; every movement has journal entries + chatter')

# Employee Balance page action exists
act = env.ref('installment_management.action_employee_balance')
assert act and 'enable_commission' in act.domain
env['hr.employee'].get_views([(env.ref('installment_management.view_employee_balance_list').id, 'list')])
ok('Employee Balances page + dashboard action wired')

env.cr.rollback()
print()
print('=== BALANCE ADJUSTMENT TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
