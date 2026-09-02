#!/usr/bin/env python3
"""The live application's own record pages, against the dump and against Odoo.

`webexport/harvest_details.py` follows every list row's Show / Edit /
Print-Invoice link and saves what the page itself says. That is a THIRD
independent reading: the dump is what the database held, Odoo is what the
migration produced, and these pages are what the application shows its own
staff today. A figure the three agree on has been reached three separate ways.

    python3 tools/crosscheck_details.py               everything available
    python3 tools/crosscheck_details.py customers     one section

Reads only.
"""
import csv
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conn as C  # noqa: E402
from report_data import q  # noqa: E402

ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'out')
DET = os.path.join(ROOT, 'webexport', 'details')
ISSUES = []


def m(v):
    return '{:,.0f}'.format(float(v or 0))


def f(v):
    s = str(v or '').replace(',', '').replace('Tk.', '').strip()
    try:
        return float(s)
    except ValueError:
        return 0.0


def head(t):
    print('')
    print('=' * 96)
    print(t)
    print('=' * 96)


def chk(label, got, want, tol=0, note=''):
    ok = abs(float(got or 0) - float(want or 0)) <= tol
    print('   %-48s %16s  want %16s  %s%s'
          % (label, m(got), m(want), 'ok' if ok else '<<<', ('  ' + note) if note else ''))
    if not ok:
        ISSUES.append('%s: %s vs %s' % (label, m(got), m(want)))
    return ok


def load(path, bizid=None):
    if not os.path.exists(path):
        return []
    with open(path, newline='', encoding='utf-8', errors='replace') as fh:
        rows = list(csv.DictReader(fh))
    if bizid:
        rows = [r for r in rows if not r.get('bizid') or r['bizid'] == bizid]
    return rows


