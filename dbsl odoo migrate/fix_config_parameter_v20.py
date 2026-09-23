#!/usr/bin/env python3
"""Odoo 20 replaced ir.config_parameter get_param/set_param with typed accessors.

    AttributeError: 'ir.config_parameter' object has no attribute 'get_param'

get_str/get_int/get_bool/get_float and set_str/set_int/set_bool/set_float.

The rename alone is NOT equivalent: `get_param(key)` defaulted to **False**,
`get_str(key)` defaults to **''**. So a one-argument call gets an explicit
`, False` to preserve exactly what the old code saw.
"""
import re, sys, os

CALL = re.compile(r'\.(get_param|set_param)\s*\(')


def split_args(src, i):
    """i points just past '('. Return (args_text, end_index_after_')')."""
    depth, j, start = 1, i, i
    while j < len(src) and depth:
        c = src[j]
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
            if not depth:
                break
        elif c in '\'"':
            q, j = c, j + 1
            while j < len(src) and src[j] != q:
                j += 2 if src[j] == '\\' else 1
        j += 1
    return src[start:j], j + 1


def top_level_commas(a):
    depth, n = 0, 0
    i = 0
    while i < len(a):
        c = a[i]
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
        elif c in '\'"':
            q, i = c, i + 1
            while i < len(a) and a[i] != q:
                i += 2 if a[i] == '\\' else 1
        elif c == ',' and depth == 0:
            n += 1
        i += 1
    return n


def process(path, apply_):
    src = open(path, encoding='utf-8').read()
    out, pos, n = [], 0, 0
    for m in CALL.finditer(src):
        if m.start() < pos:
            continue
        # never rewrite prose: a python comment describing the OLD behaviour
        # is documentation, not a call site
        line_start = src.rfind('\n', 0, m.start()) + 1
        if '#' in src[line_start:m.start()]:
            continue
        args, end = split_args(src, m.end())
        name = m.group(1)
        if name == 'set_param':
            new = f'.set_str({args})'
        else:
            # preserve the old default of False for 1-arg calls
            if top_level_commas(args) == 0 and args.strip():
                new = f'.get_str({args}, False)'
            else:
                new = f'.get_str({args})'
        out.append(src[pos:m.start()])
        out.append(new)
        pos = end
        n += 1
    if not n:
        return 0
    out.append(src[pos:])
    if apply_:
        open(path, 'w', encoding='utf-8').write(''.join(out))
    return n


apply_ = '--apply' in sys.argv
total = 0
for p in [a for a in sys.argv[1:] if a != '--apply']:
    c = process(p, apply_)
    total += c
    if c:
        print(f"  {c:3}  {os.path.relpath(p)}")
print(f"{'APPLIED' if apply_ else 'DRY RUN'}: {total} calls converted")
