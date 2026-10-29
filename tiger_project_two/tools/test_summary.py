"""Group the failures of an Odoo test log by cause: python3 tools/test_summary.py <logfile>"""
import collections
import re
import sys

log = open(sys.argv[1]).read()
parts = re.split(r'\n(?=\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ \d+ (?:INFO|ERROR|WARNING|CRITICAL) )', log)
causes = collections.defaultdict(list)
for part in parts:
    match = re.search(r': (ERROR|FAIL): (\S+)', part.split('\n')[0])
    if not match:
        continue
    lines = [line for line in part.split('\n') if line.strip()]
    exc = next((l for l in reversed(lines) if re.match(r'^\w[\w.]*(Error|Exception|Failure)\b', l)), lines[-1])
    where = [l.strip() for l in lines if 'File "' in l and '/dotbd_' in l]
    causes[exc[:200]].append((match.group(2), where[-1][-120:] if where else ''))
for exc, tests in sorted(causes.items(), key=lambda kv: -len(kv[1])):
    print(len(tests), exc)
    print('    ', tests[0][0], '|', tests[0][1])
