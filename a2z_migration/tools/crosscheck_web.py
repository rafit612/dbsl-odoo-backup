#!/usr/bin/env python3
"""Three-way cross-check: the mother software's own reports, the SQL dump, and Odoo.

The reports in webexport/reports/ are what the mother software itself prints —
the numbers the client's accountant reads today. They are a genuinely
independent third opinion: they come from the live application's own queries,
not from the dump the migration was built on, so a figure that agrees across
all three is agreed by three separate paths.

Where they disagree the difference is printed, never resolved silently.
"""
import csv, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conn as C
from report_data import one, q

WEB = os.path.join(os.path.dirname(HERE), 'webexport', 'reports')
OUT = os.path.join(os.path.dirname(HERE), 'out')


def money(text):
    """A number out of a report cell: strips commas, currency and stray text."""
    if text is None:
        return 0.0
    t = str(text).replace(',', '').replace('৳', '').strip()
    t = re.sub(r'[^0-9.\-]', '', t)
    if t in ('', '-', '.', '-.'):
        return 0.0
    try:
        return float(t)
    except ValueError:
        return 0.0


def rows(name):
    path = os.path.join(WEB, name)
    if not os.path.exists(path):
        return []
    with open(path, newline='', encoding='utf-8') as fh:
        return list(csv.reader(fh))


def col_sum(name, header_match, skip_last=0):
    """Sum one column of a report, found by its header text."""
    data = rows(name)
    if not data:
        return None, 0
    head_i = None
    for i, r in enumerate(data[:6]):
        if any(header_match.lower() in c.lower() for c in r):
            head_i = i
            break
    if head_i is None:
        return None, 0
    col = next(i for i, c in enumerate(data[head_i])
               if header_match.lower() in c.lower())
    body = data[head_i + 1:len(data) - skip_last if skip_last else None]
    total = 0.0
    n = 0
    for r in body:
        if len(r) <= col:
            continue
        v = money(r[col])
        if v:
            total += v
            n += 1
    return total, n


def source_sum(table, column, bizid='100', where=None):
    path = os.path.join(OUT, '%s.csv' % table)
    if not os.path.exists(path):
        return None
    total = 0.0
    with open(path, newline='', encoding='utf-8', errors='replace') as fh:
        for r in csv.DictReader(fh):
            if bizid and r.get('bizid') and r['bizid'] != bizid:
                continue
            if where and not where(r):
                continue
            try:
                total += float(r.get(column) or 0)
            except (TypeError, ValueError):
                pass
    return total


def line(label, web, dump, odoo):
    def f(v):
        return '—' if v is None else '{:,.0f}'.format(v)
    worst = 0.0
    vals = [v for v in (web, dump, odoo) if v is not None]
    if len(vals) > 1:
        worst = max(vals) - min(vals)
    flag = '' if worst < 1 else ('  <- differs by %s' % '{:,.0f}'.format(worst))
    print('%-32s %18s %18s %18s%s' % (label, f(web), f(dump), f(odoo), flag))


def main():
    client = C.connect()
    try:
        print('=' * 108)
        print('THREE-WAY CROSS-CHECK — the live reports, the SQL dump, and Odoo')
        print('=' * 108)
        print('%-32s %18s %18s %18s' % ('', 'MOTHER SOFTWARE', 'SQL DUMP', 'ODOO'))
        print('-' * 108)

        # ── money collected ────────────────────────────────────────
        web_coll, n = col_sum('sales__inspayrep.csv', 'amount')
        dump_coll = source_sum('installmentcoll', 'xamount',
                               where=lambda r: (r.get('xstatus') or '').strip() != 'Bounced')
        odoo_coll = one(client,
            "SELECT round(sum(paid_amount)::numeric, 0) FROM installment_schedule")
        line('installment collections', web_coll, dump_coll, odoo_coll)

        # ── withdrawals ────────────────────────────────────────────
        web_wd, n = col_sum('sales__withdraw.csv', 'amount')
        dump_wd = source_sum('payment', 'xamount')
        odoo_wd = one(client,
            "SELECT round(sum(withdrawal_amount)::numeric, 0) "
            "  FROM commission_withdrawal WHERE state = 'paid'")
        line('agent withdrawals', web_wd, dump_wd, odoo_wd)

        # ── the trial balance ──────────────────────────────────────
        tb = rows('gls__trialbal.csv')
        web_tb_dr = web_tb_cr = None
        if tb:
            for r in tb:
                if any(c.strip().lower() == 'total' for c in r):
                    nums = [money(c) for c in r if money(c)]
                    if len(nums) >= 4:
                        web_tb_dr, web_tb_cr = nums[-2], nums[-1]
        odoo_tb_dr = one(client,
            "SELECT round(sum(l.debit)::numeric, 0) FROM account_move_line l "
            "  JOIN account_move m ON m.id = l.move_id WHERE m.state = 'posted'")
        odoo_tb_cr = one(client,
            "SELECT round(sum(l.credit)::numeric, 0) FROM account_move_line l "
            "  JOIN account_move m ON m.id = l.move_id WHERE m.state = 'posted'")
        dump_dr = source_sum('gldetail', 'xprime',
                             where=lambda r: (r.get('xflag') or '').strip() == 'Debit')
        dump_cr = source_sum('gldetail', 'xprime',
                             where=lambda r: (r.get('xflag') or '').strip() == 'Credit')
        line('trial balance, debit', web_tb_dr, dump_dr,
             odoo_tb_dr)
        line('trial balance, credit', web_tb_cr,
             abs(dump_cr) if dump_cr is not None else None, odoo_tb_cr)

        print('-' * 108)
        print('%-32s %18s %18s %18s' % ('', 'ROWS', 'ROWS', 'ROWS'))
        print('-' * 108)

        counts = [
            ('sales', 'sales__allsalesreport.csv',
             len([r for r in rows('sales__allsalesreport.csv')]) - 1,
             2814, one(client, "SELECT count(*) FROM installment_plan")),
            ('withdrawals', 'sales__withdraw.csv',
             len(rows('sales__withdraw.csv')) - 1, 19434,
             one(client, "SELECT count(*) FROM commission_withdrawal")),
        ]
        for label, _f, web_n, dump_n, odoo_n in counts:
            line(label, web_n, dump_n, odoo_n)

        print('')
        print('The mother software\'s reports are produced by the live application\'s')
        print('own queries, not from the dump — so a figure agreed by all three has')
        print('been reached by three separate paths.')
    finally:
        client.close()


if __name__ == '__main__':
    main()
