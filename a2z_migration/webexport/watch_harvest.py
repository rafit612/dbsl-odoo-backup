#!/usr/bin/env python3
"""Live progress for the detail harvest. Redraws in place; Ctrl-C to stop.

    python3 webexport/watch_harvest.py            keep watching
    python3 webexport/watch_harvest.py --once     print once and exit

Reads the CSVs and the log; it never touches the harvester, so watching is
always safe and you can start and stop it as often as you like.

Two things this deliberately does NOT do:

* It does not trust the log to decide whether the run is alive. The log is
  written through `grep | tee`, which buffers, so a healthy run can print
  nothing for a long time. Liveness comes from the process table and from
  whether the CSV is still growing.
* It does not report a total until it has read one. A missing number prints
  as `?` rather than 0 — a zero here reads exactly like "nothing to do",
  which is how a stalled step gets mistaken for a finished one.
"""
import csv
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = '/tmp/harvest_details.log'
LOG2 = '/tmp/harvest_vouchers.log'
DET = os.path.join(HERE, 'details')

# what a complete run should hold: kind -> (source list, rows expected)
EXPECT = {
    'customers': ('list__customers_confirmed.csv', None),
    'sales': ('list__flatsales_confirmed.csv', None),
    'jvouchers': ('list__journal_vouchers.csv', None),
    'payvouchers': ('list__payment_vouchers.csv', None),
    'rcptvouchers': ('list__receipt_vouchers.csv', None),
    'collections': ('list__collections_collected.csv', None),
}
ONCE = '--once' in sys.argv


def n(v):
    return '{:,}'.format(int(v)) if isinstance(v, (int, float)) else str(v)


def list_rows(name):
    p = os.path.join(HERE, 'reports', name)
    if not os.path.exists(p):
        return None
    with open(p, newline='', encoding='utf-8') as fh:
        return max(sum(1 for _ in fh) - 1, 0)


def distinct_keys(path):
    """Records fetched, and rows written — a voucher becomes several rows.

    Counted on `_url`, which is one per record, NOT on `_key`: several of the
    lists carry a business identifier that repeats (the collections list has
    24,413 rows and 1,638 distinct installment numbers), so counting `_key`
    reported 1,137 receipts fetched when 8,750 had been.
    """
    if not os.path.exists(path):
        return 0, 0
    keys = set()
    rows = 0
    try:
        with open(path, newline='', encoding='utf-8') as fh:
            for r in csv.DictReader(fh):
                rows += 1
                u = r.get('_url')
                if u:
                    keys.add(u)
    except Exception:
        return 0, 0
    return len(keys), rows


def alive():
    try:
        out = subprocess.run(['ps', '-eo', 'pid,args'], capture_output=True,
                             text=True, timeout=10).stdout
    except Exception:
        return []
    return [l.strip() for l in out.splitlines() if 'harvest_details.py' in l
            and 'ps -eo' not in l and 'watch_harvest' not in l]


def last_log_line():
    best = ('', 0)
    for path in (LOG, LOG2):
        if not os.path.exists(path):
            continue
        mt = os.path.getmtime(path)
        try:
            with open(path, errors='replace') as fh:
                lines = [l.rstrip() for l in fh if l.strip()
                         and not l.startswith('[20')]
        except Exception:
            continue
        if lines and mt > best[1]:
            best = (lines[-1], mt)
    return best[0]


def draw(prev, t0):
    procs = alive()
    rows = []
    total_done = total_want = 0
    for kind, (listfile, _) in EXPECT.items():
        want = list_rows(listfile)
        done, written = distinct_keys(os.path.join(DET, '%s.csv' % kind))
        rows.append((kind, done, written, want))
        total_done += done
        if want:
            total_want += want

    out = []
    out.append('  A2Z detail harvest — live      %s' % time.strftime('%H:%M:%S'))
    out.append('  ' + '-' * 74)
    out.append('  %-14s %9s %11s %9s   %s'
               % ('what', 'fetched', 'rows', 'of', 'progress'))
    for kind, done, written, want in rows:
        if want:
            pct = 100.0 * done / want
            bar = '#' * int(pct / 5) + '.' * (20 - int(pct / 5))
            state = '%s %5.1f%%' % (bar, pct)
            if done >= want:
                state = '%s  done' % ('#' * 20)
        else:
            state = '?  (no list file)'
        out.append('  %-14s %9s %11s %9s   %s'
                   % (kind, n(done), n(written), n(want) if want else '?', state))
    out.append('  ' + '-' * 74)

    # rate, from what this watcher itself has seen — not from the log
    rate = ''
    if prev is not None:
        dt = time.time() - t0
        dd = total_done - prev
        if dt > 0 and dd > 0:
            r = dd / dt
            left = max(total_want - total_done, 0)
            rate = '   %.1f rec/s   eta %s' % (
                r, ('%.0f min' % (left / r / 60)) if r else '?')
    out.append('  total %s of %s%s'
               % (n(total_done), n(total_want) if total_want else '?', rate))

    if procs:
        out.append('  RUNNING   %d process' % len(procs))
    else:
        out.append('  NOT RUNNING — finished, or stopped')
    line = last_log_line()
    if line:
        out.append('  log: %s' % line[:70])
    return '\n'.join(out), total_done


def main():
    prev, t0 = None, time.time()
    try:
        while True:
            text, done = draw(prev, t0)
            if ONCE:
                print(text)
                return
            sys.stdout.write('\033[H\033[J' + text + '\n')
            sys.stdout.flush()
            if prev is None or done != prev:
                prev, t0 = done, time.time()
            time.sleep(5)
    except KeyboardInterrupt:
        print('\nstopped watching (the harvest itself is unaffected)')


if __name__ == '__main__':
    main()
