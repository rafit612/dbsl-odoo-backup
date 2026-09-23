#!/usr/bin/env python3
"""Odoo 20 removed `ir.attachment.datas`. Rewrite writes to `raw`.

`_check_contents` does:
    if 'datas' in values:
        warnings.warn("Use raw, datas has beeen removed")
        values.pop('datas')   # ignoring

so an attachment created with `datas` is stored with NO CONTENT. There is
no error -- just an empty file. Every generated PDF, payslip and export
would be silently blank.

`raw` takes plain bytes, so the base64 layer goes away:
    'datas': base64.b64encode(pdf)            -> 'raw': pdf
    'datas': base64.b64encode(pdf).decode(..) -> 'raw': pdf
    'datas': some_b64_variable                -> 'raw': base64.b64decode(some_b64_variable)
"""
import re, sys, os

DATAS_KEY = re.compile(r"""(['"])datas\1(\s*:\s*)""")


def match_call(src, i, fname):
    """If src[i:] starts with `fname(`, return (inner_expr, end_index)."""
    if not src.startswith(fname + '(', i):
        return None
    j = i + len(fname) + 1
    depth, start = 1, j
    while j < len(src) and depth:
        c = src[j]
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
        elif c in '\'"':
            q = c
            j += 1
            while j < len(src) and src[j] != q:
                j += 2 if src[j] == '\\' else 1
        j += 1
    if depth:
        return None
    inner = src[start:j - 1].strip()
    # swallow a trailing .decode(...) -- raw takes bytes
    m = re.match(r"\s*\.decode\([^)]*\)", src[j:])
    if m:
        j += m.end()
    return inner, j


def read_expr(src, i):
    """Read a simple expression (identifier/attribute/call/subscript)."""
    m = re.match(r"[A-Za-z_][\w.]*", src[i:])
    if not m:
        return None
    j = i + m.end()
    while j < len(src) and src[j] in '([':
        close = {'(': ')', '[': ']'}[src[j]]
        depth, k = 1, j + 1
        while k < len(src) and depth:
            if src[k] in '([':
                depth += 1
            elif src[k] in ')]':
                depth -= 1
            k += 1
        if depth:
            return None
        j = k
    return src[i:j], j


def process(path, apply_):
    src = open(path, encoding='utf-8').read()
    if "'datas'" not in src and '"datas"' not in src:
        return 0, []
    out, pos, n, notes = [], 0, 0, []
    for m in DATAS_KEY.finditer(src):
        if m.start() < pos:
            continue
        i = m.end()
        call = match_call(src, i, 'base64.b64encode')
        if call:
            inner, end = call
            repl = f"{m.group(1)}raw{m.group(1)}{m.group(2)}{inner}"
        else:
            ex = read_expr(src, i)
            if not ex:
                notes.append(('could not parse, left alone', src[m.start():m.start() + 70].replace(chr(10), ' ')))
                continue
            expr, end = ex
            repl = f"{m.group(1)}raw{m.group(1)}{m.group(2)}base64.b64decode({expr})"
        out.append(src[pos:m.start()])
        out.append(repl)
        pos = end
        n += 1
    if not n:
        return 0, notes
    out.append(src[pos:])
    new_src = ''.join(out)
    if 'base64.b64decode(' in new_src and not re.search(r'^\s*import base64', new_src, re.M):
        notes.append(('NEEDS "import base64"', path))
    if apply_:
        open(path, 'w', encoding='utf-8').write(new_src)
    return n, notes


apply_ = '--apply' in sys.argv
total = 0
for p in [a for a in sys.argv[1:] if a != '--apply']:
    c, notes = process(p, apply_)
    total += c
    if c:
        print(f"  {c:3}  {os.path.relpath(p)}")
    for k, v in notes:
        print(f"       ! {k}: {v}")
print(f"{'APPLIED' if apply_ else 'DRY RUN'}: {total} 'datas' write sites -> 'raw'")
