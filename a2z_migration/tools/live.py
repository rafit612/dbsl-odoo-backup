#!/usr/bin/env python3
"""Live dashboard for odoo192 — every count, every balance, and the rate of change.

    python3 tools/live.py                 refresh every 5 seconds
    python3 tools/live.py --every 2       faster
    python3 tools/live.py --once          one snapshot, for a pipe or a cron

Reads only. Ctrl-C stops the dashboard and nothing else.

Rates are per minute, measured against the previous refresh, and only shown
for figures that actually moved — a screen of "0/min" on a quiet database
tells you nothing and hides the one row that is moving.

Everything on a line comes from one query. Split across round-trips, the
figures land in different snapshots while a migration step is committing, and
the screen shows a database that never existed.
"""
import os
import sys
import time
from datetime import timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conn as C  # noqa: E402
from report_data import q  # noqa: E402

CLEAR, BOLD, DIM = '\033[2J\033[H', '\033[1m', '\033[2m'
GREEN, YELLOW, RED, CYAN, OFF = '\033[32m', '\033[33m', '\033[31m', '\033[36m', '\033[0m'


def n(v):
    return '{:,}'.format(int(v or 0))


def m(v):
    return '{:,.0f}'.format(float(v or 0))


def snap(cl):
    """One round-trip per block, so no block can tear across a commit."""
    out = {}
    r = q(cl, """
        SELECT count(*) FILTER (WHERE m.state='posted')                        AS posted,
               count(*) FILTER (WHERE m.state='draft')                         AS draft,
               count(*) FILTER (WHERE m.state='cancel')                        AS cancelled,
               count(*) FILTER (WHERE m.state='posted' AND j.code LIKE 'A2Z%') AS legacy_posted,
               count(*) FILTER (WHERE m.state='draft'  AND j.code LIKE 'A2Z%') AS legacy_draft,
               count(*) FILTER (WHERE m.move_type='out_invoice')               AS invoices
          FROM account_move m LEFT JOIN account_journal j ON j.id=m.journal_id""")
    if not r or 'posted' not in r[0]:
        raise LookupError
    out.update({k: int(v or 0) for k, v in r[0].items()})

    r = q(cl, """
        SELECT round(coalesce(sum(l.debit),0)::numeric,0)                  AS debit,
               round(coalesce(sum(l.debit)-sum(l.credit),0)::numeric,0)    AS gap,
               count(*)                                                    AS lines
          FROM account_move_line l JOIN account_move m ON m.id=l.move_id
         WHERE m.state='posted'""")
    if not r or 'debit' not in r[0]:
        raise LookupError
    out.update({k: float(v or 0) for k, v in r[0].items()})

    r = q(cl, """
        SELECT round(coalesce(sum(l.debit-l.credit),0)::numeric,0) FILTER (
                 WHERE a.code_store->>'1'='1010')                   AS receivable,
               round(coalesce(sum(l.debit-l.credit),0)::numeric,0) FILTER (
                 WHERE a.account_type='asset_cash')                 AS cash,
               round(coalesce(sum(l.credit-l.debit),0)::numeric,0) FILTER (
                 WHERE a.account_type='income')                     AS income,
               count(*) FILTER (WHERE a.code_store->>'1'='1010'
                                AND l.partner_id IS NULL)           AS anon_ar
          FROM account_move_line l JOIN account_move m ON m.id=l.move_id
          JOIN account_account a ON a.id=l.account_id
         WHERE m.state='posted'""")
    if not r or 'receivable' not in r[0]:
        raise LookupError
    out.update({k: float(v or 0) for k, v in r[0].items()})

    r = q(cl, """
        SELECT (SELECT count(*) FROM res_partner WHERE maryland_customer_id IS NOT NULL) AS customers,
               (SELECT count(*) FROM hr_employee)             AS employees,
               (SELECT count(*) FROM installment_plan)        AS plans,
               (SELECT count(*) FROM installment_schedule)    AS schedule,
               (SELECT round(coalesce(sum(paid_amount),0)::numeric,0)
                  FROM installment_schedule)                  AS paid,
               (SELECT count(*) FROM commission_record)       AS commissions""")
    if not r or 'customers' not in r[0]:
        raise LookupError
    out.update({k: float(v or 0) for k, v in r[0].items()})
    return out


