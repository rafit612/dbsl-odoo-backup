#!/usr/bin/env python3
"""Follow every list row's Show / Edit / Print-Invoice link and save what it says.

`harvest_lists.py` deliberately stopped at the list: it kept each row's
`detail_url` in a column and did not follow it, because one request per record
is ~100,000 round trips. That was the right call for a record-count check, and
the wrong one for this: the detail pages carry fields the list columns never
show. The customer detail page alone exposes `xagent1..xagent5` /
`xpert1..xpert5` — the multi-agent commission split, which 2,688 of 2,817
customers have and no list column mentions.

Uses Scrapling (github.com/D4Vinci/Scrapling) rather than curl: it keeps the
PHP session across requests by itself, impersonates a real browser TLS
fingerprint, and parses in the same call, so a page is one line instead of a
subprocess plus a regex.

Everything here is a GET of a page a logged-in admin can already open. It reads;
it never posts a change.

    python3 harvest_details.py                  every kind, resuming
    python3 harvest_details.py customers        just one kind
    python3 harvest_details.py --limit 200      stop early (sampling)
    python3 harvest_details.py --workers 8      fetch 8 at a time

Resumable: each kind writes `details/<kind>.csv` and re-reads it on start, so a
killed run continues where it stopped rather than starting over.
"""
import csv, os, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scrapling.fetchers import FetcherSession

BASE = 'https://a2zbusinesssolution.org'
LOGIN = ('rajib@dotbdsolutions.com', '134567')
LISTS = 'reports'
OUT = 'details'
os.makedirs(OUT, exist_ok=True)

# The application renders a record in one of three shapes, and reading the
# wrong one silently yields nothing:
#
#   form     the record IS a filled-in form (customers)
#   voucher  a small form header PLUS a table of GL lines — the lines are the
#            point, and they are not form inputs; reading only the inputs gives
#            xprime/xprimecr = 0.00 on every voucher, which looks like data and
#            is not
#   receipt  a printed receipt: no inputs at all, just label:value cells
#
# Two of these lists carry a `detail_url` COLUMN that is empty on every row:
# their Show button is not a plain href, so the list harvest had nothing to
# record. The page still exists and still opens — the trailing number in the
# URL is only a cache-buster, and any value works — so those kinds build the
# URL from the voucher number instead. `url_from` does that when set.
#
# kind -> (list csv, key column, url column, shape, url_from or None)
KINDS = {
    'customers':    ('list__customers_confirmed.csv',   'Customer No',    'detail_url', 'form',    None),
    # The flat-sales list's own Show link, /sales/showentry/<code>/<token>,
    # returns HTTP 500 for every record on the live site — an application
    # fault, not a scraping one. The same records open fine through the
    # customer route, which is the same form with the same fields, so this
    # ignores the broken link and uses the door that works.
    'sales':        ('list__flatsales_confirmed.csv',   'Customer No',    '_none_',     'form',
                     BASE + '/customers/showcustomer/%s/1'),
    'jvouchers':    ('list__journal_vouchers.csv',      'Voucher No',     'detail_url', 'voucher', None),
    'payvouchers':  ('list__payment_vouchers.csv',      'Voucher No',     'detail_url', 'voucher',
                     BASE + '/glpayvou/showentry/%s/1'),
    'rcptvouchers': ('list__receipt_vouchers.csv',      'Voucher No',     'detail_url', 'voucher',
                     BASE + '/glrcptvou/showentry/%s/1'),
    'collections':  ('list__collections_collected.csv', 'Installment No', 'detail_url', 'receipt', None),
}


def fields(page):
    """Every named form value on a detail page, plus any selected option.

    The application renders a record as a filled-in form, not as a table, so
    the record IS the form values. Empty ones are dropped: a blank input is
    the app's default, not something the record says.
    """
    got = {}
    for inp in page.css('input'):
        n = inp.attrib.get('name')
        v = (inp.attrib.get('value') or '').strip()
        if n and v and n not in got:
            got[n] = v
    for sel in page.css('select'):
        n = sel.attrib.get('name')
        if not n or n in got:
            continue
        chosen = [(o.text or '').strip() for o in sel.css('option[selected]')]
        if chosen and chosen[0]:
            got[n] = chosen[0]
    for ta in page.css('textarea'):
        n = ta.attrib.get('name')
        v = (ta.text or '').strip()
        if n and v and n not in got:
            got[n] = v
    return got


