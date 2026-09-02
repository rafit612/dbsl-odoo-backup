#!/usr/bin/env python3
"""Pull the vouchers that exist in the live application but not in the dump.

The dump was taken 31 August 2026 and the business kept working. These are the
entries keyed since — real transactions the migration has never seen. Each
one's detail page carries its full double-entry lines, so they can be imported
into Odoo exactly like the 48,553 that came from the dump.
"""
import csv, html as H, json, os, re, subprocess, sys

BASE = 'https://a2zbusinesssolution.org'
sys.path.insert(0, '../tools')
import conn as C
from report_data import q

LIST = 'reports/list__journal_vouchers.csv'
OUT_H = 'reports/delta__voucher_headers.csv'
OUT_L = 'reports/delta__voucher_lines.csv'


def cells(tr):
    out = []
    for td in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', tr, re.S | re.I):
        t = re.sub(r'<[^>]+>', '', td)
        out.append(H.unescape(t).replace('\xa0', ' ').strip())
    return out


def detail(url):
    r = subprocess.run(['curl', '-s', '-b', 'cookies.txt', '-L', '--max-time', '180', url],
                       capture_output=True, text=True)
    rows = [cells(tr) for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', r.stdout, re.S | re.I)]
    # the line table: Sl | Account | Description | Sub | SubDesc | Dr | Cr | Edit
    out = []
    for c in rows:
        if len(c) >= 7 and c[0].isdigit():
            out.append({'sl': c[0], 'account': c[1], 'account_desc': c[2],
                        'sub_account': c[3], 'sub_desc': c[4],
                        'debit': c[5], 'credit': c[6]})
    return out


def main():
    client = C.connect()
    try:
        in_odoo = {r['name'][5:] for r in q(client,
            "SELECT name FROM ir_model_data WHERE module='a2z' "
            "AND model='account.move' AND name LIKE 'move_%'")}
    finally:
        client.close()

    live = list(csv.DictReader(open(LIST, newline='', encoding='utf-8')))
    missing = [r for r in live if (r.get('Voucher No') or '').strip()
               and (r.get('Voucher No') or '').strip() not in in_odoo]
    print('vouchers in the live app that Odoo does not have:', len(missing))

    headers, lines = [], []
    for i, r in enumerate(missing, 1):
        v = r['Voucher No'].strip()
        ls = detail(r.get('detail_url') or '')
        dr = sum(float((l['debit'] or '0').replace(',', '') or 0) for l in ls)
        cr = sum(float((l['credit'] or '0').replace(',', '') or 0) for l in ls)
        headers.append({'voucher': v, 'date': r.get('Date'),
                        'doctype': r.get('Document Type'),
                        'narration': r.get('Narration'),
                        'lines': len(ls), 'debit': round(dr, 2), 'credit': round(cr, 2),
                        'balanced': 'yes' if abs(dr - cr) < 0.01 else 'NO'})
        for l in ls:
            l['voucher'] = v
            lines.append(l)
        if i % 20 == 0:
            print('  %d/%d' % (i, len(missing)), flush=True)

    with open(OUT_H, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(headers[0].keys()))
        w.writeheader(); w.writerows(headers)
    with open(OUT_L, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=['voucher', 'sl', 'account', 'account_desc',
                                           'sub_account', 'sub_desc', 'debit', 'credit'])
        w.writeheader(); w.writerows(lines)

    bad = [h for h in headers if h['balanced'] == 'NO']
    nolines = [h for h in headers if h['lines'] == 0]
    print('')
    print('headers written : %s -> %s' % (len(headers), OUT_H))
    print('lines written   : %s -> %s' % (len(lines), OUT_L))
    print('unbalanced      : %s' % len(bad))
    print('no lines at all : %s' % len(nolines))
    print('total debit     : %s' % '{:,.2f}'.format(sum(h['debit'] for h in headers)))
    for h in bad[:5]:
        print('   %s dr %s cr %s' % (h['voucher'], h['debit'], h['credit']))


if __name__ == '__main__':
    main()
