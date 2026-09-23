#!/usr/bin/env python3
"""Strip invalid <group> attributes inside <search> views (Odoo 19+).

Odoo 20's RelaxNG for search views allows <group> with no attributes
(it wraps group-by <filter>s). `string` and `expand` are rejected:
    RELAXNG_ERR_INVALIDATTR: Invalid attribute string for element group

<group string="..."> remains valid in FORM views, so only the spans
between <search> and </search> are touched.
"""
import re, sys, os

SEARCH = re.compile(r'<search\b.*?</search>', re.S)
GROUP = re.compile(r'<group\b([^>]*)>')
DROP = re.compile(r'\s+(?:string|expand)="[^"]*"')


def process(path):
    src = open(path, encoding='utf-8').read()
    if '<search' not in src:
        return 0
    n = 0

    def fix_search(m):
        nonlocal n
        block = m.group(0)

        def fix_group(g):
            nonlocal n
            attrs = g.group(1)
            new = DROP.sub('', attrs)
            if new != attrs:
                n += 1
            return f'<group{new}>'

        return GROUP.sub(fix_group, block)

    out = SEARCH.sub(fix_search, src)
    if out != src:
        open(path, 'w', encoding='utf-8').write(out)
    return n


total = 0
for p in sys.argv[1:]:
    c = process(p)
    total += c
    if c:
        print(f"  {c:3} fixed  {os.path.relpath(p)}")
print("total <group> attrs stripped inside search views:", total)
