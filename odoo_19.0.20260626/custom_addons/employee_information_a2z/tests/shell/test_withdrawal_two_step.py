# ══════════════════════════════════════════════════════════════════════════
#  Two-stage withdrawal (Draft -> Confirm) + Employee Query statement
#  — employee_information_a2z 19.0.1.5.0
#
#  Proves Confirm runs the real accounting: bill on the employee's partner,
#  payment from the chosen journal, payable reconciled on the partner ledger,
#  balance down by exactly the amount. SMS / notifications are stubbed (this
#  database holds real agent phone numbers). Everything is rolled back.
# ══════════════════════════════════════════════════════════════════════════
from lxml import etree

from odoo.exceptions import AccessError, UserError, ValidationError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1) or env.ref('base.user_admin')
env = env(user=_admin)
W = env['commission.withdrawal']
Q = env['a2z.employee.query']

# never text a real agent from a test
SENT = []
WCls = type(env['commission.withdrawal'])
_orig_sms, _orig_notify = WCls._send_withdrawal_sms, WCls._notify_withdrawal_paid
WCls._send_withdrawal_sms = lambda self: SENT.append(('sms', self.name))
WCls._notify_withdrawal_paid = lambda self: SENT.append(('notify', self.name))
env['ir.config_parameter'].sudo().set_param('installment_management.send_withdrawal_sms', 'False')

