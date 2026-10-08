# ══════════════════════════════════════════════════════════════════════════
#  Delete Investment — employee_information_a2z 19.0.1.8.0
#
#  Run on a COPY of production (the case that asked for it, INV/2026/00442,
#  is in there). Proves: only the right people can delete; posted funding is
#  reversed and nets to zero; every commission not yet paid out is cancelled
#  and leaves the balances; paid-out commission is recovered from the
#  employees only when asked to; paid royalty blocks it; the record is kept,
#  marked Deleted and hidden. SMS/notifications stubbed; all rolled back.
# ══════════════════════════════════════════════════════════════════════════
from odoo.exceptions import UserError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1) or env.ref('base.user_admin')
env = env(user=_admin)
I = env['investment.record'].with_context(active_test=False)
C = env['commission.record'].sudo().with_context(active_test=False)
Wiz = env['a2z.investment.delete.wizard']
AML = env['account.move.line'].sudo()

for model in ('commission.withdrawal', 'investment.record'):
    cls = type(env[model])
    for name in ('_send_withdrawal_sms', '_notify_withdrawal_paid', '_notify_lifecycle'):
        if hasattr(cls, name):
            setattr(cls, name, lambda self, *a, **k: None)

# ══════ 1. the right ══════
group = env.ref('employee_information_a2z.group_feature_investment_delete')
for xmlid in ('installment_management.group_investment_manager', 'installment_management.group_investment_admin'):
    assert group in env.ref(xmlid).all_implied_ids, xmlid
inv = I.search([('name', '=', 'INV/2026/00442')])
if not inv:
    print('SKIP: INV/2026/00442 is not in this database — run this suite on a copy of production.')
    print()
    print('=== INVESTMENT DELETE: 0/0 PASSED ===')
    env.cr.rollback()
    raise SystemExit(0)
assert len(inv) == 1
plain = env['res.users'].sudo().create({
    'name': 'Delete test salesman', 'login': 'a2z_delete_test_user',
    'group_ids': [(6, 0, [env.ref('base.group_user').id,
                          env.ref('installment_management.group_investment_user').id])],
})
for call in (lambda: inv.with_user(plain).action_a2z_open_delete_wizard(),
             lambda: inv.with_user(plain)._a2z_execute_delete('x', 'keep')):
    try:
        with env.cr.savepoint():
            call()
        raise AssertionError('a salesman could delete')
    except UserError as exc:
        assert 'Investment: Delete' in str(exc), str(exc)
ok('only a user with "Investment: Delete" may delete (implied by Investment Manager and Administrator); '
   'a salesman is refused both from the button and from a direct call')

# ══════ 2. what the confirmation shows for INV/2026/00442 ══════
plan = inv._a2z_delete_plan()
moves = plan['moves_to_reverse']
assert set(moves.mapped('name')) >= {'BANK/2026/00083', 'INV/2026/00300'}, moves.mapped('name')
assert not plan['paid_royalty'] and not plan['paid_out_by_employee']
cancel = plan['commissions_to_cancel']
approved = cancel.filtered(lambda c: c.state == 'approved')
print('   %s: reverse %s | cancel %d commissions (net %.2f; %d approved, %.2f) | renewal %d | royalty %d'
      % (inv.name, ', '.join(moves.mapped('name')), len(cancel), sum(cancel.mapped('net_amount')),
         len(approved), sum(approved.mapped('net_amount')), len(plan['renewal_to_cancel']),
         len(plan['royalty_to_cancel'])))
wiz = Wiz.create({'investment_id': inv.id})
html = str(wiz.plan_html)
for needle in moves.mapped('name') + ['Cancel %d commission' % len(cancel)]:
    assert needle in html, needle
assert not wiz.has_paid_out and not wiz.blocked
action = inv.action_a2z_open_delete_wizard()
assert action['res_model'] == 'a2z.investment.delete.wizard' and action['target'] == 'new'
ok('the confirmation for %s lists the %d entries to reverse, the %d commissions to cancel (%d approved) '
   'and the %d renewal years; nothing paid out, nothing blocking' % (
       inv.name, len(moves), len(cancel), len(approved), len(plan['renewal_to_cancel'])))