def cells(row):
    # Collapse whitespace: these cells carry hard newlines inside labels
    # ("Receipt No\n:"), which would otherwise become part of the column name.
    return [' '.join((c.get_all_text(strip=True) or '').split())
            for c in row.css('th,td')]


def voucher_lines(page):
    """The voucher header, then ONE RECORD PER GL LINE.

    A voucher is only worth harvesting for its lines: account, sub-account,
    debit and credit. Those live in a table, so the form-field reader returns
    a header with zero amounts on it. One row per line is also the shape
    `gldetail` and Odoo's `account_move_line` are in, which is what makes the
    three comparable at all.
    """
    head = fields(page)
    head.pop('xprime', None)      # always 0.00 on this page — the real
    head.pop('xprimecr', None)    # amounts are per line, in the table below
    head.pop('xrow', None)
    out = []
    for t in page.css('table'):
        rows = t.css('tr')
        if not rows:
            continue
        hdr = [c.lower() for c in cells(rows[0])]
        if not ('account' in hdr and any('dr' in c for c in hdr)):
            continue
        for r in rows[1:]:
            c = cells(r)
            if len(c) < 7 or not c[1]:
                continue
            rec = dict(head)
            rec.update({'line_sl': c[0], 'account': c[1], 'account_name': c[2],
                        'sub_account': c[3], 'sub_account_name': c[4],
                        'debit': c[5], 'credit': c[6]})
            out.append(rec)
    return out or ([head] if head else [])


def receipt_pairs(page):
    """A printed receipt: label:value cells, read pairwise across every table."""
    got = {}
    for t in page.css('table'):
        for r in t.css('tr'):
            c = cells(r)
            for i in range(0, len(c) - 1, 2):
                label = c[i].rstrip(':').strip().rstrip(':').strip()
                value = c[i + 1].strip()
                # A label is short, wordy, and carries no record data of its
                # own. The letterhead cell ends "...Serial: #00001", which
                # without this test becomes a NEW COLUMN on every single
                # receipt — 24,413 one-row columns instead of one.
                if (label and value and 2 < len(label) < 34
                        and '#' not in label
                        and not any(ch.isdigit() for ch in label)
                        and label not in got):
                    got[label] = value
    return [got] if got else []


def rows_of(kind):
    listfile, keycol, urlcol, _shape, url_from = KINDS[kind]
    path = os.path.join(LISTS, listfile)
    if not os.path.exists(path):
        print('%-12s no list file %s' % (kind, listfile))
        return []
    out = []
    with open(path, newline='', encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            key = (r.get(keycol) or '').strip() if keycol else ''
            url = (r.get(urlcol) or '').strip()
            if not url and url_from and key:
                url = url_from % key
            if not url:
                continue
            if not key:
                key = url.rsplit('/', 1)[-1]
            out.append((key, url))
    return out


def done_keys(kind):
    """What has already been fetched, keyed on the URL — never on `_key`.

    `_key` is a business identifier and several of these are NOT unique: the
    collections list has 24,413 rows carrying only 1,638 distinct installment
    numbers, because one installment is paid many times (`INS-000129` appears
    74 times). Resuming on that key would treat 74 different receipts as one
    already-fetched record and skip 73 of them, silently — 22,775 of 24,413
    receipts quietly missing, with the run reporting success.

    The detail URL is one per record by construction, so it is the safe key.
    `_key` stays in the file because it is what a human reads.
    """
    path = os.path.join(OUT, '%s.csv' % kind)
    if not os.path.exists(path):
        return set(), []
    with open(path, newline='', encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh))
    return {r.get('_url') for r in rows if r.get('_url')}, rows


EXTRACT = {'form': lambda p: ([fields(p)] if fields(p) else []),
           'voucher': voucher_lines,
           'receipt': receipt_pairs}


