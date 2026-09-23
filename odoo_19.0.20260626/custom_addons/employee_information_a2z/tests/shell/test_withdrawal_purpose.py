# ══════════════════════════════════════════════════════════════════════════
#  Withdrawal purpose — employee_information_a2z 19.0.1.6.0
#
#  "What was this money taken for?" on every withdrawal: the seeded purposes,
#  the required reason for Other Expense, the expense account each purpose
#  books to, the breakdown and smart buttons on the Employee Query page, the
#  Withdrawal History PDF, and the list/search filters. SMS and notifications
#  are stubbed (this database holds real agent numbers); everything is rolled
#  back at the end.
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
P = env['a2z.withdrawal.purpose']

SENT = []
WCls = type(env['commission.withdrawal'])
_orig_sms, _orig_notify = WCls._send_withdrawal_sms, WCls._notify_withdrawal_paid
WCls._send_withdrawal_sms = lambda self: SENT.append(('sms', self.name))
WCls._notify_withdrawal_paid = lambda self: SENT.append(('notify', self.name))
env['ir.config_parameter'].sudo().set_param('installment_management.send_withdrawal_sms', 'False')

try:
    # ══════ 1. the purposes the owner asked for ══════
    codes = {p.code: p for p in P.search([])}
    expected = {'commission', 'event_ticket', 'loan', 'product', 'food', 'vehicle', 'other'}
    assert expected <= set(codes), sorted(expected - set(codes))
    assert codes['other'].requires_note and not codes['event_ticket'].requires_note
    assert codes['commission'].is_commission_payout
    assert P._default_purpose() == codes['commission']
    ok('seven purposes exist (commission, event ticket, loan, product, food, vehicle, other); '
       'Other Expense asks for a reason and Commission Payout is the default')

    Totals = env['commission.record'].sudo()
    cands = env['hr.employee'].sudo().search([('legacy_agent_code', '!=', False), ('work_contact_id', '!=', False)])
    tot = Totals._read_balance_totals(cands.ids)
    emp = max(cands, key=lambda e: tot[e.id]['available'])
    s0 = Q.get_employee_summary(emp.id)
    MIN = s0['withdraw']['min_amount']
    AMOUNT = round(max(MIN, 1000.0), 2)
    cash = env['account.journal'].search([('type', '=', 'cash'), ('company_id', '=', emp.company_id.id)], limit=1)
    assert cash.outbound_payment_method_line_ids.filtered('payment_account_id'), \
        'run tools/set_payout_journal_accounts.py first'
    print('   subject %s %s: balance %.2f, withdrawing %.2f from %s'
          % (emp.legacy_agent_code, emp.name, s0['balance']['available'], AMOUNT, cash.name))

    # ══════ 2. the page offers them ══════
    offered = {p['code']: p for p in s0['withdraw']['purposes']}
    assert expected <= set(offered), sorted(expected - set(offered))
    assert offered['other']['requires_note'] is True
    assert s0['withdraw']['default_purpose_id'] == codes['commission'].id
    ok('the Employee Query page offers every purpose, flags the one that needs a reason '
       'and proposes Commission Payout')

    # ══════ 3. a reason is required where it was asked for ══════
    # Savepoints: a refused create still leaves its row in the transaction
    # otherwise, and the counts later in this test would be off by those rows.
    try:
        with env.cr.savepoint():
            Q.create_withdrawal(emp.id, AMOUNT, purpose_id=codes['other'].id)
        raise AssertionError('Other Expense accepted with no reason')
    except UserError as exc:
        assert 'reason' in str(exc).lower(), str(exc)
    try:
        with env.cr.savepoint():
            W.create({'employee_id': emp.id, 'withdrawal_amount': AMOUNT,
                      'withdrawal_type': 'partial', 'withdrawal_purpose_id': codes['other'].id})
        raise AssertionError('Other Expense accepted with no reason on the form')
    except ValidationError as exc:
        assert 'reason' in str(exc).lower(), str(exc)
    r_other = Q.create_withdrawal(emp.id, AMOUNT, purpose_id=codes['other'].id,
                                  purpose_note='Printing for the Khulna seminar')
    w_other = W.browse(r_other['id'])
    assert w_other.withdrawal_purpose_id == codes['other']
    assert w_other.purpose_note == 'Printing for the Khulna seminar'
    ok('"Other Expense" is refused with no reason — from the page AND from the form — '
       'and the reason typed in is kept on the record')

    # ══════ 4. the purpose decides the expense account on the bill ══════
    expense_type = 'expense'
    event_account = env['account.account'].create({
        'name': 'TEST Event Cost', 'code': 'TST901', 'account_type': expense_type,
        'company_ids': [(6, 0, [emp.company_id.id])],
    })
    codes['event_ticket'].account_id = event_account
    commission_account = W._get_config_account('installment_management.commission_expense_account_id')

    r_event = Q.create_withdrawal(emp.id, AMOUNT, journal_id=cash.id,
                                  purpose_id=codes['event_ticket'].id,
                                  purpose_note='Annual conference ticket', confirm=True)
    w_event = W.browse(r_event['id'])
    bill = w_event.invoice_id.sudo()
    expense_lines = bill.invoice_line_ids.filtered(lambda l: l.account_id == event_account)
    assert expense_lines, bill.invoice_line_ids.mapped(lambda l: (l.name, l.account_id.code))
    assert not bill.invoice_line_ids.filtered(lambda l: l.account_id == commission_account and commission_account)
    assert 'Event Ticket' in (bill.ref or ''), bill.ref
    assert 'Annual conference ticket' in ' '.join(bill.invoice_line_ids.mapped('name'))
    print('      bill %s: %s' % (bill.name, ' | '.join(
        '%s %s dr %.2f cr %.2f' % (l.account_id.code, (l.name or '')[:46], l.debit, l.credit)
        for l in bill.line_ids)))
    ok('an Event Ticket withdrawal debits the event account (%s), not the commission account, '
       'and the reason is written on the bill line and its reference' % event_account.code)

    # ══════ 5. the rest of the accounting is untouched ══════
    payable = bill.line_ids.filtered(lambda l: l.account_id.account_type == 'liability_payable')
    assert bill.state == 'posted' and bill.payment_state in ('paid', 'in_payment'), (bill.state, bill.payment_state)
    assert bill.partner_id == (emp.work_contact_id or emp.user_partner_id)
    assert round(sum(payable.mapped('credit')), 2) == round(AMOUNT, 2)
    assert w_event.state == 'paid' and w_event.payment_journal_id == cash
    assert all(l.reconciled or l.matched_debit_ids or l.matched_credit_ids for l in payable)
    s1 = Q.get_employee_summary(emp.id)
    assert round(s0['balance']['available'] - s1['balance']['available'], 2) == round(AMOUNT, 2)
    ok('everything else is as before: %s posted on the employee, payable %.2f credited and reconciled '
       'by the payment from %s, balance down by exactly the amount' % (bill.name, AMOUNT, cash.name))

    # ══════ 6. a purpose with no account behaves exactly as before ══════
    assert not codes['food'].account_id
    r_food = Q.create_withdrawal(emp.id, AMOUNT, journal_id=cash.id,
                                 purpose_id=codes['food'].id, confirm=True)
    bill_food = W.browse(r_food['id']).invoice_id.sudo()
    if commission_account:
        assert bill_food.invoice_line_ids.filtered(lambda l: l.account_id == commission_account)
    assert 'Food' in (bill_food.ref or ''), bill_food.ref
    ok('a purpose with no account set still books to the commission expense account — '
       'the labels change, the accounting does not')

    # ══════ 7. the breakdown on the page adds up ══════
    s2 = Q.get_employee_summary(emp.id)
    rows = {r['name']: r for r in s2['withdrawals']['by_purpose']}
    assert 'Event Ticket' in rows and 'Food / Refreshment' in rows and 'Other Expense' in rows
    assert rows['Event Ticket']['paid_count'] == 1
    assert round(rows['Event Ticket']['paid_amount'], 2) == round(AMOUNT, 2)
    assert rows['Other Expense']['open_count'] == 1 and rows['Other Expense']['paid_count'] == 0
    assert round(sum(r['paid_amount'] for r in s2['withdrawals']['by_purpose']), 2) \
        == round(s2['withdrawals']['paid_amount'], 2)
    assert sum(r['total_count'] for r in s2['withdrawals']['by_purpose']) == s2['withdrawals']['request_count']
    ok('the by-purpose breakdown matches the totals it sits next to: %s'
       % ', '.join('%s %.0f' % (r['name'], r['paid_amount']) for r in s2['withdrawals']['by_purpose'][:4]))

    # ══════ 8. the purpose chips open the right list ══════
    act = Q.action_open_withdrawals(emp.id, purpose_id=codes['event_ticket'].id)
    assert act['res_model'] == 'commission.withdrawal'
    found = W.search(act['domain'])
    assert found == w_event, (found.mapped('name'), w_event.name)
    all_act = Q.action_open_withdrawals(emp.id)
    assert all_act['context'].get('search_default_group_by_purpose') == 1
    assert W.search(all_act['domain']) >= w_event
    ok('the Event Ticket chip opens exactly that withdrawal; the Withdrawals button opens '
       'the whole list grouped by purpose')

    # ══════ 9. the statement names the purpose ══════
    st = Q.get_statement(emp.id)
    row = next(r for r in st['rows'] if r.get('record_id') == w_event.id)
    assert 'Event Ticket' in row['reference'] and 'Annual conference ticket' in row['reference'], row['reference']
    ok('the statement line for a withdrawal says what it was for')

    # ══════ 10. the Withdrawal History PDF ══════
    report = env.ref('employee_information_a2z.action_report_a2z_withdrawal_history')
    values = env['report.employee_information_a2z.report_a2z_withdrawal_history']._get_report_values(emp.ids)
    hist = values['history'][emp.id]
    assert hist['paid_count'] == s2['withdrawals']['paid_count']
    assert round(hist['paid_total'], 2) == round(s2['withdrawals']['paid_amount'], 2)
    assert 'Event Ticket' in [p['name'] for p in hist['purposes']]
    html = env['ir.actions.report']._render_qweb_html(report.report_name, emp.ids)[0]
    text = html.decode() if isinstance(html, bytes) else html
    for needle in ('Withdrawal History', 'Event Ticket', 'Annual conference ticket', 'By purpose'):
        assert needle in text, needle
    act_print = Q.print_withdrawal_history(emp.id)
    # Odoo sends an admin whose company has no PDF layout to the layout
    # configurator first and prints afterwards; both are a correct answer.
    if act_print.get('type') == 'ir.actions.report':
        assert act_print['report_name'] == 'employee_information_a2z.report_a2z_withdrawal_history'
    else:
        assert act_print.get('res_model') == 'base.document.layout', act_print
        assert report.report_name in str(act_print.get('context', {})), act_print
    ok('the Withdrawal History PDF renders for %s with the purpose of every payout, its totals match '
       'the page, and the page button returns that report' % emp.name)

    # ══════ 11. the withdrawal slip says it too ══════
    slip = env['ir.actions.report']._render_qweb_html(
        'installment_management.report_commission_withdrawal', w_event.ids)[0]
    slip_text = slip.decode() if isinstance(slip, bytes) else slip
    assert 'Purpose:' in slip_text and 'Event Ticket' in slip_text, slip_text[:400]
    assert 'Annual conference ticket' in slip_text
    ok('the withdrawal slip handed to the agent names the purpose and its reason')

    # ══════ 12. it is not printable by just anyone ══════
    plain = env['res.users'].sudo().create({
        'name': 'EQ purpose test seller', 'login': 'eq_purpose_test_user',
        'group_ids': [(6, 0, [env.ref('base.group_user').id])],
    })
    try:
        env['report.employee_information_a2z.report_a2z_withdrawal_history'] \
            .with_user(plain)._get_report_values(emp.ids)
        raise AssertionError('a plain user printed the withdrawal history')
    except AccessError:
        pass
    ok('a user without the employee-commission right cannot print the history PDF')

    # ══════ 13. the KPI tiles and the two charts ══════
    kpi = s2['withdrawals']['purpose_kpi']
    paid_rows = [r for r in s2['withdrawals']['by_purpose'] if r['paid_amount']]
    assert kpi['top_name'] == paid_rows[0]['name']
    assert round(kpi['top_amount'], 2) == round(paid_rows[0]['paid_amount'], 2)
    assert kpi['purposes_used'] == len([r for r in s2['withdrawals']['by_purpose'] if r['total_count']])
    non_comm = [r for r in s2['withdrawals']['by_purpose'] if r['code'] and r['code'] != 'commission']
    assert round(kpi['non_commission_amount'], 2) == round(sum(r['paid_amount'] for r in non_comm), 2)
    assert kpi['non_commission_count'] == sum(r['paid_count'] for r in non_comm)
    assert round(kpi['open_amount'], 2) == round(sum(r['open_amount'] for r in s2['withdrawals']['by_purpose']), 2)
    assert 0 <= kpi['top_share'] <= 100 and 0 <= kpi['non_commission_share'] <= 100

    charts = s2['charts']
    mix = charts['withdraw_purpose_mix']
    assert [m['label'] for m in mix] == [r['name'] for r in paid_rows]
    assert round(sum(m['amount'] for m in mix), 2) == round(s2['withdrawals']['paid_amount'], 2)
    months = charts['withdraw_purpose_months']
    assert months and all(len(d['data']) == len(charts['labels']) == 12 for d in months)
    assert all(sum(d['data']) for d in months), [d['label'] for d in months if not sum(d['data'])]
    assert len(months) <= 6  # top five purposes plus "Other purposes"
    # this month's two confirmed test withdrawals show up in the right bars
    by_label = {d['label']: d['data'][-1] for d in months}
    assert round(by_label.get('Event Ticket', 0.0), 2) == round(AMOUNT, 2), by_label
    assert round(by_label.get('Food / Refreshment', 0.0), 2) == round(AMOUNT, 2), by_label
    twelve_month_total = sum(sum(d['data']) for d in months)
    assert twelve_month_total <= round(s2['withdrawals']['paid_amount'], 2) + 0.01
    ok('the purpose KPIs and both charts agree with the rows: biggest purpose %s %.0f (%.0f%%), '
       'non-commission %.0f, %d stacked series over 12 months'
       % (kpi['top_name'], kpi['top_amount'], kpi['top_share'], kpi['non_commission_amount'], len(months)))

    # ══════ 14. list, form and search carry the purpose ══════
    views = W.get_views([(False, 'list'), (False, 'form'), (False, 'search')])['views']
    list_arch = etree.fromstring(views['list']['arch'])
    form_arch = etree.fromstring(views['form']['arch'])
    search_arch = etree.fromstring(views['search']['arch'])
    assert list_arch.find(".//field[@name='withdrawal_purpose_id']") is not None
    assert form_arch.find(".//field[@name='withdrawal_purpose_id']") is not None
    note_field = form_arch.find(".//field[@name='purpose_note']")
    assert note_field is not None and 'purpose_requires_note' in (note_field.get('required') or '')
    assert search_arch.find(".//field[@name='withdrawal_purpose_id']") is not None
    assert search_arch.find(".//filter[@name='group_by_purpose']") is not None
    for name in ('purpose_commission', 'purpose_not_commission', 'purpose_missing'):
        assert search_arch.find(".//filter[@name='%s']" % name) is not None, name
    assert env.ref('employee_information_a2z.menu_a2z_withdrawal_purpose')
    ok('the withdrawal list shows Purpose, the form asks for the reason only when the purpose needs one, '
       'and the search bar can filter and group by purpose')
    print('      notifications stubbed (not sent): %s' % SENT)
finally:
    WCls._send_withdrawal_sms, WCls._notify_withdrawal_paid = _orig_sms, _orig_notify

print()
print('=== WITHDRAWAL PURPOSE: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
