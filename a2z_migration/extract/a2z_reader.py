# -*- coding: utf-8 -*-
"""
Read tables out of a phpMyAdmin MariaDB dump without importing it.

There is no MySQL on the machines involved, and standing one up to read a
one-time file is more moving parts than the job needs. Parsing is quote-aware
because the data contains brackets, commas and escaped quotes: phpMyAdmin
writes

    INSERT INTO `t` (`a`,`b`) VALUES
    (1,'Plot # 3, Road # 7'),
    (2,'O\\'Brien');

so tuples must be found by tracking paren depth and quote state across lines.
Splitting on "),(" would corrupt any row whose data contains that text.
"""

import csv
import os
import re

# The dump to read. `A2Z_DUMP` is how migrate.py points this at a NEW dump
# without anyone editing code; the path below is only the fallback for the
# file this was first written against.
DEFAULT_DUMP = os.environ.get('A2Z_DUMP') or os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    'a2zbusiness_db_31.08.2026.sql')

_CREATE = re.compile(r'^CREATE TABLE(?: IF NOT EXISTS)? `([^`]+)`')
_COL = re.compile(r'^\s*`([^`]+)`\s+([^\s,]+)')
_INSERT = re.compile(r'^INSERT INTO `([^`]+)`')
_SKIP = ('PRIMARY', 'KEY', 'UNIQUE', 'CONSTRAINT', 'INDEX', 'FULLTEXT')
NULL = '\\N'          # what a real SQL NULL becomes in the CSV


def columns(table, path=DEFAULT_DUMP):
    """Column names of one table, in declaration order."""
    cols, inside = [], False
    with open(path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            if not inside:
                m = _CREATE.match(line)
                if m and m.group(1) == table:
                    inside = True
                continue
            if line.startswith(')'):
                break
            m = _COL.match(line)
            if m and not line.lstrip().startswith(_SKIP):
                cols.append(m.group(1))
    if not cols:
        raise KeyError('table %r not found in %s' % (table, path))
    return cols


def _split(buf):
    """One (...) payload -> field values. Unquoted NULL stays distinguishable
    from the literal string 'NULL', which appears in real data."""
    out, cur, quoted, in_str, esc = [], [], False, False, False
    for ch in buf:
        if in_str:
            if esc:
                cur.append({'n': '\n', 't': '\t', 'r': '\r', '0': '\0'}.get(ch, ch))
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == "'":
                in_str = False
            else:
                cur.append(ch)
            continue
        if ch == "'":
            in_str = True
            quoted = True
        elif ch == ',':
            value = ''.join(cur).strip()
            out.append(NULL if (not quoted and value == 'NULL') else value)
            cur, quoted = [], False
        else:
            cur.append(ch)
    value = ''.join(cur).strip()
    out.append(NULL if (not quoted and value == 'NULL') else value)
    return out


def rows(table, path=DEFAULT_DUMP):
    """Yield each row of `table` as a dict."""
    cols = columns(table, path)
    want = re.compile(r'^INSERT INTO `%s`' % re.escape(table))
    inside, depth, in_str, esc, buf = False, 0, False, False, []
    with open(path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            if not inside:
                if not want.match(line):
                    continue
                idx = line.find(' VALUES')
                line = line[idx + 7:] if idx != -1 else ''
                inside, depth, in_str, esc, buf = True, 0, False, False, []
            for ch in line:
                if in_str:
                    buf.append(ch)
                    if esc:
                        esc = False
                    elif ch == '\\':
                        esc = True
                    elif ch == "'":
                        in_str = False
                    continue
                if ch == "'":
                    in_str = True
                    buf.append(ch)
                elif ch == '(':
                    depth += 1
                    if depth == 1:
                        buf = []
                    else:
                        buf.append(ch)
                elif ch == ')':
                    depth -= 1
                    if depth == 0:
                        values = _split(''.join(buf))
                        if len(values) == len(cols):
                            yield dict(zip(cols, values))
                        buf = []
                    else:
                        buf.append(ch)
                elif ch == ';' and depth <= 0:
                    inside = False
                    break
                elif depth >= 1:
                    buf.append(ch)


def to_csv(table, target_dir, path=DEFAULT_DUMP):
    """Write one table to <target_dir>/<table>.csv. Returns the row count."""
    cols = columns(table, path)
    os.makedirs(target_dir, exist_ok=True)
    out = os.path.join(target_dir, '%s.csv' % table)
    n = 0
    with open(out, 'w', newline='', encoding='utf-8') as fh:
        writer = csv.DictWriter(fh, fieldnames=cols)
        writer.writeheader()
        for row in rows(table, path):
            writer.writerow(row)
            n += 1
    return n