def harvest(session, kind, limit=0, workers=1):
    """Fetch every outstanding detail page for one kind.

    `workers` > 1 fetches in parallel. The bottleneck is the application, not
    this end: a collection receipt takes about half a second because the page
    recomputes that customer's whole installment history on every request. That
    is server CPU, and separate requests land on separate PHP workers, so N
    connections give close to N times the throughput.

    Each thread gets its OWN logged-in session (`threading.local`). Sharing one
    session across threads would interleave writes to the same cookie jar and
    connection pool, which is how a scraper starts silently returning another
    request's page.

    Be deliberate about the number: this is the client's production server and
    every worker is real load on it.
    """
    shape = KINDS[kind][3]
    todo = rows_of(kind)
    if not todo:
        # Returning quietly here is how payvouchers and rcptvouchers were
        # skipped for a whole run without one line of output saying so.
        print('%-12s nothing to fetch — the list has no usable detail link' % kind)
        return
    have, kept = done_keys(kind)
    todo = [(k, u) for k, u in todo if u not in have]
    if limit:
        todo = todo[:limit]
    print('%-12s %6d to fetch (%d already fetched, %d workers)'
          % (kind, len(todo), len(have), workers))
    if not todo:
        return

    path = os.path.join(OUT, '%s.csv' % kind)
    t0 = time.time()
    lock = threading.Lock()
    state = {'done': 0, 'failed': 0}
    local = threading.local()

    def session_for():
        if getattr(local, 'session', None) is None:
            sess = FetcherSession(impersonate='chrome136').__enter__()
            sess.post(BASE + '/login/run/100',
                      data={'login': LOGIN[0], 'password': LOGIN[1]})
            local.session = sess
        return local.session

    def fetch(item):
        key, url = item
        try:
            page = (session_for() if workers > 1 else session).get(url)
            if page.status != 200:
                return None
            recs = EXTRACT[shape](page)
            if not recs:
                return None
            for rec in recs:
                rec['_key'] = key
                rec['_url'] = url
            return recs
        except Exception as exc:
            with lock:
                if state['failed'] < 3:
                    print('   %s: %s' % (key, str(exc)[:70]))
            return None

    def absorb(recs, i):
        with lock:
            if recs is None:
                state['failed'] += 1
            else:
                kept.extend(recs)
            state['done'] += 1
            n = state['done']
            # Write through periodically so a kill costs at most the last
            # block, not the whole run.
            if n % 500 == 0 or n == len(todo):
                write(path, kept)
                rate = n / max(time.time() - t0, 0.001)
                print('   %6d / %-6d  %5.1f/s  eta %5.1f min  failed %d'
                      % (n, len(todo), rate,
                         (len(todo) - n) / max(rate, .001) / 60, state['failed']),
                      flush=True)

    if workers > 1:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for i, recs in enumerate(pool.map(fetch, todo)):
                absorb(recs, i)
    else:
        for i, item in enumerate(todo):
            absorb(fetch(item), i)

    write(path, kept)
    print('   %s: %d records, %d failed' % (kind, len(kept), state['failed']))


def write(path, rows):
    """Rewrite the file atomically.

    Writing in place truncates it first, so anything reading it mid-write sees
    a half file — and a kill at that moment leaves a half file on disk, which
    `done_keys` then treats as everything fetched so far. The lost records are
    never re-requested and nothing says so. Writing to a temp file and renaming
    means the path always points at a complete file.
    """
    cols, seen = [], set()
    for r in rows:
        for k in r:
            if k not in seen:
                seen.add(k)
                cols.append(k)
    cols = ['_key', '_url'] + [c for c in cols if c not in ('_key', '_url')]
    tmp = path + '.tmp'
    with open(tmp, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def main():
    argv = sys.argv[1:]
    limit, workers, kinds = 0, 1, []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith('--limit') or a.startswith('--workers'):
            name = 'limit' if a.startswith('--limit') else 'workers'
            if '=' in a:
                value = int(a.split('=', 1)[1])
            else:
                value = int(argv[i + 1])
                i += 1      # the value is consumed here, not left to be read as a kind
            if name == 'limit':
                limit = value
            else:
                workers = value
        else:
            kinds.append(a)
        i += 1
    kinds = kinds or list(KINDS)
    with FetcherSession(impersonate='chrome136') as s:
        r = s.post(BASE + '/login/run/100',
                   data={'login': LOGIN[0], 'password': LOGIN[1]})
        if 'login' in str(r.url):
            raise SystemExit('login failed')
        print('logged in as %s' % LOGIN[0])
        for kind in kinds:
            if kind not in KINDS:
                print('unknown kind %r — known: %s' % (kind, ', '.join(KINDS)))
                continue
            harvest(s, kind, limit, workers)


if __name__ == '__main__':
    main()
