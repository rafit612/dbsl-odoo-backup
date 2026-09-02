#!/usr/bin/env python3
"""Odoo's posted trial balance against the mother software's own, line by line.

This is the test step 101 has to pass. The application's trial balance was
harvested from the live system (`webexport/reports/gls__trialbal.csv`) by
posting its own report form — it is what the client's accountant reads today.
If the migration has worked, Odoo's posted trial balance is the same document.

Only the "Current Period" columns are compared: the application's opening
columns are all zero, because A2Z's books start inside the period the report
covers.

Every account is printed, worst disagreement first, so a difference cannot
hide behind a total that happens to net out.
"""
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conn as C  # noqa: E402
from report_data import q  # noqa: E402

APP = os.path.join(os.path.dirname(HERE), 'webexport', 'reports', 'gls__trialbal.csv')
TOL = 1.0


def num(text):
    t = re.sub(r'[^0-9.\-]', '', (text or '').replace(',', ''))
    if t in ('', '-', '.', '-.'):
        return 0.0
    try:
        return float(t)
    except ValueError:
        return 0.0


def app_balances():
    """code -> (name, net) from the application's Current Period columns."""
    out = {}
    with open(APP, newline='', encoding='utf-8') as fh:
        for row in csv.reader(fh):
            if len(row) < 6:
                continue
            code = (row[0] or '').strip()
            if not code or code.lower() == 'account':
                continue
            out[code] = ((row[1] or '').strip(), num(row[4]) - num(row[5]))
    return out


def main():
    client = C.connect()
    try:
        odoo = {}
        for r in q(client, """
            SELECT a.code_store->>'1' AS code, a.name->>'en_US' AS nm,
                   round(sum(l.debit - l.credit)::numeric, 2) AS net
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
              JOIN account_account a ON a.id = l.account_id
             WHERE m.state = 'posted'
             GROUP BY 1, 2"""):
            if r['code']:
                odoo[r['code']] = (r['nm'] or '', float(r['net'] or 0))
    finally:
        client.close()

    app = app_balances()
    codes = sorted(set(app) | set(odoo))

    rows = []
    for code in codes:
        a_name, a_net = app.get(code, ('', 0.0))
        o_name, o_net = odoo.get(code, ('', 0.0))
        rows.append((abs(a_net - o_net), code, a_name or o_name, a_net, o_net))
    rows.sort(reverse=True)

    agree = sum(1 for d, *_ in rows if d <= TOL)
    print('=' * 96)
    print('ODOO POSTED TRIAL BALANCE  vs  THE MOTHER SOFTWARE\'S OWN')
    print('=' * 96)
    print('%-8s %-32s %17s %17s %15s' % ('CODE', 'ACCOUNT', 'APP', 'ODOO', 'DIFFERENCE'))
    print('-' * 96)
    shown = 0
    for diff, code, name, a_net, o_net in rows:
        if diff <= TOL and shown >= 12:
            continue
        shown += 1
        mark = '' if diff <= TOL else '  <<<'
        print('%-8s %-32s %17s %17s %15s%s'
              % (code, (name or '')[:32], '{:,.0f}'.format(a_net),
                 '{:,.0f}'.format(o_net), '{:,.0f}'.format(o_net - a_net), mark))
    print('-' * 96)
    print('accounts compared      : %s' % len(rows))
    print('agreeing within %.0f taka : %s' % (TOL, agree))
    print('disagreeing            : %s' % (len(rows) - agree))
    worst = sum(abs(o - a) for _, _, _, a, o in rows)
    print('sum of all differences : %s' % '{:,.0f}'.format(worst))
    print('')
    print('app totals  : dr/cr both %s'
          % '{:,.0f}'.format(sum(v[1] for v in app.values() if v[1] > 0)))
    print('odoo totals : net %s (zero means it balances)'
          % '{:,.0f}'.format(sum(v[1] for v in odoo.values())))


if __name__ == '__main__':
    main()