try:
    Totals = env['commission.record'].sudo()
    cands = env['hr.employee'].sudo().search([('legacy_agent_code', '!=', False), ('work_contact_id', '!=', False)])
    tot = Totals._read_balance_totals(cands.ids)
    emp = max(cands, key=lambda e: tot[e.id]['available'])
    s0 = Q.get_employee_summary(emp.id)
    MIN = s0['withdraw']['min_amount']
    SMALL = max(MIN, 10.0)
    AMOUNT = round(max(min(50000.0, s0['balance']['available'] / 3.0), MIN), 2)
    assert AMOUNT > 100, (emp.legacy_agent_code, s0['balance']['available'])
    cash = env['account.journal'].search([('type', '=', 'cash'), ('company_id', '=', emp.company_id.id)], limit=1)
    assert cash.outbound_payment_method_line_ids.filtered('payment_account_id'), \
        'run tools/set_payout_journal_accounts.py --target test --apply first'
    print('   subject %s %s: balance %.2f, withdrawing %.2f from %s'
          % (emp.legacy_agent_code, emp.name, s0['balance']['available'], AMOUNT, cash.name))

    # ══════ 1. the form offers two stages ══════
    assert dict(W._fields['state']._description_selection(env))['paid'] == 'Confirmed'
    arch = etree.fromstring(W.get_views([(False, 'form')])['views']['form']['arch'])
    header = arch.find('.//header')
    btn = lambda name: header.find(".//button[@name='%s']" % name)
    assert btn('action_a2z_confirm') is not None
    hidden = [n for n in ('action_submit', 'action_cancel', 'action_reset_to_draft')
              if btn(n) is not None and btn(n).get('invisible') not in ('1', 'True', 'true')]
    assert not hidden, hidden
    # old-flow buttons stay, gated by state, so an Approved withdrawal can still be paid
    for n, state in (('action_approve', 'submitted'), ('action_mark_paid_ui', 'approved')):
        assert btn(n) is not None and state in (btn(n).get('invisible') or ''), (n, btn(n) is not None and btn(n).get('invisible'))
    assert header.find(".//field[@name='state']").get('statusbar_visible') == 'draft,paid'
    assert "search_default_submitted" not in (env.ref('installment_management.action_commission_withdrawal').context or '')
    ok('withdrawal form: a draft shows only Confirm; Submit/Cancel/Reset hidden; Mark as Paid still appears on an already-Approved withdrawal; statusbar Draft → Confirmed')

    # ══════ 2. Draft does not touch the balance ══════
    r = Q.create_withdrawal(emp.id, AMOUNT, journal_id=cash.id, reference='TEST-EQ-001', note='two-step test')
    w = W.browse(r['id'])
    assert w.state == 'draft' and not w.invoice_id and w.payment_journal_id == cash
    s1 = Q.get_employee_summary(emp.id)
    assert abs(s1['balance']['available'] - s0['balance']['available']) < 0.01
    assert abs(s1['balance']['draft_amount'] - (s0['balance']['draft_amount'] + AMOUNT)) < 0.01
    assert abs(s1['balance']['available_after_drafts'] - (s0['balance']['available_after_drafts'] - AMOUNT)) < 0.01
    assert any(d['id'] == w.id for d in s1['withdraw']['drafts'])
    assert abs(s1['balance']['reconcile_difference']) < 0.01, s1['balance']
    ok('draft %s: balance unchanged (%.2f), shown as a draft, "after drafts" drops to %.2f, reconciliation adds up'
       % (w.name, s1['balance']['available'], s1['balance']['available_after_drafts']))

    st = Q.get_statement(emp.id, limit=5)
    top = st['rows'][0]
    assert top['pending'] and w.name in top['label'], top
    ok('statement lists the draft at the top, marked not deducted')

    try:
        Q.create_withdrawal(emp.id, s1['balance']['available_after_drafts'] + 1)
        raise AssertionError('over-withdrawal accepted')
    except UserError:
        pass
    ok('asking for more than the balance left after drafts is refused')

    # ══════ 3. only approvers confirm ══════
    Users = env['res.users'].with_context(no_reset_password=True)
    clerk = Users.create({'name': 'WD clerk', 'login': 'wd_clerk_test', 'group_ids': [(6, 0, [
        env.ref('base.group_user').id, env.ref('installment_management.group_investment_user').id,
        env.ref('installment_management.group_feature_employee_commission_view').id])]})
    moves_before = env['account.move'].sudo().search_count([])
    try:
        Q.with_user(clerk).confirm_withdrawal(w.id)
        raise AssertionError('clerk confirmed')
    except (UserError, AccessError):
        pass
    w.invalidate_recordset()
    assert w.state == 'draft' and env['account.move'].sudo().search_count([]) == moves_before
    assert Q.with_user(clerk).get_employee_summary(emp.id)['withdraw']['can_confirm'] is False
    ok('a user without approver rights cannot confirm (nothing posted) and the page greys Confirm out for them')

    # ══════ 4. Confirm posts real accounting ══════
    Q.confirm_withdrawal(w.id)
    w.invalidate_recordset()
    assert w.state == 'paid', w.state
    bill = w.invoice_id.sudo()
    partner = emp.work_contact_id
    assert bill.state == 'posted' and bill.move_type == 'in_receipt', (bill.state, bill.move_type)
    assert bill.partner_id == partner
    assert bill.payment_state in ('paid', 'in_payment'), bill.payment_state
    assert abs(bill.amount_total - AMOUNT) < 0.01, (bill.amount_total, AMOUNT)
    payable = bill.line_ids.filtered(lambda l: l.account_id.account_type == 'liability_payable')
    assert payable and abs(sum(payable.mapped('credit')) - AMOUNT) < 0.01
    expense = bill.line_ids.filtered(lambda l: l.display_type == 'product' and l.debit)
    print('      bill %s: %s' % (bill.name, ' | '.join('%s %s dr %.2f cr %.2f' % (l.account_id.code, l.name, l.debit, l.credit) for l in bill.line_ids)))
    ok('bill %s posted: in_receipt on %s, expense debited, payable credited %.2f, status %s'
       % (bill.name, partner.name, AMOUNT, bill.payment_state))

    counterpart = (payable.matched_debit_ids.debit_move_id | payable.matched_credit_ids.credit_move_id).move_id - bill
    assert counterpart and all(m.state == 'posted' for m in counterpart)
    assert counterpart.journal_id == cash, counterpart.journal_id.mapped('name')
    credit_lines = counterpart.line_ids.filtered(lambda l: l.credit)
    assert credit_lines.account_id == cash.default_account_id, (credit_lines.account_id.mapped('code'), cash.default_account_id.code)
    assert abs(sum(credit_lines.mapped('credit')) - AMOUNT) < 0.01
    pay = env['account.payment'].sudo().search([('move_id', 'in', counterpart.ids)])
    assert pay and all(p.state == 'paid' for p in pay), pay.mapped('state')
    assert bill.payment_state == 'paid' and abs(bill.amount_residual) < 0.01, (bill.payment_state, bill.amount_residual)
    print('      payment %s: %s' % (counterpart.name, ' | '.join('%s dr %.2f cr %.2f' % (l.account_id.code, l.debit, l.credit) for l in counterpart.line_ids)))
    ok('payment %s posted in %s: Dr payable / Cr %s %s — final (payment paid, bill paid, nothing owing)'
       % (', '.join(counterpart.mapped('name')), cash.name, cash.default_account_id.code, cash.default_account_id.name))

    ledger = env['account.move.line'].sudo().search([('move_id', 'in', (bill | counterpart).ids),
                                                     ('partner_id', '=', partner.id),
                                                     ('account_id', '=', payable.account_id.id)])
    assert abs(sum(ledger.mapped('balance'))) < 0.01 and all(l.reconciled for l in ledger), \
        [(l.move_id.name, l.balance, l.reconciled) for l in ledger]
    ok('partner ledger for %s on %s: bill and payment net to zero, both lines reconciled'
       % (partner.name, payable.account_id.code))

    linked = w.commission_record_ids.sudo()
    assert linked and all(c.state == 'paid' for c in linked)
    assert abs(sum(linked.mapped('net_amount')) + (w.credit_payout_amount or 0.0) - AMOUNT) < 0.01
    ok('%d commission records allocated (net %.2f) and marked paid' % (len(linked), sum(linked.mapped('net_amount'))))

    s2 = Q.get_employee_summary(emp.id)
    assert abs(s2['balance']['available'] - (s0['balance']['available'] - AMOUNT)) < 0.01, (s2['balance']['available'], s0['balance']['available'])
    assert abs(s2['balance']['withdrawn'] - (s0['balance']['withdrawn'] + AMOUNT)) < 0.01
    assert abs(s2['balance']['draft_amount'] - s0['balance']['draft_amount']) < 0.01
    assert abs(s2['balance']['reconcile_difference']) < 0.01
    ok('Employee Query: balance %.2f → %.2f (exactly −%.2f), withdrawn +%.2f, draft gone'
       % (s0['balance']['available'], s2['balance']['available'], AMOUNT, AMOUNT))

    st2 = Q.get_statement(emp.id, limit=5)
    wrow = next(x for x in st2['rows'] if not x['pending'])
    assert w.name in wrow['label'] and abs(wrow['amount_out'] - AMOUNT) < 0.01 and bill.name in wrow['reference'], wrow
    before_diff = Q.get_statement(emp.id, limit=1)
    assert abs(st2['difference'] - st['difference']) < 0.01, (st['difference'], st2['difference'])
    ok('statement shows %s out %.2f (ref %s); running-balance vs balance difference unchanged by the withdrawal (%.2f)'
       % (w.name, AMOUNT, wrow['reference'], st2['difference']))

    # ══════ 5. edges ══════
    bare = env['account.journal'].sudo().create({'name': 'EQ test no payout account', 'code': 'EQNP',
                                                 'type': 'bank', 'company_id': emp.company_id.id})
    bare.outbound_payment_method_line_ids.write({'payment_account_id': False})
    rb = Q.create_withdrawal(emp.id, SMALL, journal_id=bare.id)
    moves_before = env['account.move'].sudo().search_count([])
    try:
        Q.confirm_withdrawal(rb['id'])
        raise AssertionError('confirmed through a journal that cannot post')
    except UserError as exc:
        assert 'EQ test no payout account' in str(exc), str(exc)
    assert W.browse(rb['id']).state == 'draft' and env['account.move'].sudo().search_count([]) == moves_before
    ok('a Pay From journal with no outgoing payment account is refused before anything posts, naming the journal')

    try:
        Q.confirm_withdrawal(w.id)
        raise AssertionError('confirmed twice')
    except UserError:
        pass
    r2 = Q.create_withdrawal(emp.id, SMALL)
    Q.discard_withdrawal(r2['id'])
    assert not W.browse(r2['id']).exists()
    r3 = Q.create_withdrawal(emp.id, SMALL, confirm=True)
    assert W.browse(r3['id']).state == 'paid' and W.browse(r3['id']).payment_journal_id.type in ('cash', 'bank')
    ok('a confirmed withdrawal cannot be confirmed again; a draft can be discarded; create+confirm in one call works '
       'and falls back to the default cash journal')
    print('      notifications stubbed (not sent): %s' % SENT)
finally:
    WCls._send_withdrawal_sms, WCls._notify_withdrawal_paid = _orig_sms, _orig_notify

print()
print('=== TWO-STEP WITHDRAWAL: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
