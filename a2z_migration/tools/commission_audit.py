#!/usr/bin/env python3
"""Commission, agent by agent, against the dump and the live application.

    python3 tools/commission_audit.py                    everything
    python3 tools/commission_audit.py --section 2        one section
    python3 tools/commission_audit.py --agent AG-000037  one agent in full

Sections
    1  totals — every stream and state, dump against Odoo
    2  agent by agent — earned, withdrawn, owed, and whether the three agree
    3  the streams: SB bonus, in-charge, referral and the rest
    4  every link a commission depends on: agent, customer, plan, project
    5  designation and project rate rules, and the rates actually used
    6  the live application's own commission reports against Odoo

Reads only. Nothing here can change the ledger.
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
ISSUES = []


def m(v):
    return '{:,.0f}'.format(float(v or 0))


def n(v):
    return '{:,}'.format(int(float(v or 0)))


def head(t):
    print('')
    print('=' * 96)
    print(t)
    print('=' * 96)


def chk(label, got, want, tol=0, note=''):
    ok = abs(float(got or 0) - float(want or 0)) <= tol
    print('   %-46s %17s  want %17s  %s%s'
          % (label, m(got), m(want), 'ok' if ok else '<<<',
             ('  ' + note) if note else ''))
    if not ok:
        ISSUES.append('%s: %s vs %s' % (label, m(got), m(want)))
    return ok


def info(label, v, note=''):
    print('   %-46s %17s  %s' % (label, m(v), note))


def src(t, bizid='100'):
    p = os.path.join(OUT, '%s.csv' % t)
    if not os.path.exists(p):
        return []
    with open(p, newline='', encoding='utf-8', errors='replace') as fh:
        return [r for r in csv.DictReader(fh)
                if not (bizid and r.get('bizid') and r['bizid'] != bizid)]


def web(name):
    p = os.path.join(WEB, name)
    if not os.path.exists(p):
        return []
    with open(p, newline='', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def f(v):
    try:
        return float(str(v or '0').replace(',', ''))
    except ValueError:
        return 0.0


def val(cl, sql, default=0):
    """First column of the first row, or the default."""
    rows = q(cl, sql)
    if not rows:
        return default
    v = list(rows[0].values())[0]
    try:
        return float(v)
    except (TypeError, ValueError):
        return v


def sec1(cl):
    head('1.  TOTALS — the dump against Odoo')
    comm = src('agentcommission')
    pay = src('payment')
    chk('commission rows', val(cl, "SELECT count(*) FROM commission_record"),
        len(comm), 70, 'step 13 splits 70 payouts')
    chk('withdrawal rows', val(cl, "SELECT count(*) FROM commission_withdrawal"),
        len(pay), 0)

    # Which agent codes are the company's own pots rather than a salesperson.
    # The migration parks those as `cancelled` precisely so they can never be
    # mistaken for money owed to a person.
    company = {r['code'] for r in q(cl,
        "SELECT DISTINCT e.legacy_agent_code AS code FROM hr_employee e "
        "  JOIN commission_record c ON c.employee_id = e.id "
        " WHERE c.state = 'cancelled' AND e.legacy_agent_code IS NOT NULL")
        if r.get('code')}
    src_agent = sum(f(r.get('xcomm')) for r in comm
                    if (r.get('xagentid') or '').strip() not in company)
    src_company = sum(f(r.get('xcomm')) for r in comm
                      if (r.get('xagentid') or '').strip() in company)
    print('')
    print('   the dump splits gross commission into two pots (%s company codes):'
          % len(company))
    info('agent commission, payable', src_agent)
    info('company share, never payable', src_company)
    print('')
    for r in q(cl, """SELECT state, count(*) AS rows,
                             round(sum(commission_amount)::numeric,0) AS gross,
                             round(sum(net_amount)::numeric,0) AS net
                        FROM commission_record GROUP BY 1 ORDER BY 2 DESC"""):
        print('   %-12s %10s rows    gross %17s    net %17s'
              % (r['state'], n(r['rows']), m(r['gross']), m(r['net'])))
    print('')
    chk('agent commission in Odoo (not cancelled)',
        val(cl, "SELECT round(sum(commission_amount)::numeric,0) "
                "  FROM commission_record WHERE state <> 'cancelled'"),
        src_agent, 2000)
    chk('company share in Odoo (cancelled)',
        val(cl, "SELECT round(sum(commission_amount)::numeric,0) "
                "  FROM commission_record WHERE state = 'cancelled'"),
        src_company, 2000)
    chk('withdrawals paid',
        val(cl, "SELECT round(sum(withdrawal_amount)::numeric,0) "
                "  FROM commission_withdrawal WHERE state = 'paid'"),
        sum(f(r.get('xamount')) for r in pay), 1000)


def sec2(cl):
    head('2.  AGENT BY AGENT — earned, withdrawn, owed')
    rows = q(cl, """
        SELECT e.legacy_agent_code AS code, e.name,
               round(coalesce(r.earned,0)::numeric,0) AS earned,
               round(coalesce(w.paid,0)::numeric,0)   AS withdrawn,
               round(coalesce(a.avail,0)::numeric,0)  AS available
          FROM hr_employee e
          LEFT JOIN (SELECT employee_id, sum(net_amount) earned
                       FROM commission_record WHERE state <> 'cancelled'
                      GROUP BY 1) r ON r.employee_id = e.id
          LEFT JOIN (SELECT employee_id, sum(withdrawal_amount) paid
                       FROM commission_withdrawal WHERE state = 'paid'
                      GROUP BY 1) w ON w.employee_id = e.id
          LEFT JOIN (SELECT employee_id, sum(net_amount) avail
                       FROM commission_record
                      WHERE state = 'approved' AND withdrawal_id IS NULL
                      GROUP BY 1) a ON a.employee_id = e.id
         WHERE e.legacy_agent_code IS NOT NULL""")

    dump = defaultdict(float)
    for r in src('agentcommission'):
        dump[(r.get('xagentid') or '').strip()] += f(r.get('xcomm'))
    # The payout table names the agent in `xagentid`, not `xagent` —
    # `xagentbd` is a different column again (the upline it was paid through).
    # Reading the wrong one silently files every taka under a blank key and
    # makes 425 of 724 agents look like they disagree when they do not.
    paid = defaultdict(float)
    for r in src('payment'):
        paid[(r.get('xagentid') or '').strip()] += f(r.get('xamount'))

    agents = earned = withdrawn = avail = 0.0
    match_paid = 0
    over = []
    for r in rows:
        agents += 1
        e, w, a = float(r['earned']), float(r['withdrawn']), float(r['available'])
        earned += e
        withdrawn += w
        avail += a
        if abs(w - paid.get(r['code'], 0)) < 2:
            match_paid += 1
        if w > e + 1:
            over.append((w - e, r['code'], r['name'], e, w))

    print('   agents carrying a legacy code                 %s' % n(agents))
    print('   whose WITHDRAWN matches the dump to the taka  %s   (%.1f%%)'
          % (n(match_paid), 100.0 * match_paid / max(agents, 1)))
    print('')
    info('earned across all agents (not cancelled)', earned)
    info('withdrawn', withdrawn)
    info('still available to draw', avail)
    print('')
    if over:
        # AG-000001/2/4 are the company's own pots, not salespeople: their
        # commission is parked as `cancelled` so it never reads as money owed
        # to a person, while their payouts still count. Leaving them in makes
        # the overdraw look like 17.9m when the figure that matters — real
        # salespeople who have taken more than they earned — is 1.15m.
        company = {r['code'] for r in q(cl,
            "SELECT DISTINCT e.legacy_agent_code AS code FROM hr_employee e "
            "  JOIN commission_record c ON c.employee_id = e.id "
            " WHERE c.state = 'cancelled' AND e.legacy_agent_code IS NOT NULL")
            if r.get('code')}
        pots = [x for x in over if x[1] in company]
        real = [x for x in over if x[1] not in company]
        print('   agents who have drawn MORE than their records show:')
        print('      %-34s %3s   %s' % ('all codes', len(over),
                                        m(sum(x[0] for x in over))))
        print('      %-34s %3s   %s' % ('   of which company pots', len(pots),
                                        m(sum(x[0] for x in pots))))
        print('      %-34s %3s   %s' % ('   REAL salespeople', len(real),
                                        m(sum(x[0] for x in real))))
        print('')
        print('   the real ones — this is what an accountant should see:')
        print('      %-12s %-26s %14s %14s %13s'
              % ('agent', 'name', 'earned', 'drawn', 'over by'))
        for gap, code, name, e, w in sorted(real, reverse=True)[:12]:
            print('      %-12s %-26s %14s %14s %13s'
                  % (code, (name or '')[:26], m(e), m(w), m(gap)))
        ISSUES.append('%s salespeople drawn over their earnings by %s '
                      '(plus %s in company pots)'
                      % (len(real), m(sum(x[0] for x in real)),
                         m(sum(x[0] for x in pots))))
    else:
        print('   no agent has drawn more than they earned')


def sec3(cl):
    head('3.  THE STREAMS — including the ones stream_type cannot see')
    # `stream_type` came from `xcomtype`, which has five values. The mother
    # software's real classification is `xdoctype`, which has twenty-nine, and
    # step 104 put it back on `commission_record.legacy_doctype`. Reading only
    # stream_type is how "does SB Bonus exist in the source?" got answered
    # "no" — it does, 162,274 times.
    for r in q(cl, """SELECT stream_type, count(*) AS rows,
                             round(sum(commission_amount)::numeric,0) AS gross
                        FROM commission_record GROUP BY 1 ORDER BY 2 DESC"""):
        print('   %-14s %10s rows   %18s' % (r['stream_type'], n(r['rows']), m(r['gross'])))

    print('')
    print('   the mother software\'s own classification (legacy_doctype):')
    rows = q(cl, """SELECT coalesce(nullif(legacy_doctype,''),'(created in Odoo)') AS doctype,
                           count(*) AS rows,
                           round(sum(commission_amount)::numeric,0) AS gross
                      FROM commission_record GROUP BY 1 ORDER BY 2 DESC""")
    for r in rows:
        print('      %-34s %9s   %18s' % (r['doctype'], n(r['rows']), m(r['gross'])))

    # The four questions the company asks by name.
    print('')
    print('   the categories the company asks about by name:')
    for label, like in (('SB Bonus', '%SB Bonus%'),
                        ('in-charge (Rest Of Money)', '%Rest Of Money%'),
                        ('company share (Account + Bonus)', '%Company %'),
                        ('extra bonus', '%Extra Bonus%')):
        got = q(cl, "SELECT count(*) AS rows, "
                    "round(sum(commission_amount)::numeric,0) AS gross "
                    "  FROM commission_record WHERE legacy_doctype ILIKE %s" % "'" + like + "'")
        r = got[0] if got else {'rows': 0, 'gross': 0}
        print('      %-34s %9s   %18s' % (label, n(r['rows']), m(r['gross'])))

    # And against the dump, so the classification itself is verified.
    src_rows = defaultdict(lambda: [0, 0.0])
    for r in src('agentcommission'):
        d = (r.get('xdoctype') or '').strip()
        src_rows[d][0] += 1
        src_rows[d][1] += f(r.get('xcomm'))
    print('')
    chk('classified rows, Odoo vs dump',
        val(cl, "SELECT count(*) FROM commission_record "
                " WHERE legacy_doctype IS NOT NULL AND legacy_doctype <> ''"),
        sum(v[0] for v in src_rows.values()), 0)
    mismatched = 0
    for doctype, (rows, gross) in src_rows.items():
        got = val(cl, "SELECT count(*) FROM commission_record "
                      " WHERE legacy_doctype = '%s'" % doctype.replace("'", "''"))
        if int(got) != rows:
            mismatched += 1
            print('      %-34s Odoo %s   dump %s  <<<' % (doctype, n(got), n(rows)))
    if not mismatched:
        print('   every one of the %d classifications has the same row count in both'
              % len(src_rows))
    else:
        ISSUES.append('%d classifications differ in row count' % mismatched)


def sec4(cl):
    head('4.  EVERY LINK A COMMISSION DEPENDS ON')
    total = val(cl, "SELECT count(*) FROM commission_record")
    print('   of %s commission records, how many carry each link:' % n(total))
    for label, cond in [
        ('employee', "employee_id IS NOT NULL"),
        ('installment plan', "installment_plan_id IS NOT NULL"),
        ('project', "project_id IS NOT NULL"),
        ('a net_amount', "net_amount IS NOT NULL"),
        ('a stream type', "stream_type IS NOT NULL"),
        ('a date', "date IS NOT NULL"),
        ('a company', "company_id IS NOT NULL"),
    ]:
        got = val(cl, "SELECT count(*) FROM commission_record WHERE %s" % cond)
        pct = 100.0 * got / max(total, 1)
        flag = '' if pct > 99.9 else ('   <<< %s missing' % n(total - got))
        print('      %-22s %13s   %6.2f%%%s' % (label, n(got), pct, flag))
        if pct < 99.9:
            ISSUES.append('%s commissions without %s' % (n(total - got), label))

    print('')
    print('   and the other way — does every linked record still exist:')
    for label, sql in [
        ('commissions whose plan is gone',
         "SELECT count(*) FROM commission_record c LEFT JOIN installment_plan p "
         "  ON p.id = c.installment_plan_id "
         " WHERE c.installment_plan_id IS NOT NULL AND p.id IS NULL"),
        ('commissions whose employee is gone',
         "SELECT count(*) FROM commission_record c LEFT JOIN hr_employee e "
         "  ON e.id = c.employee_id WHERE c.employee_id IS NOT NULL AND e.id IS NULL"),
        ('withdrawals whose employee is gone',
         "SELECT count(*) FROM commission_withdrawal w LEFT JOIN hr_employee e "
         "  ON e.id = w.employee_id WHERE w.employee_id IS NOT NULL AND e.id IS NULL"),
        ('plans whose customer is gone',
         "SELECT count(*) FROM installment_plan p LEFT JOIN res_partner r "
         "  ON r.id = p.partner_id WHERE p.partner_id IS NOT NULL AND r.id IS NULL"),
        ('schedule rows whose plan is gone',
         "SELECT count(*) FROM installment_schedule s LEFT JOIN installment_plan p "
         "  ON p.id = s.plan_id WHERE s.plan_id IS NOT NULL AND p.id IS NULL"),
    ]:
        got = val(cl, sql)
        print('      %-42s %10s   %s' % (label, n(got), 'ok' if got == 0 else '<<<'))
        if got:
            ISSUES.append('%s: %s' % (label, n(got)))

    print('')
    print('   the whole chain, agent -> plan -> customer -> project:')
    linked = val(cl, "SELECT count(*) FROM commission_record "
                     " WHERE installment_plan_id IS NOT NULL")
    whole = val(cl, """
        SELECT count(*) FROM commission_record c
          JOIN hr_employee e      ON e.id = c.employee_id
          JOIN installment_plan p ON p.id = c.installment_plan_id
          JOIN res_partner cu     ON cu.id = p.partner_id
          JOIN project_project pr ON pr.id = p.project_id""")
    chk('commissions with the chain intact', whole, linked, 0)


def sec5(cl):
    head('5.  DESIGNATION AND PROJECT RATE RULES')
    for label, sql in [
        ('designation commission rules',
         "SELECT count(*) FROM designation_commission_rule"),
        ('   tied to one project',
         "SELECT count(*) FROM designation_commission_rule WHERE project_id IS NOT NULL"),
        ('   global, any project',
         "SELECT count(*) FROM designation_commission_rule WHERE project_id IS NULL"),
        ('designations (hr.job)', "SELECT count(*) FROM hr_job"),
        ('real-estate projects',
         "SELECT count(*) FROM project_project WHERE is_real_estate = true"),
    ]:
        print('   %-42s %10s' % (label, n(val(cl, sql))))

    print('')
    print('   the rate lines Odoo holds, against the source designation table:')
    print('      %-22s %7s %9s %9s' % ('designation', 'lines', 'lowest', 'highest'))
    # Single-line SQL on purpose: the psql-over-SSH reader in report_data.q
    # loses columns when a statement is wrapped, and a query that silently
    # returns nothing looks exactly like a table with no rows.
    for r in q(cl, "SELECT j.name->>'en_US' AS designation, count(*) AS lines, "
                   "round(min(l.rate)::numeric,2) AS lo, round(max(l.rate)::numeric,2) AS hi "
                   "FROM designation_commission_line l JOIN hr_job j "
                   "ON j.id = l.designation_level_id GROUP BY 1 ORDER BY 2 DESC"):
        print('      %-22s %7s %9s %9s'
              % (r['designation'][:22], n(r['lines']), r['lo'], r['hi']))

    print('')
    print('   the source designation table, for comparison:')
    print('      %-22s %7s %8s %8s %8s'
          % ('designation', 'xper', 'booking', 'downpay', 'flat'))
    for r in src('designation'):
        if (r.get('xrecflag') or '').strip() == 'Deleted':
            continue
        print('      %-22s %7s %8s %8s %8s'
              % ((r.get('xdoctype') or '')[:22], r.get('xper'),
                 r.get('xpctbm'), r.get('xpctdp'), r.get('xflat_percent')))

    print('')
    print('   per-sale rate overrides in the source (designation_by_sale): %s'
          % n(len(src('designation_by_sale'))))
    print('   commission rows carrying a rate: %s of %s, average %s%%'
          % (n(val(cl, "SELECT count(commission_rate) FROM commission_record")),
             n(val(cl, "SELECT count(*) FROM commission_record")),
             val(cl, "SELECT round(avg(commission_rate)::numeric,2) FROM commission_record")))

    print('')
    print('   the designation each commission was EARNED at (frozen on the row):')
    print('      %-22s %9s %9s %8s %8s %15s'
          % ('designation', 'rows', 'avg rate', 'lowest', 'highest', 'gross'))
    for r in q(cl, "SELECT j.name->>'en_US' AS designation, count(*) AS rows, "
                   "round(avg(c.commission_rate)::numeric,2) AS avg_rate, "
                   "round(min(c.commission_rate)::numeric,2) AS lo, "
                   "round(max(c.commission_rate)::numeric,2) AS hi, "
                   "round(sum(c.commission_amount)::numeric,0) AS gross "
                   "FROM commission_record c JOIN hr_job j ON j.id = c.job_id "
                   "GROUP BY 1 ORDER BY 2 DESC"):
        print('      %-22s %9s %9s %8s %8s %15s'
              % (r['designation'][:22], n(r['rows']), r['avg_rate'],
                 r['lo'], r['hi'], m(r['gross'])))
    no_job = val(cl, "SELECT count(*) FROM commission_record WHERE job_id IS NULL")
    print('      %-22s %9s %s'
          % ('(no designation)', n(no_job),
             'the 28,749 rows earned before a designation was recorded'))

    # Odoo 19 moved job_id OFF hr_employee and onto hr_version — the employee
    # versioning table. `WHERE e.job_id IS NULL` does not return zero rows on
    # this database, it ERRORS, and an erroring query comes back as an empty
    # list that reads exactly like a clean pass. This check reported "0 agents
    # with no designation" while three of them sat there.
    bad = q(cl, "SELECT e.legacy_agent_code AS code, e.name FROM hr_employee e "
                "LEFT JOIN hr_version v ON v.employee_id = e.id "
                "WHERE v.job_id IS NULL AND e.legacy_agent_code IS NOT NULL")
    print('')
    print('   agents with no designation — their rate cannot be resolved: %s'
          % n(len(bad)))
    for r in bad[:8]:
        print('      %-14s %s' % (r['code'], r['name']))
    if bad:
        ISSUES.append('%s agents with no designation' % len(bad))


def sec6(cl):
    head("6.  THE LIVE APPLICATION'S COMMISSION REPORTS AGAINST ODOO")
    wd = [r for r in web('sales__withdraw.csv')
          if (r.get('Date') or '').strip().lower() != 'total']
    chk('withdrawals, app against Odoo',
        val(cl, "SELECT round(sum(withdrawal_amount)::numeric,0) "
                "  FROM commission_withdrawal WHERE state = 'paid'"),
        sum(f(r.get('Amount')) for r in wd), 1_500_000,
        'app read a day later')
    print('   app rows %s   Odoo rows %s'
          % (n(len(wd)), n(val(cl, "SELECT count(*) FROM commission_withdrawal"))))
    print('')
    for label, name in (('commission + VAT report', 'sales__comvatrpt.csv'),
                        ('agent salary report', 'sales__salaryrpt.csv'),
                        ('commission payment report', 'sales__compayment.csv'),
                        ('deleted commissions', 'sales__comdeleted.csv')):
        print('   %-34s %10s rows' % (label, n(len(web(name)))))


def one_agent(cl, code):
    head('AGENT %s' % code)
    # No coalesce() here. The psql-over-SSH reader mangles a quoted default
    # inside a jsonb operator expression and returns NO ROWS AT ALL — which
    # reads as "no such agent" for an agent that plainly exists. Defaults are
    # applied in Python below, where nothing can eat them.
    got = q(cl, "SELECT e.id, e.name, j.name->>'en_US' AS job, "
                "e.work_phone AS phone, p.name AS upline "
                "FROM hr_employee e "
                "LEFT JOIN hr_version v ON v.employee_id = e.id "
                "LEFT JOIN hr_job j ON j.id = v.job_id "
                "LEFT JOIN hr_employee p ON p.id = e.parent_id "
                "WHERE e.legacy_agent_code = '%s'" % code.replace("'", ""))
    if not got:
        print('   no agent with that code')
        return
    e = got[0]
    print('   %s' % e['name'])
    print('   %-14s %s' % ('designation', e.get('job') or '-'))
    print('   %-14s %s' % ('upline', e.get('upline') or '-'))
    print('   %-14s %s' % ('mobile', e.get('phone') or '-'))
    print('')
    print('   %-22s %-11s %9s %16s %16s'
          % ('stream', 'state', 'rows', 'gross', 'net'))
    for r in q(cl, """
        SELECT stream_type AS stream, state, count(*) AS rows,
               round(sum(commission_amount)::numeric,0) AS gross,
               round(sum(net_amount)::numeric,0) AS net
          FROM commission_record WHERE employee_id = %s
         GROUP BY 1,2 ORDER BY 4 DESC NULLS LAST""" % e['id']):
        print('   %-22s %-11s %9s %16s %16s'
              % (r.get('stream') or '(none)', r['state'], n(r['rows']),
                 m(r['gross']), m(r['net'])))
    print('')
    for r in q(cl, "SELECT state, count(*) AS rows, "
                   "       round(sum(withdrawal_amount)::numeric,0) AS amt "
                   "  FROM commission_withdrawal WHERE employee_id = %s "
                   " GROUP BY 1" % e['id']):
        print('   withdrawals %-10s %7s rows %16s'
              % (r['state'], n(r['rows']), m(r['amt'])))
    print('')
    print('   customers this agent is credited on: %s'
          % n(val(cl, "SELECT count(DISTINCT p.partner_id) FROM commission_record c "
                      "  JOIN installment_plan p ON p.id = c.installment_plan_id "
                      " WHERE c.employee_id = %s" % e['id'])))
    print('')
    info('the dump says earned',
         sum(f(r.get('xcomm')) for r in src('agentcommission')
             if (r.get('xagentid') or '').strip() == code))
    info('the dump says paid out',
         sum(f(r.get('xamount')) for r in src('payment')
             if (r.get('xagentid') or '').strip() == code))


def main():
    only = sys.argv[sys.argv.index('--section') + 1] if '--section' in sys.argv else None
    agent = sys.argv[sys.argv.index('--agent') + 1] if '--agent' in sys.argv else None
    cl = C.connect()
    try:
        if agent:
            one_agent(cl, agent)
            return
        for name, fn in (('1', sec1), ('2', sec2), ('3', sec3),
                         ('4', sec4), ('5', sec5), ('6', sec6)):
            if only in (None, name):
                fn(cl)
    finally:
        cl.close()
    print('')
    print('=' * 96)
    if ISSUES:
        print('%s THING(S) TO LOOK AT:' % len(ISSUES))
        for i in ISSUES:
            print('   %s' % i)
    else:
        print('EVERY COMMISSION CHECK AGREES')
    print('=' * 96)


if __name__ == '__main__':
    main()
