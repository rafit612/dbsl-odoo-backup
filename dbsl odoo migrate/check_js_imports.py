#!/usr/bin/env python3
"""Verify every symbol our JS imports from Odoo core actually exists.

A missing export is silently `undefined` in the browser until something
touches it, then it is a console TypeError far from the cause -- exactly
how `ActionManagerPlugin` (removed in Odoo 20) surfaced as
    TypeError: Cannot read properties of undefined (reading 'id')
"""
import os, re, sys, json

ODOO = sys.argv[1]
ADDONS = sys.argv[2]

# map "@web/..." -> real file
def resolve(spec):
    if not spec.startswith('@'):
        return None
    addon, _, rest = spec[1:].partition('/')
    if not rest:
        return None
    for base in (os.path.join(ODOO, 'addons'), os.path.join(ODOO, 'odoo', 'addons')):
        p = os.path.join(base, addon, 'static', 'src', rest)
        for cand in (p + '.js', os.path.join(p, 'index.js')):
            if os.path.isfile(cand):
                return cand
    return None

EXPORT = re.compile(
    r'^export\s+(?:async\s+)?(?:(?:default\s+)?(?:class|function|const|let|var)\s+([A-Za-z_$][\w$]*)|\{([^}]*)\})',
    re.M)

def exports_of(path):
    try:
        s = open(path, encoding='utf-8').read()
    except OSError:
        return None
    names = set()
    for m in EXPORT.finditer(s):
        if m.group(1):
            names.add(m.group(1))
        elif m.group(2):
            for part in m.group(2).split(','):
                part = part.strip()
                if not part:
                    continue
                names.add(part.split(' as ')[-1].strip())
    # re-exports
    for m in re.finditer(r'^export\s+\*\s+from\s+["\']([^"\']+)["\']', s, re.M):
        t = resolve(m.group(1))
        if t:
            sub = exports_of(t)
            if sub:
                names |= sub
    return names

IMPORT = re.compile(r'import\s+\{([^}]+)\}\s+from\s+["\'](@[^"\']+)["\']')
cache, problems, checked = {}, [], 0
for dp, dirs, fs in os.walk(ADDONS):
    dirs[:] = [d for d in dirs if d not in ('.git', 'node_modules', 'lib')]
    for f in fs:
        if not f.endswith('.js'):
            continue
        p = os.path.join(dp, f)
        try:
            src = open(p, encoding='utf-8').read()
        except OSError:
            continue
        for m in IMPORT.finditer(src):
            spec = m.group(2)
            if spec.startswith('@odoo/'):
                continue
            target = resolve(spec)
            if target is None:
                problems.append((p, spec, '(module path not found)'))
                continue
            if target not in cache:
                cache[target] = exports_of(target) or set()
            have = cache[target]
            for name in m.group(1).split(','):
                name = name.strip().split(' as ')[0].strip()
                if not name:
                    continue
                checked += 1
                if name not in have:
                    problems.append((p, spec, name))
print(f"symbols checked: {checked}")
print(f"unresolved: {len(problems)}")
seen = set()
for p, spec, name in problems:
    key = (spec, name)
    if key in seen:
        continue
    seen.add(key)
    print(f"  {name:32} from {spec:52} e.g. {os.path.relpath(p, ADDONS)}")
