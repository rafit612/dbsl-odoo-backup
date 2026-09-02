#!/usr/bin/env python3
"""Every table against every other, three ways: dump, live application, Odoo.

Run from the a2z_migration directory:

    python3 tools/full_audit.py            everything
    python3 tools/full_audit.py --section B   just one section

Sections
    A  referential integrity inside the source dump — orphans and dangling keys
    B  every source table against what reached Odoo
    C  the live application's own reports against the dump and Odoo
    D  accounting integrity in Odoo, read as an accountant would
    E  cross-model consistency — plan, customer, agent, commission, schedule

Nothing is written. Every check prints its own numbers so a disagreement can
be read rather than taken on trust.
"""
import csv
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conn as C  # noqa: E402
from report_data import q  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), 'out')
WEB = os.path.join(os.path.dirname(HERE), 'webexport', 'reports')

FAILS = []


def money(v):
    return '{:,.0f}'.format(float(v or 0))


def head(title):
    print('')
    print('=' * 94)
    print(title)
    print('=' * 94)


def line(label, got, want=None, tol=0, note=''):
    """One check. `want=None` means informational, not a pass/fail."""
    if want is None:
        print('   %-52s %16s  %s' % (label, money(got), note))
        return True
    ok = abs(float(got or 0) - float(want or 0)) <= tol
    mark = 'ok' if ok else '<<< DIFFERS'
    print('   %-52s %16s  want %16s  %s%s'
          % (label, money(got), money(want), mark, ('  ' + note) if note else ''))
    if not ok:
        FAILS.append('%s: got %s want %s' % (label, money(got), money(want)))
    return ok


def src(table, bizid='100'):
    path = os.path.join(OUT, '%s.csv' % table)
    if not os.path.exists(path):
        return []
    with open(path, newline='', encoding='utf-8', errors='replace') as fh:
        return [r for r in csv.DictReader(fh)
                if not (bizid and r.get('bizid') and r['bizid'] != bizid)]


