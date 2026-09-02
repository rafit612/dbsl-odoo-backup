#!/usr/bin/env python3
"""Pull the mother software's data-entry LIST views to CSV.

These are the screens the staff actually work in — plots, flats, agents,
customers, sales, money receipts, vouchers, chart of accounts. They are a
different view of the data from the reports in harvest.py: the reports
aggregate money, these list the records themselves, which is what a
record-count cross-check needs.

Two delivery mechanisms, both handled:

* Most lists render **every row inline** in an iframe page and let a
  client-side DataTable paginate them in the browser. The "Show 50 entries /
  Next" control is therefore cosmetic — fetching the iframe URL once returns
  the complete set, 2,781 customers included.
* `mrentry` is different: it pages **server-side** through a JSON endpoint
  (`getCollectionList`, 10 per page), so that one is walked page by page until
  the reported total is reached.

Each row's Show/Edit button carries the record's own URL. Those are kept in a
`detail_url` column rather than followed — one request per record would be
tens of thousands of round trips, and the list columns already carry what a
cross-check needs.
"""
import csv, html as htmllib, json, os, re, subprocess, sys, time

BASE = 'https://a2zbusinesssolution.org'
OUT = 'reports'
os.makedirs(OUT, exist_ok=True)

# Every list tab worth having, and the file it becomes.
LISTS = [
    ('agent/customerlist',                'list__agents.csv'),
    ('items/itemlist',                    'list__plots_unsold.csv'),
    ('items/solditemlist',                'list__plots_sold.csv'),
    ('customers/customerlist/Confirmed',  'list__customers_confirmed.csv'),
    ('customers/customerlist/Created',    'list__customers_unconfirmed.csv'),
    ('sales/customerlist/Confirmed',      'list__flatsales_confirmed.csv'),
    ('sales/customerlist/Created',        'list__flatsales_unconfirmed.csv'),
    ('glchart/glchartlist',               'list__chart_of_accounts.csv'),
    ('glchart/glchartsublist',            'list__sub_accounts.csv'),
    ('gljvvou/voucherlist',               'list__journal_vouchers.csv'),
    ('glpayvou/voucherlist',              'list__payment_vouchers.csv'),
    ('glrcptvou/voucherlist',             'list__receipt_vouchers.csv'),
    ('installmentcollection/inslist/Created',  'list__collections_unconfirmed.csv'),
    ('installmentcollection/checkList',   'list__cheques_unconfirmed.csv'),
    ('installmentcollection/collected',   'list__collections_collected.csv'),
    ('flats/flatlist',                    'list__flats.csv'),
]


def get(url, tries=3):
    for i in range(tries):
        r = subprocess.run(['curl', '-s', '-b', 'cookies.txt', '-c', 'cookies.txt',
                            '-L', '--max-time', '600', BASE + '/' + url],
                           capture_output=True, text=True)
        if r.stdout:
            return r.stdout
        time.sleep(2)
    return ''


def cell_text(td):
    """A cell's text, and the href of any button it holds."""
    link = re.search(r'href="([^"]+)"', td)
    txt = re.sub(r'<br\s*/?>', ' ', td, flags=re.I)
    txt = re.sub(r'<[^>]+>', '', txt)
    txt = htmllib.unescape(txt).replace('\xa0', ' ').strip()
    return txt, (link.group(1) if link else '')


def table_to_rows(page):
    """Header + body of the first real table, with detail URLs kept."""
    heads = []
    m = re.search(r'<thead[^>]*>(.*?)</thead>', page, re.S | re.I)
    if m:
        heads = [cell_text(c)[0] for c in
                 re.findall(r'<th[^>]*>(.*?)</th>', m.group(1), re.S | re.I)]
    rows = []
    body = re.search(r'<tbody[^>]*>(.*?)</tbody>', page, re.S | re.I)
    scope = body.group(1) if body else page
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', scope, re.S | re.I):
        tds = re.findall(r'<td[^>]*>(.*?)</td>', tr, re.S | re.I)
        if not tds:
            continue
        vals, url = [], ''
        for td in tds:
            t, h = cell_text(td)
            if h and h.startswith('http'):
                url = h
                if t.lower() in ('show', 'edit', 'print invoice', ''):
                    continue        # the button itself carries no data
            vals.append(t)
        if any(vals):
            rows.append(vals + [url])
    if heads:
        heads = [h for h in heads if h.strip()] + ['detail_url']
    return heads, rows


def money_receipts():
    """mrentry pages server-side through JSON — walk it to the end."""
    page, limit, out, total = 1, 100, [], None
    while True:
        r = subprocess.run(['curl', '-s', '-b', 'cookies.txt', '-X', 'POST',
                            BASE + '/mrentry/getCollectionList', '--max-time', '300',
                            '-d', 'searchkey=', '-d', 'page=%d' % page,
                            '-d', 'limit=%d' % limit], capture_output=True, text=True)
        try:
            d = json.loads(r.stdout)
        except ValueError:
            break
        rows = d.get('data') or []
        out += rows
        total = d.get('totalRecords', total)
        if page >= int(d.get('totalPages') or 1) or not rows:
            break
        page += 1
    return out, total


def main():
    print('%-42s %8s  %s' % ('LIST', 'ROWS', 'FILE'))
    print('-' * 90)
    for path, name in LISTS:
        heads, rows = table_to_rows(get(path))
        with open(os.path.join(OUT, name), 'w', newline='', encoding='utf-8') as fh:
            w = csv.writer(fh)
            if heads:
                w.writerow(heads)
            w.writerows(rows)
        print('%-42s %8s  %s' % (path, '{:,}'.format(len(rows)), name))

    rows, total = money_receipts()
    if rows:
        keys = list(rows[0].keys())
        with open(os.path.join(OUT, 'list__money_receipts.csv'), 'w',
                  newline='', encoding='utf-8') as fh:
            w = csv.DictWriter(fh, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
    print('%-42s %8s  %s' % ('mrentry/getCollectionList (paged)',
                             '{:,}'.format(len(rows)), 'list__money_receipts.csv'))
    if total is not None and len(rows) != int(total):
        print('   NOTE: the endpoint reports %s records, %s came back'
              % (total, len(rows)))


if __name__ == '__main__':
    main()
