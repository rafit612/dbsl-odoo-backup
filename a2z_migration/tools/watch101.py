#!/usr/bin/env python3
"""Live progress for step 101 — the legacy ledger becoming the books.

Run it from the a2z_migration directory and leave it open:

    python3 tools/watch101.py

It refreshes in place every few seconds and shows both phases, the rate, an
ETA, and how close Odoo's trial balance has come to the mother software's.
Ctrl-C stops the watcher; it never touches the database, so stopping it does
nothing to the run.

    --once      print one snapshot and exit (for a cron or a pipe)
    --every N   seconds between refreshes, default 10
"""
import os
import re
import sys
import time
import csv
from datetime import timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conn as C  # noqa: E402
from report_data import one, q  # noqa: E402

APP_TB = os.path.join(os.path.dirname(HERE), 'webexport', 'reports', 'gls__trialbal.csv')

DOCS_TOTAL = 51748          # invoices + payments the run has to take out
LEGACY_TOTAL = 28709        # legacy entries the run has to post

CLEAR = '\033[2J\033[H'
BOLD = '\033[1m'
DIM = '\033[2m'
GREEN = '\033[32m'
YELLOW = '\033[33m'
OFF = '\033[0m'


def bar(done, total, width=46):
    if not total:
        return ' ' * width
    filled = int(width * min(done, total) / total)
    pct = 100.0 * min(done, total) / total
    return '[%s%s] %5.1f%%' % ('#' * filled, '.' * (width - filled), pct)


def app_total():
    """The application's own trial balance total, for the target line."""
    try:
        with open(APP_TB, newline='', encoding='utf-8') as fh:
            for row in csv.reader(fh):
                if len(row) > 5 and (row[1] or '').strip().lower() == 'total':
                    t = re.sub(r'[^0-9.]', '', row[4] or '')
                    return float(t) if t else 0.0
    except (OSError, ValueError):
        pass
    return 0.0


def counts(client):
    """Every count in ONE query, and it must come back or the caller waits.

    `one()` returns its default when a query yields nothing — and a dropped SSH
    round-trip yields nothing too, so a failed read is indistinguishable from a
    zero. This watcher reported BOTH PHASES COMPLETE off exactly that: one lost
    round-trip, four counts read as 0, 17,500 of 28,709 entries still to post.
    A monitor that cries success on a failed read is worse than no monitor, so
    a torn or missing answer raises here instead of being rendered.
    """
    rows = q(client, """
        SELECT count(*) FILTER (WHERE m.state='posted'
                   AND (m.move_type='out_invoice' OR m.origin_payment_id IS NOT NULL)) AS docs,
               count(*) FILTER (WHERE m.state='draft' AND j.code LIKE 'A2Z%') AS legacy,
               count(*) FILTER (WHERE m.state='posted') AS posted,
               count(*) FILTER (WHERE m.state='draft')  AS draft
          FROM account_move m
          LEFT JOIN account_journal j ON j.id = m.journal_id""")
    if not rows or 'docs' not in rows[0]:
        raise LookupError('the database did not answer')
    return {k: int(v or 0) for k, v in rows[0].items()}


def snapshot(client):
    out = counts(client)
    # Debit, credit and the gap MUST come from ONE query. Read separately they
    # land in different snapshots while the run is committing, and the watcher
    # reports a trial balance of zero and a gap of 17,209 on a database that is
    # perfectly balanced — a fright the person watching does not need.
    tb = q(client,
           "SELECT round(coalesce(sum(l.debit),0)::numeric,0) AS dr, "
           "       round(coalesce(sum(l.debit)-sum(l.credit),0)::numeric,0) AS gap "
           "  FROM account_move_line l JOIN account_move m ON m.id=l.move_id "
           " WHERE m.state='posted'")
    if not tb or 'dr' not in tb[0]:
        raise LookupError('the database did not answer')
    out['tb'] = float(tb[0].get('dr') or 0)
    out['gap'] = float(tb[0].get('gap') or 0)
    return out