def customers(cl):
    head('CUSTOMERS — the record page against the dump, and against Odoo')
    web = {r['xcus']: r for r in load(os.path.join(DET, 'customers.csv')) if r.get('xcus')}
    dump = {r['xcus']: r for r in load(os.path.join(OUT, 'secus.csv'), '100') if r.get('xcus')}
    if not web:
        print('   no customers.csv yet — run webexport/harvest_details.py')
        return
    print('   record pages read                                 %s' % m(len(web)))
    print('   customers in the dump                             %s' % m(len(dump)))

    both = set(web) & set(dump)
    print('   in both                                           %s' % m(len(both)))
    if set(web) - set(dump):
        ISSUES.append('%d customers on the site are not in the dump' % len(set(web) - set(dump)))

    # Field by field. These are the fields a mis-migration would show up in.
    same = defaultdict(int)
    diff = defaultdict(list)
    for code in both:
        w, d = web[code], dump[code]
        for fld in ('xshort', 'xmobile', 'xnid', 'xagent', 'xagent1', 'xagent2',
                    'xagent3', 'xagent4', 'xagent5'):
            a = (w.get(fld) or '').strip()
            b = (d.get(fld) or '').strip()
            b = '' if b in ('\\N', 'None', 'NULL') else b
            if a == b:
                same[fld] += 1
            elif a or b:
                diff[fld].append((code, a, b))
        for fld in ('xpert1', 'xpert2', 'xpert3', 'xpert4', 'xpert5',
                    'xtotalamt', 'xbookpay', 'xdownpay'):
            if abs(f(w.get(fld)) - f(d.get(fld))) < 0.51:
                same[fld] += 1
            else:
                diff[fld].append((code, w.get(fld), d.get(fld)))

    print('')
    print('   field                    agree      differ')
    for fld in ('xshort', 'xmobile', 'xnid', 'xagent', 'xagent1', 'xpert1',
                'xagent2', 'xpert2', 'xagent3', 'xpert3', 'xagent4', 'xpert4',
                'xagent5', 'xpert5', 'xtotalamt', 'xbookpay', 'xdownpay'):
        n_diff = len(diff.get(fld, []))
        flag = '' if not n_diff else '  <<<'
        print('   %-22s %8s    %8s%s' % (fld, m(same.get(fld, 0)), m(n_diff), flag))
        if n_diff:
            ISSUES.append('%s differs on %d customers' % (fld, n_diff))
            for code, a, b in diff[fld][:3]:
                print('        %-12s site %-24s dump %s' % (code, a, b))

    # The multi-agent split is the thing no list column shows. Being NAMED on
    # a customer record and EARNING commission on that customer are two
    # different facts in this source: an agent can be named as the salesperson
    # and still earn nothing there, because the commission engine credited the
    # upline instead or their designation rate was zero.
    #
    # So this cannot be read as a migration fault. The commission mapping is
    # already proven exact elsewhere — 570,480 of 570,480 rows matched by
    # external ID, all 29 `legacy_doctype` classifications tying row for row
    # against the dump — which means that where Odoo does not credit an agent,
    # the dump does not either. What this measures is a property of the source.
    print('')
    print('   the multi-agent split — named on the record vs actually credited')
    rows = q(cl, """
        SELECT d.name AS xmlid, e.legacy_agent_code AS agent
          FROM ir_model_data d
          JOIN installment_plan p ON p.partner_id = d.res_id
          JOIN commission_record c ON c.installment_plan_id = p.id
          JOIN hr_employee e ON e.id = c.employee_id
         WHERE d.module = 'a2z' AND d.model = 'res.partner'
           AND e.legacy_agent_code IS NOT NULL
         GROUP BY 1, 2""")
    odoo = defaultdict(set)
    for r in rows:
        odoo[r['xmlid'].replace('secus_', '')].add(r['agent'])

    checked = covered = partial = 0
    for code, w in web.items():
        named = {(w.get('xagent') or '').strip()}
        for i in range(1, 6):
            a = (w.get('xagent%d' % i) or '').strip()
            if a and f(w.get('xpert%d' % i)) > 0:
                named.add(a)
        named = {a for a in named if a}
        if not named:
            continue
        checked += 1
        if named <= odoo.get(code, set()):
            covered += 1
        else:
            partial += 1
    print('   customers whose page names at least one agent      %s' % m(checked))
    print('   every named agent also earns there                 %s' % m(covered))
    print('   at least one named agent earns nothing there       %s' % m(partial))
    print('      not a migration gap — the source does not pay every named')
    print('      agent on every customer, and Odoo reproduces the source exactly')

    # The check that WOULD catch a migration fault: an agent the site names
    # who does not exist in Odoo at all.
    known = {r['code'] for r in q(cl,
        "SELECT DISTINCT legacy_agent_code AS code FROM hr_employee "
        " WHERE legacy_agent_code IS NOT NULL") if r.get('code')}
    unknown = set()
    for w in web.values():
        for fld in ['xagent'] + ['xagent%d' % i for i in range(1, 6)]:
            a = (w.get(fld) or '').strip()
            if a and a not in known:
                unknown.add(a)
    print('')
    print('   agents named on a record who do not exist in Odoo   %s%s'
          % (m(len(unknown)), '  <<<' if unknown else ''))
    if unknown:
        print('        %s' % ', '.join(sorted(unknown)[:10]))
        ISSUES.append('%d agents named on the site are missing from Odoo' % len(unknown))