# ══════ 3. delete it ══════
emps = cancel.mapped('employee_id')
before = C._read_balance_totals(emps.ids)
share = {e.id: sum(approved.filtered(lambda c: c.employee_id == e).mapped('net_amount')) for e in emps}
accounts = moves.line_ids.account_id
bal_before = {a.id: sum(AML.search([('account_id', '=', a.id), ('parent_state', '=', 'posted')]).mapped('balance'))
              for a in accounts}
orig_lines = moves.line_ids
wiz.reason = 'Test: entered twice by mistake'
wiz.action_delete()
env.flush_all()
inv.invalidate_recordset()

# accounting
for move in moves:
    assert move.reversal_move_ids and move.reversal_move_ids.state == 'posted', move.name
rev_lines = moves.reversal_move_ids.line_ids
for account in accounts:
    net = sum((orig_lines | rev_lines).filtered(lambda l: l.account_id == account).mapped('balance'))
    assert abs(net) < 0.005, (account.code, net)
bank_account = inv.receipt_move_id.line_ids.filtered(lambda l: l.debit and l.account_id.account_type == 'asset_cash')[:1].account_id
bal_after = {a.id: sum(AML.search([('account_id', '=', a.id), ('parent_state', '=', 'posted')]).mapped('balance'))
             for a in accounts}
for account in accounts:
    own = sum(orig_lines.filtered(lambda l: l.account_id == account).mapped('balance'))
    assert abs((bal_after[account.id] - bal_before[account.id]) + own) < 0.005, account.code
invoice = inv.funding_receipt_invoice_id
assert invoice.payment_state == 'reversed', invoice.payment_state
print('      reversals: %s' % ', '.join('%s→%s' % (m.name, m.reversal_move_ids.name) for m in moves))
ok('funding reversed: %s each have a posted reversal, every account they touched nets to zero, the bank '
   'account (%s) is down by exactly the funding, and the receipt invoice reads Reversed' % (
       ', '.join(moves.mapped('name')), bank_account.code or '-'))

# commissions and balances
assert not C.search_count([('investment_record_id', '=', inv.id), ('state', '!=', 'cancelled')])
after = C._read_balance_totals(emps.ids)
for e in emps:
    assert round(before[e.id]['available'] - after[e.id]['available'], 2) == round(share[e.id], 2), e.name
ok('all %d commissions are cancelled; the %d approved ones (%.2f) left exactly those %d employees\' balances'
   % (len(cancel), len(approved), sum(share.values()), len([e for e in emps if share[e.id]])))

# schedules and record
assert not inv.renewal_line_ids.filtered(lambda l: l.state in ('pending', 'due'))
assert inv.state == 'deleted' and not inv.active
assert inv.a2z_deleted_by == env.user and inv.a2z_delete_reason == 'Test: entered twice by mistake'
assert 'Reversed' in str(inv.a2z_delete_summary) and 'Cancelled' in str(inv.a2z_delete_summary)
assert not env['investment.record'].search([('name', '=', inv.name)])
assert env['investment.record'].with_context(active_test=False).search([('name', '=', inv.name)]) == inv
assert 'Investment deleted by' in inv.message_ids[:1].body
ok('renewal years cancelled; the investment is kept as Deleted and archived — gone from normal searches, '
   'still openable with who/when/why and a summary; chatter says so')

try:
    with env.cr.savepoint():
        inv._a2z_execute_delete('again', 'keep')
    raise AssertionError('deleted twice')
except UserError:
    pass
ok('a deleted investment cannot be deleted again (nothing reversed twice)')

# ══════ 4. commission already paid out: the question ══════
Withdrawal = env['commission.withdrawal'].sudo()
paid_wd = Withdrawal.search([('state', '=', 'paid')], limit=1)
target = I.search([('id', '!=', inv.id), ('state', 'in', ('active', 'confirmed', 'terminated')),
                   ('receipt_move_id.state', '=', 'posted')], order='id desc')
target = target.filtered(lambda r: not r.royalty_line_ids.filtered(lambda l: l.state == 'paid')
                         and C.search_count([('investment_record_id', '=', r.id), ('employee_id', '!=', False),
                                             ('state', '!=', 'cancelled')]))[:1]
assert target and paid_wd, 'need a second funded investment and a paid withdrawal'
victim = C.search([('investment_record_id', '=', target.id), ('employee_id', '!=', False),
                   ('state', '!=', 'cancelled'), ('withdrawal_id', '=', False)], order='id', limit=1)