def web(name):
    path = os.path.join(WEB, name)
    if not os.path.exists(path):
        return []
    with open(path, newline='', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def f(v):
    try:
        return float(str(v or '0').replace(',', ''))
    except ValueError:
        return 0.0


def one(cl, sql, default=0):
    rows = q(cl, sql)
    if not rows:
        return default
    v = list(rows[0].values())[0]
    try:
        return float(v) if '.' in str(v) else int(v)
    except (TypeError, ValueError):
        return v


# ── A. is the SOURCE internally consistent? ──────────────────────────────
def section_a():
    head('A.  REFERENTIAL INTEGRITY INSIDE THE SOURCE DUMP')

    customers = {(r.get('xcus') or '').strip() for r in src('secus')}
    agents = {(r.get('xagent') or '').strip() for r in src('agent')}
    items = {(r.get('xitem') or r.get('xitemcode') or '').strip() for r in src('seitem')}
    items |= {(r.get('xflatcode') or '').strip() for r in src('flats')}
    sales = src('salesdt')
    sale_cus = {(r.get('xcus') or '').strip() for r in sales}

    print('   masters: %s customers, %s agents, %s plots+flats, %s sales'
          % (len(customers), len(agents), len(items), len(sales)))
    print('')

    bad = [r for r in sales if (r.get('xcus') or '').strip() not in customers]
    line('sales whose customer is not in secus', len(bad), 0)
    bad = [r for r in sales if (r.get('xagent') or '').strip()
           and (r.get('xagent') or '').strip() not in agents]
    line('sales whose agent is not in agent', len(bad), 0)
    bad = [r for r in sales if (r.get('xitemcode') or '').strip()
           and (r.get('xitemcode') or '').strip() not in items]
    line('sales whose plot is not in seitem/flats', len(bad), 0)

    coll = src('installmentcoll')
    orphan = [r for r in coll if (r.get('xcus') or '').strip() not in sale_cus]
    line('collections whose customer has no sale', len(orphan), 0,
         note='(%s taka)' % money(sum(f(r.get('xamount')) for r in orphan)))

    sched = src('installmentmst')
    orphan = [r for r in sched if (r.get('xcus') or '').strip() not in sale_cus]
    line('schedule rows whose customer has no sale', len(orphan), 0)

    comm = src('agentcommission')
    orphan = [r for r in comm if (r.get('xagentid') or '').strip() not in agents]
    line('commissions whose agent is not in agent', len(orphan), 0)

    # GL: does every detail line have a header, and vice versa?
    heads = {(r.get('xvoucher') or '').strip() for r in src('glheader')}
    det_v = defaultdict(int)
    for r in src('gldetail'):
        det_v[(r.get('xvoucher') or '').strip()] += 1
    line('detail lines with no header voucher',
         sum(n for v, n in det_v.items() if v not in heads), 0)
    line('headers with no detail line',
         len([v for v in heads if v not in det_v]), 0)

    # every GL line must name an account that exists
    accounts = {(r.get('xacc') or '').strip() for r in src('glchart')}
    missing = defaultdict(int)
    for r in src('gldetail'):
        a = (r.get('xacc') or '').strip()
        if a not in accounts:
            missing[a] += 1
    line('GL lines naming an account not in glchart',
         sum(missing.values()), 0, note=str(dict(list(missing.items())[:4])))

    # does every voucher balance?
    bal = defaultdict(float)
    for r in src('gldetail'):
        v = (r.get('xvoucher') or '').strip()
        amt = abs(f(r.get('xprime')))
        bal[v] += amt if (r.get('xflag') or '').strip() == 'Debit' else -amt
    flag = {(r.get('xvoucher') or '').strip(): (r.get('xrecflag') or '').strip()
            for r in src('glheader')}
    off = {v: d for v, d in bal.items() if abs(d) > 0.01 and flag.get(v) != 'Deleted'}
    line('live vouchers that do not balance', len(off), 0,
         note='(%s taka out)' % money(sum(abs(d) for d in off.values())))


# ── B. did each source table reach Odoo? ─────────────────────────────────
def section_b(cl):
    head('B.  EVERY SOURCE TABLE AGAINST WHAT REACHED ODOO')
    checks = [
        ('secus -> res.partner', len(src('secus')),
         "SELECT count(*) FROM res_partner WHERE maryland_customer_id IS NOT NULL", 5),
        ('agent -> legacy_agent_code', len(src('agent')),
         "SELECT count(*) FROM hr_employee WHERE legacy_agent_code IS NOT NULL", 3),
        ('seitem -> PN- products', len(src('seitem')),
         "SELECT count(*) FROM product_template WHERE default_code LIKE 'PN-%'", 2),
        ('flats -> FN- products', len(src('flats')),
         "SELECT count(*) FROM product_template WHERE default_code LIKE 'FN-%'", 2),
        ('salesdt -> installment.plan', len(src('salesdt')),
         "SELECT count(*) FROM installment_plan", 2),
        ('agentcommission -> commission.record', len(src('agentcommission')),
         "SELECT count(*) FROM commission_record", 70),
        ('payment -> commission.withdrawal', len(src('payment')),
         "SELECT count(*) FROM commission_withdrawal", 0),
        ('glchart -> account.account (a2z)', len(src('glchart')),
         "SELECT count(*) FROM ir_model_data WHERE module='a2z' AND model='account.account'", 0),
        ('glheader -> account.move (a2z)', len(src('glheader')),
         "SELECT count(*) FROM ir_model_data WHERE module='a2z' AND model='account.move'", 20),
        ('gldetail -> lines on a2z moves', len(src('gldetail')),
         "SELECT count(*) FROM account_move_line l JOIN ir_model_data d "
         "  ON d.model='account.move' AND d.module='a2z' AND d.res_id=l.move_id", 60),
    ]
    for label, s, sql, tol in checks:
        line(label, one(cl, sql), s, tol)

    # schedule needs its own arithmetic
    sched = len(src('installmentmst'))
    odoo = one(cl, "SELECT count(*) FROM installment_schedule")
    print('')
    print('   schedule: %s source − 50,000 corrupt − 10 orphan + 36 added = %s ; Odoo has %s'
          % ('{:,}'.format(sched), '{:,}'.format(sched - 50000 - 10 + 36), '{:,}'.format(odoo)))
    line('installmentmst -> installment.schedule', odoo, sched - 50000 - 10 + 36, 2)


# ── C. the live application against both ─────────────────────────────────
def section_c(cl):
    head('C.  THE LIVE APPLICATION\'S OWN REPORTS AGAINST THE DUMP AND ODOO')

    # money received, by the voucher type that carries it
    hdr = {}
    for r in src('glheader'):
        hdr[(r.get('xvoucher') or '').strip()] = ((r.get('xdoctype') or '').strip(),
                                                  (r.get('xrecflag') or '').strip())
    cr = defaultdict(float)
    for r in src('gldetail'):
        if (r.get('xacc') or '').strip() != '1010':
            continue
        if (r.get('xflag') or '').strip() != 'Credit':
            continue
        dt, flag = hdr.get((r.get('xvoucher') or '').strip(), ('', ''))
        if flag == 'Deleted':
            continue
        cr[dt] += abs(f(r.get('xprime')))

    def rep_total(name, want_type=None):
        total = 0.0
        for r in web(name):
            if (r.get('Date') or '').strip().lower() == 'total':
                continue
            if want_type and (r.get('Type') or '').strip() != want_type:
                continue
            for key in ('Amount', 'Collections', 'Down Payment'):
                if key in r:
                    total += f(r.get(key))
                    break
        return total

    print('   the application says vs its own general ledger:')
    line('installment (inspayrep vs IC+Cheque)',
         rep_total('sales__inspayrep.csv'),
         cr.get('Installment Collection', 0) + cr.get('Clearing Cheque', 0),
         1_000_000, note='dated boundary')
    line('booking (bookpayrep vs Sales+Booking vouchers)',
         rep_total('sales__bookpayrep.csv', 'Booking Payment'),
         cr.get('Sales Voucher', 0) + cr.get('Booking Payment', 0),
         11_000_000, note='4 post-dump customers')
    line('booking extend', rep_total('sales__bookpayrep.csv', 'Booking Payment Extend'),
         cr.get('Booking Payment Extend Voucher', 0), 1)
    line('down payment', rep_total('sales__downpayrpt.csv'),
         cr.get('Down Payment Voucher', 0), 1)
    print('')
    line('total received per the ledger', sum(cr.values()), None)

    # and Odoo, journal by journal
    print('')
    print('   Odoo, credits to 1010 by journal:')
    for r in q(cl, """
        SELECT j.name->>'en_US' AS journal, round(sum(l.credit)::numeric,0) AS credited
          FROM account_move_line l
          JOIN account_move m ON m.id = l.move_id
          JOIN account_journal j ON j.id = m.journal_id
          JOIN account_account a ON a.id = l.account_id
         WHERE m.state='posted' AND a.code_store->>'1'='1010' AND l.credit > 0
         GROUP BY 1 ORDER BY 2 DESC"""):
        print('      %-30s %16s' % (r['journal'], money(r['credited'])))

    # record counts the app shows
    print('')
    print('   record counts, application vs Odoo:')
    for label, name, sql in [
        ('customers (confirmed)', 'list__customers_confirmed.csv',
         "SELECT count(*) FROM res_partner WHERE maryland_customer_id IS NOT NULL"),
        ('agents', 'list__agents.csv',
         "SELECT count(*) FROM hr_employee WHERE legacy_agent_code IS NOT NULL"),
        ('journal vouchers', 'list__journal_vouchers.csv',
         "SELECT count(*) FROM ir_model_data WHERE module='a2z' AND model='account.move'"),
        ('collections collected', 'list__collections_collected.csv',
         "SELECT count(*) FROM installment_schedule WHERE paid_amount > 0"),
    ]:
        print('      %-30s app %8s   odoo %8s'
              % (label, '{:,}'.format(len(web(name))), '{:,}'.format(one(cl, sql))))


# ── D. Odoo, read as an accountant ───────────────────────────────────────
def section_d(cl):
    head('D.  ACCOUNTING INTEGRITY IN ODOO')
    line('trial balance, debit minus credit', one(cl,
        "SELECT round((sum(l.debit)-sum(l.credit))::numeric,0) FROM account_move_line l "
        "  JOIN account_move m ON m.id=l.move_id WHERE m.state='posted'"), 0)
    line('posted moves that do not balance', one(cl,
        "SELECT count(*) FROM (SELECT m.id FROM account_move m "
        "  JOIN account_move_line l ON l.move_id=m.id WHERE m.state='posted' "
        "  GROUP BY m.id HAVING abs(sum(l.debit)-sum(l.credit)) > 0.01) t"), 0)
    line('posted lines with no account', one(cl,
        "SELECT count(*) FROM account_move_line l JOIN account_move m ON m.id=l.move_id "
        " WHERE m.state='posted' AND l.account_id IS NULL"), 0)
    line('receivable lines with no partner', one(cl,
        "SELECT count(*) FROM account_move_line l JOIN account_move m ON m.id=l.move_id "
        "  JOIN account_account a ON a.id=l.account_id "
        " WHERE m.state='posted' AND a.code_store->>'1'='1010' AND l.partner_id IS NULL"), 0)
    line('A2Z journal entries left in draft', one(cl,
        "SELECT count(*) FROM account_move m JOIN account_journal j ON j.id=m.journal_id "
        " WHERE m.state='draft' AND j.code LIKE 'A2Z%'"), 0)
    print('')
    line('receivable balance', one(cl,
        "SELECT round(sum(l.debit-l.credit)::numeric,0) FROM account_move_line l "
        "  JOIN account_move m ON m.id=l.move_id JOIN account_account a ON a.id=l.account_id "
        " WHERE m.state='posted' AND a.code_store->>'1'='1010'"), None)
    line('customers carrying that balance', one(cl,
        "SELECT count(DISTINCT l.partner_id) FROM account_move_line l "
        "  JOIN account_move m ON m.id=l.move_id JOIN account_account a ON a.id=l.account_id "
        " WHERE m.state='posted' AND a.code_store->>'1'='1010'"), None)
    line('cash and bank', one(cl,
        "SELECT round(sum(l.debit-l.credit)::numeric,0) FROM account_move_line l "
        "  JOIN account_move m ON m.id=l.move_id JOIN account_account a ON a.id=l.account_id "
        " WHERE m.state='posted' AND a.account_type='asset_cash'"), None)
    line('income', one(cl,
        "SELECT round(sum(l.credit-l.debit)::numeric,0) FROM account_move_line l "
        "  JOIN account_move m ON m.id=l.move_id JOIN account_account a ON a.id=l.account_id "
        " WHERE m.state='posted' AND a.account_type='income'"), None)
    line('expense', one(cl,
        "SELECT round(sum(l.debit-l.credit)::numeric,0) FROM account_move_line l "
        "  JOIN account_move m ON m.id=l.move_id JOIN account_account a ON a.id=l.account_id "
        " WHERE m.state='posted' AND a.account_type='expense'"), None)
    print('')
    line('suspense account 9999 (should reach zero one day)', one(cl,
        "SELECT round(coalesce(sum(l.debit-l.credit),0)::numeric,0) FROM account_move_line l "
        "  JOIN account_move m ON m.id=l.move_id JOIN account_account a ON a.id=l.account_id "
        " WHERE m.state='posted' AND a.code_store->>'1'='9999'"), None)


# ── E. does Odoo hang together across models? ────────────────────────────
def section_e(cl):
    head('E.  CROSS-MODEL CONSISTENCY IN ODOO')
    line('plans with no customer', one(cl,
        "SELECT count(*) FROM installment_plan WHERE partner_id IS NULL"), 0)
    line('plans with no project', one(cl,
        "SELECT count(*) FROM installment_plan WHERE project_id IS NULL"), 0)
    line('schedule rows with no plan', one(cl,
        "SELECT count(*) FROM installment_schedule WHERE plan_id IS NULL"), 0)
    line('commission rows with no employee', one(cl,
        "SELECT count(*) FROM commission_record WHERE employee_id IS NULL"), 0)
    line('commission rows with no net_amount', one(cl,
        "SELECT count(*) FROM commission_record WHERE net_amount IS NULL"), 0)
    line('withdrawals with no employee', one(cl,
        "SELECT count(*) FROM commission_withdrawal WHERE employee_id IS NULL"), 0)
    line('employees with no company', one(cl,
        "SELECT count(*) FROM hr_employee WHERE company_id IS NULL"), 0)
    line('plot/flat products off any project', one(cl,
        "SELECT count(*) FROM product_template WHERE (default_code LIKE 'PN-%' "
        "  OR default_code LIKE 'FN-%') AND real_estate_project_id IS NULL"), 0)
    line('paid schedule rows with no invoice link', one(cl,
        "SELECT count(*) FROM installment_schedule WHERE paid_amount > 0 "
        "  AND invoice_id IS NULL"), 0, tol=45,
        note='(post-dump lines invoiced later)')
    print('')
    # the money must agree between the schedule and the ledger
    sched = one(cl, "SELECT round(sum(paid_amount)::numeric,0) FROM installment_schedule")
    line('money on the schedule', sched, None)
    line('credited to receivable in the ledger', one(cl,
        "SELECT round(sum(l.credit)::numeric,0) FROM account_move_line l "
        "  JOIN account_move m ON m.id=l.move_id JOIN account_account a ON a.id=l.account_id "
        " WHERE m.state='posted' AND a.code_store->>'1'='1010'"), None,
        note='includes booking and down payments the schedule never held')


def main():
    only = None
    if '--section' in sys.argv:
        only = sys.argv[sys.argv.index('--section') + 1].upper()
    cl = C.connect()
    try:
        if only in (None, 'A'):
            section_a()
        if only in (None, 'B'):
            section_b(cl)
        if only in (None, 'C'):
            section_c(cl)
        if only in (None, 'D'):
            section_d(cl)
        if only in (None, 'E'):
            section_e(cl)
    finally:
        cl.close()
    print('')
    print('=' * 94)
    if FAILS:
        print('%s CHECK(S) DIFFER — each is printed above with both numbers' % len(FAILS))
        for x in FAILS:
            print('   %s' % x)
    else:
        print('EVERY CHECK AGREES')
    print('=' * 94)


if __name__ == '__main__':
    main()