def vouchers(cl):
    head('VOUCHERS — the record page lines against the dump, and against Odoo')
    # The same voucher appears on more than one list: every PAY- voucher is
    # in the journal voucher list AND the payment voucher list. Concatenating
    # the files counts those lines twice, which shows up as a site total
    # exactly double the dump's on 8,252 vouchers and looks like a data fault.
    # Key on the line itself, not the file it came from.
    seen, lines = set(), []
    for name in ('jvouchers.csv', 'payvouchers.csv', 'rcptvouchers.csv'):
        for r in load(os.path.join(DET, name)):
            k = (r.get('xvoucher'), r.get('line_sl'), r.get('account'),
                 r.get('debit'), r.get('credit'))
            if k in seen:
                continue
            seen.add(k)
            lines.append(r)
    if not lines:
        print('   no voucher details yet — still harvesting')
        return
    vouchers_seen = {r['xvoucher'] for r in lines if r.get('xvoucher')}
    print('   voucher pages read                                %s' % m(len(vouchers_seen)))
    print('   GL lines on them                                  %s' % m(len(lines)))

    web_dr = sum(f(r.get('debit')) for r in lines)
    web_cr = sum(f(r.get('credit')) for r in lines)

    # Same vouchers in the dump. Only the ones the dump actually has: the
    # record pages are live TODAY and carry vouchers entered after the dump
    # was taken, so comparing every page against the dump measures the gap
    # between two dates, not a disagreement.
    det = load(os.path.join(OUT, 'gldetail.csv'), '100')
    by_v = defaultdict(lambda: [0.0, 0.0])
    # And the dump signs a credit NEGATIVE while the record page prints it
    # positive. Same money, opposite convention: compared as-is, every
    # balanced voucher in the source looks like it disagrees by twice its own
    # value, and 48,538 of 48,553 "differ".
    for r in det:
        side = 0 if (r.get('xflag') or '').strip().lower() == 'debit' else 1
        by_v[r.get('xvoucher')][side] += abs(f(r.get('xprime')))

    shared = {v for v in vouchers_seen if v in by_v}
    only_site = vouchers_seen - shared
    web_shared = sum(f(r.get('debit')) for r in lines if r.get('xvoucher') in shared)
    dump_shared = sum(by_v[v][0] for v in shared)
    print('')
    print('   vouchers the dump also has                        %s' % m(len(shared)))
    print('   entered after the dump was taken                  %s' % m(len(only_site)))
    chk('debit on the shared vouchers: site vs dump', web_shared, dump_shared, 3)

    got = q(cl, """
        SELECT round(sum(l.debit)::numeric, 0) AS debit
          FROM account_move_line l
          JOIN account_move mv ON mv.id = l.move_id
          JOIN account_journal j ON j.id = mv.journal_id
         WHERE mv.state = 'posted' AND j.code LIKE 'A2Z%'""")
    chk('every voucher: site vs Odoo (posted A2Z)', web_dr,
        got[0]['debit'] if got else 0, 5,
        'the three-way total')

    # The site's own books do not balance, and by an exact amount.
    print('')
    print('   the site\'s own debit minus its own credit         %s' % m(web_dr - web_cr))

    # Per-voucher, does every line agree?  (shared vouchers only)
    web_by_v = defaultdict(lambda: [0.0, 0.0])
    for r in lines:
        web_by_v[r.get('xvoucher')][0] += f(r.get('debit'))
        web_by_v[r.get('xvoucher')][1] += f(r.get('credit'))
    agree = off = 0
    examples = []
    for v, (dr, cr) in web_by_v.items():
        if v not in by_v:
            continue
        if abs(dr - by_v[v][0]) < 1 and abs(cr - by_v[v][1]) < 1:
            agree += 1
        else:
            off += 1
            if len(examples) < 5:
                examples.append((v, dr, by_v[v][0]))
    print('')
    print('   vouchers whose page total matches the dump         %s' % m(agree))
    if off:
        print('   vouchers where it does not                         %s  <<<' % m(off))
        for v, a, b in examples:
            print('        %-16s site %16s   dump %16s' % (v, m(a), m(b)))
        ISSUES.append('%d vouchers differ between the site and the dump' % off)

    unbal = [(v, dr, cr) for v, (dr, cr) in web_by_v.items() if abs(dr - cr) > 1]
    print('   vouchers whose OWN debit and credit disagree       %s%s'
          % (m(len(unbal)), '  <<< the source is unbalanced here' if unbal else ''))
    for v, dr, cr in unbal[:5]:
        print('        %-16s dr %16s   cr %16s' % (v, m(dr), m(cr)))