def render(cur, prev, dt, started):
    def rate(key):
        if not prev or dt <= 0:
            return ''
        d = cur[key] - prev[key]
        if abs(d) < 0.5:
            return ''
        return '%s%+,.0f/min%s' % (CYAN, d / dt * 60, OFF)

    o = []
    o.append('%sodoo192_db%s   %s%s   up %s%s'
             % (BOLD, OFF, DIM, time.strftime('%H:%M:%S'),
                timedelta(seconds=int(time.time() - started)), OFF))
    o.append('')
    o.append('%sJOURNAL ENTRIES%s' % (BOLD, OFF))
    for label, key in (('posted', 'posted'), ('draft', 'draft'), ('cancelled', 'cancelled')):
        o.append('   %-26s %12s  %s' % (label, n(cur[key]), rate(key)))
    keep = GREEN + 'unchanged' + OFF if cur['legacy_posted'] == 48626 else \
        RED + 'MOVED — expected 48,626' + OFF
    o.append('   %-26s %12s  %s' % ('of those, A2Z legacy', n(cur['legacy_posted']), keep))
    if cur['legacy_draft']:
        o.append('   %-26s %12s  %s' % ('A2Z still draft', n(cur['legacy_draft']),
                                        YELLOW + 'should be 0' + OFF))
    o.append('')
    o.append('%sTHE BOOKS%s' % (BOLD, OFF))
    bal = GREEN + 'balanced' + OFF if cur['gap'] == 0 else \
        RED + ('off by %s' % m(cur['gap'])) + OFF
    o.append('   %-26s %12s  %s' % ('trial balance debit', m(cur['debit']), rate('debit')))
    o.append('   %-26s %12s  %s' % ('debit vs credit', '', bal))
    o.append('   %-26s %12s  %s' % ('posted lines', n(cur['lines']), rate('lines')))
    o.append('')
    o.append('   %-26s %12s  %s' % ('receivable', m(cur['receivable']), rate('receivable')))
    o.append('   %-26s %12s  %s' % ('cash and bank', m(cur['cash']), rate('cash')))
    o.append('   %-26s %12s  %s' % ('income', m(cur['income']), rate('income')))
    anon = GREEN + 'all named' + OFF if cur['anon_ar'] == 0 else \
        YELLOW + ('%s with no customer' % n(cur['anon_ar'])) + OFF
    o.append('   %-26s %12s  %s' % ('receivable lines', '', anon))
    o.append('')
    o.append('%sRECORDS%s' % (BOLD, OFF))
    for label, key in (('customers', 'customers'), ('employees', 'employees'),
                       ('plans', 'plans'), ('schedule rows', 'schedule'),
                       ('commissions', 'commissions')):
        o.append('   %-26s %12s  %s' % (label, n(cur[key]), rate(key)))
    o.append('   %-26s %12s  %s' % ('money on the schedule', m(cur['paid']), rate('paid')))
    o.append('')
    o.append('  %sCtrl-C stops this dashboard, not whatever is running.%s' % (DIM, OFF))
    return '\n'.join(o)


def main():
    once = '--once' in sys.argv
    every = 5
    if '--every' in sys.argv:
        try:
            every = max(1, int(sys.argv[sys.argv.index('--every') + 1]))
        except (IndexError, ValueError):
            pass
    cl = C.connect()
    started = time.time()
    prev, prev_at = None, None
    try:
        while True:
            try:
                cur = snap(cl)
            except LookupError:
                sys.stdout.write('%s  no answer from the database — retrying%s\n' % (DIM, OFF))
                sys.stdout.flush()
                time.sleep(every)
                continue
            now = time.time()
            text = render(cur, prev, (now - prev_at) if prev_at else 0, started)
            if once:
                print(text)
                return
            sys.stdout.write(CLEAR + text + '\n')
            sys.stdout.flush()
            prev, prev_at = cur, now
            time.sleep(every)
    except KeyboardInterrupt:
        print('\nstopped watching')
    finally:
        cl.close()


if __name__ == '__main__':
    main()