def render(s, started, first, target):
    docs_done = DOCS_TOTAL - s['docs']
    leg_done = LEGACY_TOTAL - s['legacy']
    elapsed = time.time() - started
    moved = (first['docs'] - s['docs']) + (first['legacy'] - s['legacy'])
    rate = moved / elapsed * 60 if elapsed > 5 else 0
    left = s['docs'] + s['legacy']
    eta = timedelta(seconds=int(left / rate * 60)) if rate > 1 else None

    out = []
    out.append('%sStep 101 — the legacy ledger becomes the books%s' % (BOLD, OFF))
    out.append('%s%s%s' % (DIM, time.strftime('%H:%M:%S'), OFF))
    out.append('')
    done1 = GREEN + 'done' + OFF if s['docs'] == 0 else ''
    out.append(' 1  invoices & payments out of the accounts   %s' % done1)
    out.append('    %s  %s / %s' % (bar(docs_done, DOCS_TOTAL),
                                    '{:,}'.format(docs_done), '{:,}'.format(DOCS_TOTAL)))
    out.append('')
    if s['docs'] == 0:
        done2 = GREEN + 'done' + OFF if s['legacy'] == 0 else ''
        out.append(' 2  posting the legacy ledger                 %s' % done2)
        out.append('    %s  %s / %s' % (bar(leg_done, LEGACY_TOTAL),
                                        '{:,}'.format(leg_done), '{:,}'.format(LEGACY_TOTAL)))
    else:
        out.append(' 2  posting the legacy ledger                 %swaiting%s' % (DIM, OFF))
        out.append('    %s  0 / %s' % (bar(0, LEGACY_TOTAL), '{:,}'.format(LEGACY_TOTAL)))
    out.append('')
    out.append('    entries posted %s      draft %s'
               % ('{:,}'.format(s['posted']), '{:,}'.format(s['draft'])))
    out.append('    rate %s/min           %s'
               % (int(rate), ('eta %s' % eta) if eta else 'measuring'))
    out.append('')
    out.append('    posted trial balance  %s' % '{:,.0f}'.format(s['tb']))
    if target:
        pct = 100.0 * s['tb'] / target if target else 0
        out.append('    the application says  %s   %s(%.1f%% of the way there)%s'
                   % ('{:,.0f}'.format(target), DIM, pct, OFF))
    balanced = (GREEN + 'balanced' + OFF) if s['gap'] == 0 else (
        YELLOW + ('off by %s' % '{:,.0f}'.format(s['gap'])) + OFF)
    out.append('    debit vs credit       %s' % balanced)
    out.append('')
    if s['docs'] == 0 and s['legacy'] == 0:
        out.append('  %sBOTH PHASES COMPLETE%s' % (GREEN + BOLD, OFF))
    else:
        out.append('  %sCtrl-C stops this watcher, not the run.%s' % (DIM, OFF))
    return '\n'.join(out)


def main():
    once = '--once' in sys.argv
    every = 10
    if '--every' in sys.argv:
        try:
            every = int(sys.argv[sys.argv.index('--every') + 1])
        except (IndexError, ValueError):
            pass

    target = app_total()
    client = C.connect()
    try:
        first = snapshot(client)
        started = time.time()
        while True:
            try:
                s = snapshot(client)
            except LookupError:
                # A lost round-trip is not progress and is certainly not
                # completion. Say so and try again.
                sys.stdout.write('%s  (no answer from the database — retrying)\n' % DIM)
                sys.stdout.flush()
                time.sleep(every)
                continue
            text = render(s, started, first, target)
            if once:
                print(text)
                return
            sys.stdout.write(CLEAR + text + '\n')
            sys.stdout.flush()
            if s['docs'] == 0 and s['legacy'] == 0:
                return
            time.sleep(every)
    except KeyboardInterrupt:
        print('\nstopped watching — the run carries on')
    finally:
        client.close()


if __name__ == '__main__':
    main()