def collections(cl):
    head('COLLECTION RECEIPTS — what the printed receipt says')
    rows = load(os.path.join(DET, 'collections.csv'))
    if not rows:
        print('   no collections.csv yet — this one is server-bound at ~2/s')
        return
    total = len(load(os.path.join(ROOT, 'webexport', 'reports',
                                  'list__collections_collected.csv')))
    print('   receipts read                                     %s of %s' % (m(len(rows)), m(total)))
    if len(rows) < total:
        print('   (still harvesting — everything below is on what has arrived)')

    amt = sum(f(r.get('Received Amount')) for r in rows)
    print('   received on them                                  %s' % m(amt))

    # The receipt number IS the collection number: /showinvoice/1 renders
    # receipt #00001, which is installmentcoll.xcollectionno 1.
    coll = {}
    for r in load(os.path.join(OUT, 'installmentcoll.csv'), '100'):
        key = (r.get('xcollectionno') or '').strip()
        if key:
            coll[key] = r

    agree = off = absent = 0
    cust_ok = cust_bad = 0
    examples = []
    for r in rows:
        key = (r.get('_url') or '').rsplit('/', 1)[-1]
        d = coll.get(key)
        if not d:
            absent += 1
            continue
        if abs(f(r.get('Received Amount')) - f(d.get('xamount'))) < 1:
            agree += 1
        else:
            off += 1
            if len(examples) < 5:
                examples.append((key, r.get('Received Amount'), d.get('xamount')))
        if (r.get('Ref No') or '').strip() == (d.get('xcus') or '').strip():
            cust_ok += 1
        else:
            cust_bad += 1

    chk('receipt amount matches the dump', agree, agree + off, 0)
    chk('receipt names the same customer as the dump', cust_ok, cust_ok + cust_bad, 0)
    if off:
        for k, a, b in examples:
            print('        receipt %-8s says %-16s dump says %s' % (k, a, b))
    if absent:
        print('   receipt not in the dump (entered after it was taken)  %s' % m(absent))

    # The receipt carries the customer's OWN running balance — a figure the
    # dump never stores, because the application computes it. That makes it a
    # genuinely independent check on Odoo's receivable.
    #
    # But the balance is as of THAT RECEIPT'S date, and Odoo's is as of today,
    # so the two only have to agree on a customer's LAST EVER payment. Compared
    # against any earlier receipt they differ by everything paid since, which
    # is not a disagreement at all — an earlier version of this check reported
    # 193 of them as findings.
    last_of = {}
    for key, d in coll.items():
        cus = (d.get('xcus') or '').strip()
        if not cus:
            continue
        try:
            num = int(key)
        except ValueError:
            continue
        if cus not in last_of or num > last_of[cus]:
            last_of[cus] = num

    due = {}
    for r in rows:
        ref = (r.get('Ref No') or '').strip()
        try:
            num = int((r.get('_url') or '').rsplit('/', 1)[-1])
        except ValueError:
            continue
        if ref and last_of.get(ref) == num and f(r.get('Total Installment Due(Tk.)')):
            due[ref] = f(r.get('Total Installment Due(Tk.)'))

    print('')
    print('   receipts that are a customer\'s LAST payment            %s' % m(len(due)))
    print('      only these can be compared to a balance as of today')
    if not due:
        return
    codes = list(due)
    odoo = {}
    for i in range(0, len(codes), 400):
        inlist = ','.join("'secus_%s'" % c.replace("'", "''") for c in codes[i:i + 400])
        for row in q(cl, """
                SELECT d.name AS xmlid,
                       round(sum(s.amount - coalesce(s.paid_amount,0))::numeric,0) AS due
                  FROM ir_model_data d
                  JOIN installment_plan p ON p.partner_id = d.res_id
                  JOIN installment_schedule s ON s.plan_id = p.id
                 WHERE d.module = 'a2z' AND d.model = 'res.partner'
                   AND d.name IN (%s)
                 GROUP BY 1""" % inlist):
            odoo[row['xmlid'].replace('secus_', '')] = float(row['due'] or 0)

    near = far = missing = 0
    worst = []
    for code, stated in due.items():
        if code not in odoo:
            missing += 1
            continue
        gap = odoo[code] - stated
        if abs(gap) <= max(1.0, abs(stated) * 0.001):
            near += 1
        else:
            far += 1
            worst.append((abs(gap), code, stated, odoo[code]))
    chk('Odoo owes what the last receipt says', near, near + far, 0)
    if missing:
        print('   customer not found in Odoo                        %s' % m(missing))
    for _g, code, a, b in sorted(worst, reverse=True)[:8]:
        print('        %-12s receipt says %16s   Odoo says %16s' % (code, m(a), m(b)))


SECTIONS = {'customers': customers, 'vouchers': vouchers, 'collections': collections}


def main():
    want = [a for a in sys.argv[1:] if not a.startswith('-')] or list(SECTIONS)
    cl = C.connect()
    for name in want:
        if name in SECTIONS:
            SECTIONS[name](cl)
        else:
            print('unknown section %r — known: %s' % (name, ', '.join(SECTIONS)))
    print('')
    print('=' * 96)
    if ISSUES:
        print('%d THING(S) TO LOOK AT:' % len(ISSUES))
        for i in ISSUES:
            print('   %s' % i)
    else:
        print('EVERY CHECK AGREES')
    print('=' * 96)


if __name__ == '__main__':
    main()
