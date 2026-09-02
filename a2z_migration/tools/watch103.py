#!/usr/bin/env python3
"""Live progress for step 103 — cancelling the invoice layer we invented.

Run it from the a2z_migration directory and leave it open:

    python3 tools/watch103.py

Refreshes in place every 10 seconds and exits by itself when the cancel is
done. Ctrl-C stops the watcher, never the run — it only reads.

    --once      one snapshot and exit
    --every N   seconds between refreshes, default 10

Every figure comes from ONE query. Read separately they land in different
snapshots mid-commit, and a watcher that does that reports nonsense — a
completed run on a database still working, which is exactly what happened
during step 101.
"""
import os
import sys
import time
from datetime import timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conn as C  # noqa: E402
from report_data import q  # noqa: E402

TARGET = 51748          # invoices + payments to cancel
CLEAR, BOLD, DIM = '\033[2J\033[H', '\033[1m', '\033[2m'
GREEN, YELLOW, OFF = '\033[32m', '\033[33m', '\033[0m'


def bar(done, total, width=46):
    filled = int(width * min(done, total) / total) if total else 0
    pct = 100.0 * min(done, total) / total if total else 0
    return '[%s%s] %5.1f%%' % ('#' * filled, '.' * (width - filled), pct)


def snapshot(client):
    rows = q(client, """
        SELECT count(*) FILTER (WHERE m.state='cancel')                       AS cancelled,
               count(*) FILTER (WHERE m.state='draft')                        AS draft,
               count(*) FILTER (WHERE m.state='posted')                       AS posted,
               count(*) FILTER (WHERE m.state='posted' AND j.code LIKE 'A2Z%') AS legacy_posted
          FROM account_move m
          LEFT JOIN account_journal j ON j.id = m.journal_id""")
    if not rows or 'cancelled' not in rows[0]:
        raise LookupError('no answer')
    out = {k: int(v or 0) for k, v in rows[0].items()}
    tb = q(client, """
        SELECT round(coalesce(sum(l.debit)-sum(l.credit),0)::numeric,0) AS gap
          FROM account_move_line l JOIN account_move m ON m.id = l.move_id
         WHERE m.state = 'posted'""")
    if not tb or 'gap' not in tb[0]:
        raise LookupError('no answer')
    out['gap'] = float(tb[0]['gap'] or 0)
    return out


def render(s, started, first):
    done = s['cancelled']
    elapsed = time.time() - started
    moved = done - first['cancelled']
    rate = moved / elapsed * 60 if elapsed > 5 else 0
    eta = timedelta(seconds=int((TARGET - done) / rate * 60)) if rate > 1 else None

    o = []
    o.append('%sStep 103 — cancelling the invoice layer we invented%s' % (BOLD, OFF))
    o.append('%s%s%s' % (DIM, time.strftime('%H:%M:%S'), OFF))
    o.append('')
    tick = GREEN + '  done' + OFF if done >= TARGET else ''
    o.append(' cancelling 25,862 invoices + 25,886 payments%s' % tick)
    o.append('    %s  %s / %s' % (bar(done, TARGET), '{:,}'.format(done), '{:,}'.format(TARGET)))
    o.append('')
    if done == 0:
        o.append('    %sstill loading the Odoo registry — the count moves once it starts%s'
                 % (DIM, OFF))
    else:
        o.append('    rate %s/min           %s'
                 % (int(rate), ('eta %s' % eta) if eta else 'measuring'))
    o.append('')
    o.append('    cancelled %s   draft %s   posted %s'
             % ('{:,}'.format(s['cancelled']), '{:,}'.format(s['draft']),
                '{:,}'.format(s['posted'])))
    o.append('')
    # These two must not move at all. They are the whole point of watching.
    keep = (GREEN + '48,626  unchanged' + OFF) if s['legacy_posted'] == 48626 else (
        YELLOW + '{:,}  MOVED — expected 48,626'.format(s['legacy_posted']) + OFF)
    o.append('    legacy entries posted   %s' % keep)
    bal = (GREEN + 'balanced' + OFF) if s['gap'] == 0 else (
        YELLOW + ('off by %s' % '{:,.0f}'.format(s['gap'])) + OFF)
    o.append('    trial balance           %s' % bal)
    o.append('')
    if done >= TARGET:
        o.append('  %sCANCEL COMPLETE%s' % (GREEN + BOLD, OFF))
    else:
        o.append('  %sCtrl-C stops this watcher, not the run.%s' % (DIM, OFF))
    return '\n'.join(o)


def main():
    once = '--once' in sys.argv
    every = 10
    if '--every' in sys.argv:
        try:
            every = int(sys.argv[sys.argv.index('--every') + 1])
        except (IndexError, ValueError):
            pass
    client = C.connect()
    try:
        first = snapshot(client)
        started = time.time()
        while True:
            try:
                s = snapshot(client)
            except LookupError:
                sys.stdout.write('%s  (no answer from the database — retrying)%s\n' % (DIM, OFF))
                sys.stdout.flush()
                time.sleep(every)
                continue
            text = render(s, started, first)
            if once:
                print(text)
                return
            sys.stdout.write(CLEAR + text + '\n')
            sys.stdout.flush()
            if s['cancelled'] >= TARGET:
                return
            time.sleep(every)
    except KeyboardInterrupt:
        print('\nstopped watching — the run carries on')
    finally:
        client.close()


if __name__ == '__main__':
    main()
