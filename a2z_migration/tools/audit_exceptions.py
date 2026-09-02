#!/usr/bin/env python3
"""Every exception, named — the list an auditor can actually work from.

A count is not auditable. "38 agents are overdrawn" cannot be checked, chased
or signed off; the 38 names and amounts can. This prints each exception class
in full, with the identifier, the person or document, and the money.

    python3 tools/audit_exceptions.py            everything
    python3 tools/audit_exceptions.py agents     one section
    python3 tools/audit_exceptions.py --csv out  also write a CSV per section

Reads only.
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conn as C  # noqa: E402
from report_data import q  # noqa: E402

CSVDIR = None
for i, a in enumerate(sys.argv):
    if a == '--csv':
        CSVDIR = sys.argv[i + 1] if i + 1 < len(sys.argv) else 'exceptions'


def m(v):
    return '{:,.0f}'.format(float(v or 0))


def head(t, n=None):
    print('')
    print('=' * 100)
    print(t if n is None else '%s  —  %s' % (t, n))
    print('=' * 100)


def dump_csv(name, rows):
    if not CSVDIR or not rows:
        return
    os.makedirs(CSVDIR, exist_ok=True)
    path = os.path.join(CSVDIR, '%s.csv' % name)
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print('   -> %s' % path)


def agents_overdrawn(cl):
    rows = q(cl, """
        SELECT e.legacy_agent_code AS agent, e.name,
               round(coalesce(r.earned,0)::numeric,0)  AS earned,
               round(coalesce(w.paid,0)::numeric,0)    AS withdrawn,
               round((coalesce(w.paid,0)-coalesce(r.earned,0))::numeric,0) AS over_by
          FROM hr_employee e
          LEFT JOIN (SELECT employee_id, sum(net_amount) earned FROM commission_record
                      WHERE state <> 'cancelled' GROUP BY 1) r ON r.employee_id = e.id
          LEFT JOIN (SELECT employee_id, sum(withdrawal_amount) paid FROM commission_withdrawal
                      WHERE state = 'paid' GROUP BY 1) w ON w.employee_id = e.id
         WHERE e.legacy_agent_code IS NOT NULL
           AND coalesce(w.paid,0) > coalesce(r.earned,0) + 1
         ORDER BY 5 DESC""")
    # The company's own pots are not salespeople and must not be chased.
    pots = {r['agent'] for r in q(cl,
        "SELECT DISTINCT e.legacy_agent_code AS agent FROM hr_employee e "
        "  JOIN commission_record c ON c.employee_id = e.id "
        " WHERE c.state = 'cancelled' AND e.legacy_agent_code IS NOT NULL") if r.get('agent')}
    real = [r for r in rows if r['agent'] not in pots]
    company = [r for r in rows if r['agent'] in pots]
    head('AGENTS WHO HAVE DRAWN MORE THAN THEY EARNED', '%d salespeople' % len(real))
    print('   %-12s %-38s %14s %14s %12s' % ('agent', 'name', 'earned', 'withdrawn', 'over by'))
    for r in real:
        print('   %-12s %-38s %14s %14s %12s'
              % (r['agent'], (r['name'] or '')[:38], m(r['earned']), m(r['withdrawn']), m(r['over_by'])))
    print('   %-51s %14s %14s %12s'
          % ('TOTAL', m(sum(float(r['earned']) for r in real)),
             m(sum(float(r['withdrawn']) for r in real)),
             m(sum(float(r['over_by']) for r in real))))
    if company:
        print('')
        print('   excluded — these are the company\'s own pots, not salespeople:')
        for r in company:
            print('      %-12s %-34s over by %14s' % (r['agent'], (r['name'] or '')[:34], m(r['over_by'])))
    dump_csv('agents_overdrawn', real)


def agents_no_designation(cl):
    rows = q(cl, """
        SELECT e.legacy_agent_code AS agent, e.name,
               (SELECT count(*) FROM commission_record c WHERE c.employee_id = e.id) AS commissions,
               (SELECT round(sum(c.commission_amount)::numeric,0) FROM commission_record c
                 WHERE c.employee_id = e.id) AS amount
          FROM hr_employee e
          LEFT JOIN hr_version v ON v.employee_id = e.id
         WHERE v.job_id IS NULL AND e.legacy_agent_code IS NOT NULL
         ORDER BY 4 DESC NULLS LAST""")
    head('AGENTS WITH NO DESIGNATION — their commission rate cannot be resolved', len(rows))
    for r in rows:
        print('   %-12s %-38s %8s commissions   %14s'
              % (r['agent'], (r['name'] or '')[:38], r['commissions'], m(r['amount'])))
    dump_csv('agents_no_designation', rows)


def vouchers_unbalanced(cl):
    rows = q(cl, """
        SELECT mv.name AS entry, mv.ref, a.code_store->>'1' AS account,
               a.name->>'en_US' AS account_name,
               round(sum(l.balance)::numeric,0) AS balance
          FROM account_move_line l
          JOIN account_move mv ON mv.id = l.move_id
          JOIN account_account a ON a.id = l.account_id
         WHERE a.code_store->>'1' = '9999' AND mv.state = 'posted'
         GROUP BY 1,2,3,4 ORDER BY 5""")
    head('SOURCE VOUCHERS THAT DO NOT BALANCE — parked in 9999 suspense', len(rows))
    print('   the mother software recorded a debit and no credit at all on these.')
    for r in rows:
        print('   %-22s %14s   %s' % (r['entry'], m(r['balance']), (r['ref'] or '')[:70]))
    print('   %-22s %14s' % ('TOTAL', m(sum(float(r['balance']) for r in rows))))
    dump_csv('vouchers_unbalanced', rows)


def customers_no_phone(cl):
    rows = q(cl, """
        SELECT d.name AS xmlid, p.name, p.customer_code AS code
          FROM ir_model_data d JOIN res_partner p ON p.id = d.res_id
         WHERE d.module = 'a2z' AND d.model = 'res.partner'
           AND (p.phone IS NULL OR p.phone = '')
         ORDER BY 2""")
    head('CUSTOMERS WITH NO PHONE NUMBER — none in the source either', len(rows))
    for r in rows:
        print('   %-24s %s' % (r['xmlid'].replace('secus_', ''), (r['name'] or '')[:60]))
    dump_csv('customers_no_phone', rows)


def plans_no_schedule(cl):
    rows = q(cl, """
        SELECT p.id, p.name, pa.name AS customer,
               round(p.total_amount::numeric,0) AS total
          FROM installment_plan p
          LEFT JOIN res_partner pa ON pa.id = p.partner_id
         WHERE NOT EXISTS (SELECT 1 FROM installment_schedule s
                            WHERE s.installment_plan_id = p.id)
         ORDER BY 4 DESC""")
    head('PLANS WITH NO SCHEDULE', len(rows))
    for r in rows:
        print('   %-16s %-40s %14s' % (r['name'], (r['customer'] or '')[:40], m(r['total'])))
    dump_csv('plans_no_schedule', rows)


def commission_rate_outliers(cl):
    rows = q(cl, """
        SELECT c.name, e.legacy_agent_code AS agent, e.name AS agent_name,
               c.commission_rate AS rate, c.legacy_doctype,
               round(c.base_amount::numeric,0) AS base,
               round(c.commission_amount::numeric,0) AS amount
          FROM commission_record c
          JOIN hr_employee e ON e.id = c.employee_id
         WHERE c.commission_rate > 100
         ORDER BY c.commission_rate DESC, c.commission_amount DESC""")
    head('COMMISSION RATES OVER 100% — as recorded in the source', len(rows))
    print('   the amount does not follow the rate here, so no money is affected.')
    for r in rows:
        print('   %-12s %-12s %-26s rate %8s   base %12s   paid %12s'
              % (r['name'], r['agent'], (r['agent_name'] or '')[:26],
                 r['rate'], m(r['base']), m(r['amount'])))
    dump_csv('commission_rate_outliers', rows)


SECTIONS = [
    ('agents', agents_overdrawn),
    ('designation', agents_no_designation),
    ('vouchers', vouchers_unbalanced),
    ('phones', customers_no_phone),
    ('plans', plans_no_schedule),
    ('rates', commission_rate_outliers),
]


def main():
    want = [a for a in sys.argv[1:] if not a.startswith('-')]
    if CSVDIR and CSVDIR in want:
        want.remove(CSVDIR)
    cl = C.connect()
    for name, fn in SECTIONS:
        if not want or name in want:
            fn(cl)
    print('')


if __name__ == '__main__':
    main()
