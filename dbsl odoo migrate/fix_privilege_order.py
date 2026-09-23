#!/usr/bin/env python3
"""Move res.groups.privilege records after the ir.module.category they ref.

Odoo resolves XML ids in file order, so a privilege that references a
category defined later in the same file fails with
    ValueError: External ID not found in the system: <module>.<category>
"""
import re, sys, os

REC = re.compile(r'(?:[ \t]*<!--.*?-->\s*\n)?[ \t]*<record\b.*?</record>\s*\n', re.S)


def process(path):
    src = open(path, encoding='utf-8').read()
    recs = list(REC.finditer(src))
    privs, cats = {}, {}
    for m in recs:
        t = m.group(0)
        idm = re.search(r'id="([^"]+)"', t)
        if not idm:
            continue
        rid = idm.group(1)
        if 'model="res.groups.privilege"' in t:
            cref = re.search(r'name="category_id"\s+ref="([^"]+)"', t)
            if cref and '.' not in cref.group(1):
                privs[rid] = (m.start(), m.end(), cref.group(1))
        elif 'model="ir.module.category"' in t:
            cats[rid] = (m.start(), m.end())

    moves = [(s, e, cats[c][1]) for rid, (s, e, c) in privs.items()
             if c in cats and cats[c][0] > s]
    if not moves:
        return False
    # apply from the end so earlier offsets stay valid
    for s, e, dest in sorted(moves, key=lambda x: -x[0]):
        block = src[s:e]
        src = src[:s] + src[e:]
        dest -= (e - s)
        src = src[:dest] + '\n' + block + src[dest:]
    src = re.sub(r'\n{3,}', '\n\n', src)
    open(path, 'w', encoding='utf-8').write(src)
    return True


for p in sys.argv[1:]:
    print(f"  {'reordered' if process(p) else 'ok already'}  {os.path.relpath(p)}")
