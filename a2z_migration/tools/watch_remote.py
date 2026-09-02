#!/usr/bin/env python3
"""Live progress for whatever is running on the target box. Ctrl-C to stop.

    python3 tools/watch_remote.py            keep watching, redraw every 10s
    python3 tools/watch_remote.py --once     print once and exit

Watching is read-only and costs one SSH round trip per refresh, so starting
and stopping it never affects the run.

Liveness comes from the process table and from the file actually growing —
never from the log alone. A log written through a pipe buffers, so a healthy
run can print nothing for a long time; reading silence as "stalled" is how a
working step got killed at 44 minutes earlier in this project.
"""
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conn as C  # noqa: E402

ONCE = '--once' in sys.argv
REFRESH = 10


def probe(client, home):
    """One round trip: process count, log tail, row count."""
    # `pgrep -f harvest_details.py` matches the shell that is running the
    # pgrep, because the pattern appears in that command line too. It reported
    # "3 workers running" for a run that had already finished. Bracketing the
    # first character stops the pattern matching itself.
    cmd = ('pgrep -fc "[h]arvest_details.py"; echo "%%SPLIT%%"; '
           'tail -4 /tmp/a2z_harvest.log 2>/dev/null | grep -v "^.2026"; echo "%%SPLIT%%"; '
           'wc -l < %s/webexport/details/collections.csv 2>/dev/null; echo "%%SPLIT%%"; '
           'wc -l < %s/webexport/reports/list__collections_collected.csv 2>/dev/null'
           % (home, home))
    rc, out, err = C.run(client, cmd, use_sudo=True, timeout=60)
    parts = (out or '').split('%SPLIT%')
    if len(parts) < 4:
        raise RuntimeError('unexpected reply from the server: %r' % (out or err)[:200])

    def num(s):
        s = (s or '').strip()
        return int(s) if s.isdigit() else None

    return {
        'procs': num(parts[0]) or 0,
        'log': [l.strip() for l in parts[1].splitlines() if l.strip()],
        'rows': num(parts[2]),
        'total': (num(parts[3]) - 1) if num(parts[3]) else None,
    }


def render(st, prev, t0):
    rows, total = st['rows'], st['total']
    out = []
    out.append('  A2Z harvest on the server — live      %s' % time.strftime('%H:%M:%S'))
    out.append('  ' + '-' * 70)
    if rows is None or total is None:
        # A number we could not read prints as ?, never as 0: a zero here
        # reads exactly like "nothing to do", which is how a stalled run
        # gets mistaken for a finished one.
        out.append('  receipts   ?  (could not read the file on the server)')
    else:
        pct = 100.0 * rows / total if total else 0
        filled = int(pct / 2.5)
        out.append('  receipts   %s / %s   %.1f%%' % ('{:,}'.format(rows),
                                                      '{:,}'.format(total), pct))
        out.append('  [%s%s]' % ('#' * filled, '.' * (40 - filled)))
        if prev is not None and rows > prev:
            r = (rows - prev) / max(time.time() - t0, .001)
            left = max(total - rows, 0)
            out.append('  %.1f/s   eta %.0f min' % (r, left / r / 60) if r else '')
    out.append('  ' + '-' * 70)
    out.append('  RUNNING   %d worker process(es)' % st['procs'] if st['procs']
               else '  NOT RUNNING — finished, or stopped')
    for line in st['log'][-2:]:
        out.append('  log: %s' % line[:66])
    return '\n'.join(out)


def main():
    cfg = C.load_target()
    client = C.connect(cfg)
    home = cfg['REMOTE_HOME']
    prev, t0 = None, time.time()
    try:
        while True:
            try:
                st = probe(client, home)
            except Exception as exc:
                # A dropped round trip is not evidence that the run stopped.
                print('  (could not reach the server: %s)' % str(exc)[:60])
                time.sleep(REFRESH)
                continue
            text = render(st, prev, t0)
            if ONCE:
                print(text)
                return
            sys.stdout.write('\033[H\033[J' + text + '\n')
            sys.stdout.flush()
            if st['rows'] is not None and (prev is None or st['rows'] != prev):
                prev, t0 = st['rows'], time.time()
            if st['procs'] == 0 and st['rows'] and st['total'] and st['rows'] >= st['total']:
                print('\n  finished.')
                return
            time.sleep(REFRESH)
    except KeyboardInterrupt:
        print('\nstopped watching (the harvest itself is unaffected)')


if __name__ == '__main__':
    main()
