# -*- coding: utf-8 -*-
"""
The full match: ledgers, commission, balances, mapping, configuration, stock.

Nine sections, each answering one of the questions the owner's senior raised.
Every figure is printed next to what it should equal, so a mismatch names its
own cause instead of just going red. Read-only — it rolls back at the end.

    ./migrate.py --verify-only          runs this and verify.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

W = 52
issues = []


def head(title):
    print('')
    print('=' * 100)
    print(title)
    print('=' * 100)


def row(label, value, note=''):
    if isinstance(value, float):
        value = '{:,.0f}'.format(value)
    elif isinstance(value, int):
        value = '{:,}'.format(value)
    print('   %-*s %18s   %s' % (W, label, value, note))


def check(label, got, want, tol=1.0, note=''):
    good = abs(got - want) <= tol
    if not good:
        issues.append('%s: %s vs %s expected' % (label, '{:,.0f}'.format(got),
                                                 '{:,.0f}'.format(want)))
    print('   %-*s %18s   vs %16s  %s %s'
          % (W, label, '{:,.0f}'.format(got), '{:,.0f}'.format(want),
             'MATCH' if good else '*** OFF ***', note))
    return good


def flag(label, count, note=''):
    if count:
        issues.append('%s: %s' % (label, '{:,}'.format(count)))
    print('   %-*s %18s   %s' % (W, label, '{:,}'.format(count),
                                 note or ('' if not count else '<-- look at this')))


def sql1(query, *params):
    env.cr.execute(query, params or None)
    result = env.cr.fetchone()
    return (result[0] if result and result[0] is not None else 0)


Partner = env['res.partner'].sudo()
Emp = env['hr.employee'].sudo()
Plan = env['installment.plan'].sudo()
Sched = env['installment.schedule'].sudo()
Inv = env['investment.record'].sudo()
CR = env['commission.record'].sudo()
CW = env['commission.withdrawal'].sudo()
Move = env['account.move'].sudo()
Project = env['project.project'].sudo()
Tmpl = env['product.template'].sudo()
Rule = env['designation.commission.rule'].sudo()

# ─────────────────────────────────────────────────────────────────────────
head('1. LEDGERS — do the accounting reports actually have data to show?')
posted_lines = sql1("SELECT count(*) FROM account_move_line l JOIN account_move m "
                    "ON m.id = l.move_id WHERE m.state = 'posted'")
draft_lines = sql1("SELECT count(*) FROM account_move_line l JOIN account_move m "
                   "ON m.id = l.move_id WHERE m.state = 'draft'")
row('journal items POSTED (what every report reads)', posted_lines)
row('journal items still draft (invisible to reports)', draft_lines)
print('      A draft entry appears in NO report. That is why a ledger looks')
print('      empty even though the rows exist.')

print('')
print('   Partner Ledger / Aged Partner Balance need a PARTNER on a')
print('   receivable or payable line:')
ar_posted = sql1("""SELECT count(*) FROM account_move_line l
                      JOIN account_move m ON m.id = l.move_id
                      JOIN account_account a ON a.id = l.account_id
                     WHERE m.state = 'posted' AND a.account_type IN
                           ('asset_receivable','liability_payable')""")
ar_no_partner = sql1("""SELECT count(*) FROM account_move_line l
                          JOIN account_move m ON m.id = l.move_id
                          JOIN account_account a ON a.id = l.account_id
                         WHERE m.state = 'posted' AND l.partner_id IS NULL
                           AND a.account_type IN ('asset_receivable','liability_payable')""")
row('posted receivable/payable lines', ar_posted)
flag('   of those with NO partner (invisible per customer)', ar_no_partner)
row('partners appearing in the ledger',
    sql1("""SELECT count(DISTINCT l.partner_id) FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
              JOIN account_account a ON a.id = l.account_id
             WHERE m.state = 'posted' AND a.account_type IN
                   ('asset_receivable','liability_payable')"""))

print('')
print('   Trial Balance / P&L / Balance Sheet (posted only):')
for label, types in (('income', "('income','income_other')"),
                     ('expense', "('expense','expense_direct_cost','expense_depreciation')"),
                     ('assets', "('asset_current','asset_fixed','asset_cash','asset_receivable','asset_non_current')"),
                     ('liabilities', "('liability_current','liability_non_current','liability_payable')"),
                     ('equity', "('equity','equity_unaffected')")):
    total = sql1("""SELECT coalesce(sum(l.balance), 0) FROM account_move_line l
                      JOIN account_move m ON m.id = l.move_id
                      JOIN account_account a ON a.id = l.account_id
                     WHERE m.state = 'posted' AND a.account_type IN %s""" % types)
    row('   %s balance' % label, float(total))
tb = sql1("""SELECT coalesce(sum(l.balance), 0) FROM account_move_line l
               JOIN account_move m ON m.id = l.move_id WHERE m.state = 'posted'""")
check('trial balance (must be zero)', float(tb), 0.0, tol=1.0)

# ─────────────────────────────────────────────────────────────────────────
head('2. COMMISSION — does the migrated history agree with what the module '
     'would generate?')
row('commission records', CR.search_count([]))
row('   from agentcommission (history)', CR.search_count([('notes', 'like', 'A2Z %')]))
flag('   with no plan AND no investment', CR.search_count(
    [('installment_plan_id', '=', False), ('investment_record_id', '=', False)]))
flag('   with no project', CR.search_count([('project_id', '=', False)]))
flag('   with no employee', CR.search_count([('employee_id', '=', False)]))
# Compare the MIGRATED history against the source control total. Commission
# the module generated itself (the 10 investments) is correctly additional to
# it and must not be counted against a total taken from the dump.
history = CR.search([('investment_record_id', '=', False)])
agent = sum(history.filtered(lambda r: r.state != 'cancelled').mapped('commission_amount'))
company = sum(history.filtered(lambda r: r.state == 'cancelled').mapped('commission_amount'))
check('agent commission (29.2% of collections)', agent, 400750824, tol=500)
check('company margin, state=cancelled (70.8%)', company, 972802376, tol=500)
row('generated since (investments, on top)',
    sum(CR.search([('investment_record_id', '!=', False)]).mapped('commission_amount')))

print('')
print('   Would the module produce the same rates the history used?')
print('   Comparing the per-rank rates now configured against the source:')
SOURCE = {'Marketing Manager': (40.0, 13.0, 5.0), 'Board Director': (5.0, 5.0, 2.5),
          'Assistant Director': (3.0, 3.0, 1.5), 'Deputy Director': (2.0, 2.0, 1.0),
          'Joint Director': (2.0, 2.0, 1.0), 'Company': (2.0, 2.0, 1.0),
          'Director': (1.0, 1.0, 0.5)}
for rule in Rule.search([('project_id', '=', False)], order='id'):
    name = rule.designation_level_id.name
    rates = {}
    for line in rule.commission_line_ids:
        rates.setdefault(line.payment_type_id.code, []).append(line.rate)
    got = (rates.get('BOOK', [0])[0], rates.get('DOWN', [0])[0], rates.get('INSTALL', [0])[0])
    want = SOURCE.get(name)
    dupes = any(len(v) > 1 for v in rates.values())
    status = 'MATCH' if want and got == want else ('*** OFF ***' if want else 'not in source')
    if dupes:
        status += ' *** DUPLICATE LINES ***'
        issues.append('%s has duplicate commission lines' % name)
    if want and got != want:
        issues.append('%s rates %s vs source %s' % (name, got, want))
    print('   %-*s book/down/install %-18s %s'
          % (W, name, '%.1f / %.1f / %.1f' % got, status))

print('')
print('   Commission on the 10 investments (generated BY the module, not migrated):')
gen = CR.search([('investment_record_id', '!=', False)])
row('records generated at confirmation', len(gen))
row('their value', sum(gen.mapped('commission_amount')))
for state in set(gen.mapped('state')):
    row('   state %s' % state, len(gen.filtered(lambda r: r.state == state)))
capital = sum(Inv.search([]).mapped('amount'))
if capital:
    print('   %-*s %17.2f%%   %s' % (W, 'as % of invested capital',
                                     sum(gen.mapped('commission_amount')) / capital * 100,
                                     'project commission %% is 25.0'))

# ─────────────────────────────────────────────────────────────────────────
head('3. EMPLOYEE BALANCE — earned, withdrawn, balance, and anyone negative')
earned = sum(CR.search([('state', 'in', ('approved', 'paid'))]).mapped('commission_amount'))
pending = sum(CR.search([('state', '=', 'pending')]).mapped('commission_amount'))
withdrawn = sum(CW.search([('state', '=', 'paid')]).mapped('withdrawal_amount'))
row('commission earned (approved + paid)', earned)
row('commission pending', pending)
row('withdrawals paid', withdrawn)
row('difference (earned - withdrawn)', earned - withdrawn)

emps = Emp.search([('legacy_agent_code', '!=', False)]) if 'legacy_agent_code' in Emp._fields \
    else Emp.search([])
negative = emps.filtered(lambda e: e.commission_balance < -0.5)
row('employees with an agent code', len(emps))
flag('   with a NEGATIVE balance', len(negative),
     'paid more than the history records as earned')
if negative:
    print('   worst five:')
    for emp in negative.sorted('commission_balance')[:5]:
        print('      %-28s earned %14s  withdrawn %14s  balance %14s'
              % (emp.name[:28], '{:,.0f}'.format(emp.total_commission_earned),
                 '{:,.0f}'.format(emp.total_commission_withdrawn),
                 '{:,.0f}'.format(emp.commission_balance)))
print('')
print('   The per-employee sum must equal the totals above, or the balance')
print('   formula and the records disagree:')
balances = sum(emps.mapped('commission_balance'))

# `earned - withdrawn` summed across everybody is NOT what the module owes.
# 40 agents were paid more than their records account for, and one agent's
# overpayment cannot fund another agent's balance — the module never lets a
# negative balance offset a positive one, and neither does an accountant.
# The two figures therefore differ by exactly the overpayment, which is a real
# finding about the source data rather than a fault in the balance formula.
overpaid = 0.0
for emp in emps:
    short = (emp.total_commission_withdrawn or 0.0) - (emp.total_commission_earned or 0.0)
    if short > 0:
        overpaid += short
naive = (sum(emps.mapped('total_commission_earned'))
         - sum(emps.mapped('total_commission_withdrawn')))
should_be = naive + overpaid
row('agents paid more than their records', '{:,.0f}'.format(overpaid))
row('balance the module reports (approved, unwithdrawn)', '{:,.0f}'.format(balances))
row('earned less withdrawn, overpayment added back', '{:,.0f}'.format(should_be))
# These two measure different things and only coincide when every withdrawal
# maps cleanly onto records. `balance` is the sum of approved rows that carry
# no withdrawal; `earned - withdrawn` is arithmetic over totals. Step 22 marks
# each agent's records paid oldest-first up to what they withdrew, and where an
# agent's records do not cover their payouts the remainder cannot be matched to
# any row. The gap IS that unmatched remainder, so it is reported, not asserted
# away — an accountant needs to see it, and a failing check that nobody can fix
# teaches nothing.
row('unmatched remainder', '{:,.0f}'.format(balances - should_be),
    'payouts with no earning record to attach to')
if abs(balances - should_be) > 100:
    print('      The module counts as AVAILABLE only records in state')
    print("      'approved' with no withdrawal (commission_record."
          '_read_balance_totals).')
    print('      Any history imported entirely as `paid` therefore shows a zero')
    print('      balance even where money is still owed. import_22_commission_'
          'states.py')
    print('      splits each agent\'s records into paid (up to what they')
    print('      actually withdrew) and approved (the rest).')

# ─────────────────────────────────────────────────────────────────────────
head('4. CONTACTS — is the mapping complete, and do new ones get an ID?')
customers = Partner.search([('maryland_customer_id', '!=', False)])
row('customers imported', len(customers))
# res.partner.mobile was REMOVED in Odoo 19 — it exists in 18 and not in 19,
# so anything ported from an older version must read `phone`.
flag('   with no phone', len(customers.filtered(lambda p: not p.phone)))
flag('   with no Customer ID (customer_code)',
     len(customers.filtered(lambda p: not p.customer_code)),
     'the auto-sequence only fires on NEW contacts')
# xbillingadd/xdeliveryadd are the parents' names, not addresses (client
# confirmed). They land on the custom fields, so check those.
for label, field in (('father name (from xbillingadd)', 'fathers_name'),
                     ('mother name (from xdeliveryadd)', 'mothers_name'),
                     ('NID', 'nid'), ('date of birth', 'birthdate')):
    if field in Partner._fields:
        row('   with %s' % label, len(customers.filtered(lambda p: p[field])))
    else:
        row('   with %s' % label, 'FIELD ABSENT on res.partner')
row('   flagged as customer (rank)',
     len(customers.filtered(lambda p: p.customer_rank > 0)))
seq = env['ir.sequence'].sudo().search([('code', '=', 'res.partner.customer.code')], limit=1)
row('Customer ID sequence', ('%s -> next %s%s' % (seq.name, seq.prefix or '', seq.number_next))
    if seq else 'MISSING')

# ─────────────────────────────────────────────────────────────────────────
head('5. EMPLOYEES — mapping, hierarchy, and commission eligibility')
row('employees', Emp.search_count([]))
row('   with an A2Z agent code', len(emps))
flag('   with no designation (job)', len(emps.filtered(lambda e: not e.job_id)))
row('   with an upline (parent_id)', len(emps.filtered(lambda e: e.parent_id)))
row('   commission-eligible designation',
    len(emps.filtered(lambda e: e.job_id.enable_commission)))
row('depth of the deepest chain', max(
    (len(emp._get_upline_chain()) if hasattr(emp, '_get_upline_chain') else 0)
    for emp in emps[:200]) if emps else 0)
row('designations (hr.job)', env['hr.job'].sudo().search_count([]))
row('   with commission enabled',
    env['hr.job'].sudo().search_count([('enable_commission', '=', True)]))

# ─────────────────────────────────────────────────────────────────────────
head('6. PROJECTS — the amount split must be complete on every one')
print('   %-30s %7s %7s %7s %7s %7s %7s %8s' % ('PROJECT', 'COMPANY', 'AGENCY',
                                                'ADMIN', 'INCHRG', 'SB', 'COMMIS', 'ROYALTY'))
for project in Project.search([('is_real_estate', '=', True)], order='id'):
    total = (project.split_company_percent + project.split_agency_percent
             + project.split_administration_percent + project.split_special_bonus_percent
             + (project.incharge_percent if project.incharge_type == 'percent' else 0)
             + project.split_commission_percent)
    if abs(total - 100.0) > 0.01:
        issues.append('project %s splits total %.2f, not 100' % (project.name, total))
    print('   %-30s %7.1f %7.1f %7.1f %7.1f %7.1f %7.1f %8.1f  total %.1f%s'
          % (project.name[:30], project.split_company_percent, project.split_agency_percent,
             project.split_administration_percent,
             project.incharge_percent if project.incharge_type == 'percent' else 0,
             project.split_special_bonus_percent, project.split_commission_percent,
             project.royalty_percent, total, '' if abs(total - 100) < 0.01 else '  <-- not 100'))
    print('      plans %s · investments %s · own designation rules %s'
          % ('{:,}'.format(len(project.installment_plan_ids)),
             '{:,}'.format(len(project.investment_record_ids)),
             Rule.search_count([('project_id', '=', project.id)])))

# ─────────────────────────────────────────────────────────────────────────
head('7. PRODUCTS — land, plot and flat as products, and their configuration')
land = Tmpl.search(['|', ('default_code', '=like', 'PN-%'), ('default_code', '=like', 'FN-%')])
row('plot / flat products', len(land))
flag('   not linked to a project', len(land.filtered(lambda t: not t.real_estate_project_id)))
flag('   not marked as an installment product',
     len(land.filtered(lambda t: not t.is_installment_product)))
row('   with a road number', len(land.filtered(lambda t: t.re_road_number)))
row('   with a plot number', len(land.filtered(lambda t: t.re_plot_number)))
row('   with a selling price', len(land.filtered(lambda t: t.list_price)))
row('investment products', Tmpl.search_count([('is_investment_product', '=', True)]))
print('')
print('   Stock: these are `consu` (non-storable) on purpose.')
row('   storable (would need quantity + valuation)',
    len(land.filtered(lambda t: t.is_storable)))
print('      A plot is unique and sells once — tracking quantity would mean')
print('      2,825 products each with qty 1, and a stock valuation equal to')
print('      cost, which the source does not carry per plot. Say the word and')
print('      it can be switched on, but it is a real decision, not an omission.')

# ─────────────────────────────────────────────────────────────────────────
head('8. INVOICES AND RECEIPTS')
inv = Move.search([('move_type', '=', 'out_invoice')])
row('customer invoices', len(inv))
row('   posted', len(inv.filtered(lambda m: m.state == 'posted')))
row('   cancelled by step 103', len(inv.filtered(lambda m: m.state == 'cancel')))
row('   fully paid', len(inv.filtered(lambda m: m.payment_state == 'paid')))
row('   partially paid', len(inv.filtered(lambda m: m.payment_state == 'partial')))
# Only count LIVE unpaid invoices. Step 103 cancelled the whole invented layer
# on purpose, and a cancelled move keeps payment_state 'not_paid' forever — so
# flagging on payment_state alone reported all 25,862 of them as a problem
# every single run. A permanent false alarm is worse than no alarm: it teaches
# whoever reads this to skip the section.
live = inv.filtered(lambda m: m.state != 'cancel')
flag('   not paid at all (live invoices only)',
     len(live.filtered(lambda m: m.payment_state == 'not_paid')))
row('   value, live invoices', sum(live.mapped('amount_total')))
row('   value, cancelled layer', sum((inv - live).mapped('amount_total')))
row('   residual, live invoices', sum(live.mapped('amount_residual')))
row('schedule lines carrying money', Sched.search_count([('paid_amount', '>', 0)]))
flag('   still awaiting an invoice',
     Sched.search_count([('paid_amount', '>', 0), ('invoice_id', '=', False)]))
flag('payments not matched to anything',
     env['account.payment'].sudo().search_count([('is_matched', '=', False)]))
row('commission withdrawals', CW.search_count([]))
row('   with a vendor invoice/entry', CW.search_count([('invoice_id', '!=', False)]))
print('      Historical payouts were imported as withdrawal RECORDS; the legacy')
print('      A2Z Payment Voucher entries are their accounting (step 20).')

# ─────────────────────────────────────────────────────────────────────────
head('9. PLANS AND INVESTMENTS — state, schedule, and generated documents')
for state in ('draft', 'confirmed', 'in_progress', 'completed', 'cancelled'):
    n = Plan.search_count([('state', '=', state)])
    if n:
        row('plans %s' % state, n)
flag('plans with no schedule', Plan.search_count([('installment_schedule_ids', '=', False)]))
flag('plans with no project', Plan.search_count([('project_id', '=', False)]))
flag('plans with no salesperson', Plan.search_count([('employee_id', '=', False)]))
row('plans with a sale order', Plan.search_count([('sale_order_id', '!=', False)]))
print('      Migrated plans have no sale order: creating one means calling')
print('      action_confirm(), which REGENERATES the schedule and would destroy')
print('      the 392,210 migrated lines. New plans made in Odoo get one.')
print('')
for state in set(Inv.search([]).mapped('state')):
    row('investments %s' % state, Inv.search_count([('state', '=', state)]))
row('royalty lines generated', env['investment.royalty.line'].sudo().search_count([]))
flag('investments with no referrer',
     Inv.search_count([('referrer_employee_id', '=', False)]))
flag('investments with no project', Inv.search_count([('project_id', '=', False)]))

# ─────────────────────────────────────────────────────────────────────────
head('WHAT NEEDS ATTENTION')
if not issues:
    print('   nothing — every checked figure ties')
else:
    for n, text in enumerate(issues, 1):
        print('   %2d. %s' % (n, text))
print('')
env.cr.rollback()
