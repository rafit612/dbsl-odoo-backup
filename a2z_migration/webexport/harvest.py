#!/usr/bin/env python3
"""Pull every A2Z report that a date range alone can drive, and save it as CSV.

The reports render HTML tables, not downloads — there is no export button
anywhere in the application. So each one is POSTed with the widest possible
date range and its table is converted to CSV, header row included.

Reports that need one entity per run (a ledger per account, a commission
report per agent) are NOT run here: there are 227 accounts and 720 agents, and
sweeping them is a separate, much longer job. `blank_ok` marks the reports
where an empty entity parameter means "everything", which the application
accepts for most of the sales reports.
"""
import csv, html, json, os, re, subprocess, sys

BASE = 'https://a2zbusinesssolution.org'
OUT = 'reports'
FROM, TO = '01/01/2015', '01/09/2026'

os.makedirs(OUT, exist_ok=True)
forms = json.load(open('report_forms.json'))

# What to put in each parameter. Empty string means "all" wherever the
# application accepts it; the ones that genuinely need a single entity are
# skipped rather than guessed at.
FILL = {
    'xfdate': FROM, 'xtdate': TO,
    'xsite': '', 'xshort': '', 'xcustype': '', 'xorg': '',
    'xagent': '', 'xcus': '', 'xsup': '',
    'xacc': '', 'xaccdesc': '', 'xaccsub': '', 'xaccsubdesc': '',
    'xper': '', 'xyear': '',
}
# A ledger with no account, or a customer ledger with no customer, returns
# nothing useful — those need the per-entity sweep instead.
NEEDS_ENTITY = {'gl:ledger', 'gl:subledger', 'gl:customerledger',
                'gl:supplierledger', 'gl:daybook', 'sales:cusinstallment'}


def post(action, params):
    cmd = ['curl', '-s', '-b', 'cookies.txt', '-c', 'cookies.txt',
           '--max-time', '600', BASE + action]
    for k, v in params.items():
        cmd += ['--data-urlencode', '%s=%s' % (k, v)]
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def to_rows(page):
    """Every <tr> in the page as a list of cell strings."""
    rows = []
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', page, re.S | re.I):
        cells = re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', tr, re.S | re.I)
        if not cells:
            continue
        clean = []
        for c in cells:
            c = re.sub(r'<br\s*/?>', ' ', c, flags=re.I)
            c = re.sub(r'<[^>]+>', '', c)
            clean.append(html.unescape(c).replace('\xa0', ' ').strip())
        if any(clean):
            rows.append(clean)
    return rows


def main():
    only = sys.argv[1:] or None
    summary = []
    for key, spec in forms.items():
        if only and not any(o in key for o in only):
            continue
        if not spec['action']:
            summary.append((key, 'no form', 0))
            continue
        if key in NEEDS_ENTITY:
            summary.append((key, 'needs one entity per run — skipped', 0))
            continue
        params = {p: FILL.get(p, '') for p in spec['params']}
        page = post(spec['action'], params)
        rows = to_rows(page)
        name = key.replace(':', '__').replace(' ', '_') + '.csv'
        path = os.path.join(OUT, name)
        with open(path, 'w', newline='', encoding='utf-8') as fh:
            csv.writer(fh).writerows(rows)
        summary.append((key, name, len(rows)))
        print('%-34s %6d rows  -> %s' % (key, len(rows), name))

    print('')
    print('%-34s %s' % ('REPORT', 'ROWS'))
    for key, name, n in summary:
        print('%-34s %6s  %s' % (key, n if n else '', '' if n else name))


if __name__ == '__main__':
    main()