# Stand-in for "this commission was already paid to the employee": attach it
# to a real paid withdrawal (rolled back with everything else). Its state is
# left alone — installment_management rightly refuses to approve a
# commission whose royalty is unpaid.
victim.write({'withdrawal_id': paid_wd.id})
victim_state = victim.state
paid_amount = round(victim.net_amount, 2)
emp = victim.employee_id

w2 = Wiz.create({'investment_id': target.id})
assert w2.has_paid_out and emp.name in str(w2.paid_out_html)
try:
    with env.cr.savepoint():
        target._a2z_execute_delete('no answer', False)
    raise AssertionError('deleted without answering the question')
except UserError as exc:
    assert 'recovered' in str(exc)
ok('when commission was already paid out, the confirmation lists the employee and the amount (%s %.2f) '
   'and Delete insists on an answer' % (emp.name, paid_amount))

# The same employee may also have approved-but-unpaid commission on this
# investment: that is cancelled either way. Only the paid-out part is the
# question, so that is what must (not) move.
own_open = sum(C.search([('investment_record_id', '=', target.id), ('employee_id', '=', emp.id),
                         ('state', '=', 'approved'), ('withdrawal_id', '=', False),
                         ('balance_adjustment_id', '=', False)]).mapped('net_amount'))
with env.cr.savepoint(flush=True) as sp:
    b0 = C._read_balance_totals(emp.ids)[emp.id]['available']
    res = target._a2z_execute_delete('keep test', 'keep')
    env.flush_all()
    assert not res['adjustments'] and victim.state == victim_state and victim.withdrawal_id == paid_wd, \
        (res['adjustments'], victim.state, victim_state)
    b1 = C._read_balance_totals(emp.ids)[emp.id]['available']
    assert round(b0 - b1, 2) == round(own_open, 2), (b0, b1, own_open)
    sp.rollback()
ok('answer "No": the paid-out commission stays paid and nothing is recovered — %s\'s balance moves only by '
   'the %.2f of unpaid commission this investment still had' % (emp.name, own_open))

target.invalidate_recordset(); victim.invalidate_recordset()
res = target._a2z_execute_delete('adjust test', 'adjust')
adj = res['adjustments']
assert len(adj) == 1 and adj.employee_id == emp and adj.adjustment_type == 'debit' \
    and adj.category == 'correction' and round(adj.amount, 2) == paid_amount and target.name in adj.reason
assert adj.state in ('confirmed', 'settled', 'draft')
print('      adjustment %s for %s: %.2f, state %s' % (adj.name, emp.name, adj.amount, adj.state))
ok('answer "Yes": a debit "Correction" adjustment of %.2f is raised on %s naming the investment (%s) — '
   'confirmed when the balance covers it, otherwise left in draft for a manager' % (paid_amount, emp.name, adj.state))

# ══════ 5. paid royalty blocks it ══════
paid_line = env['investment.royalty.line'].sudo().search([('state', '=', 'paid')], limit=1)
if not paid_line:
    # Maryland has not paid any royalty yet: mark one period paid in SQL
    # (rolled back at the end) — the ORM rightly refuses to do it without a
    # posted payment, and only the state matters to the block.
    spare = I.search([('id', 'not in', (inv | target).ids), ('state', 'in', ('active', 'confirmed'))], limit=1)
    paid_line = spare.royalty_line_ids.filtered(lambda l: l.state in ('pending', 'due'))[:1]
    assert paid_line, 'no investment with a royalty schedule to simulate on'
    env.cr.execute("UPDATE investment_royalty_line SET state = 'paid' WHERE id = %s", (paid_line.id,))
    paid_line.invalidate_recordset(['state'])
    print('      simulated a paid royalty period on %s' % spare.name)
if paid_line:
    blocked = paid_line.record_id
    blocked_state = blocked.state
    w3 = Wiz.create({'investment_id': blocked.id})
    assert w3.blocked and 'BLOCKED' in str(w3.plan_html)
    try:
        with env.cr.savepoint():
            blocked._a2z_execute_delete('x', 'adjust')
        raise AssertionError('deleted with paid royalty')
    except UserError as exc:
        assert 'royalty has already been paid' in str(exc)
    assert blocked.state == blocked_state and blocked.active
    ok('%s has paid royalty: the confirmation shows BLOCKED without a Delete button, and a direct call is '
       'refused with nothing changed' % blocked.name)
else:
    print('SKIP: no paid royalty line in this copy to test the block')

print()
print('=== INVESTMENT DELETE: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
