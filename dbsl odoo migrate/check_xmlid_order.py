#!/usr/bin/env python3
"""Find XML ids referenced before they are defined, per module.

Odoo loads a module's `data` files in manifest order and resolves xml ids
as it goes, so a forward reference fails at install with
    ValueError: External ID not found in the system: <module>.<id>
"""
import ast, os, re, sys

DEF = re.compile(r'<(?:record|menuitem|template|report|act_window)\b[^>]*\bid="([^"]+)"')
REF = re.compile(r'(?:\bref="([^"]+)"|\bparent="([^"]+)"|\baction="([^"]+)"|ref\(\s*[\'"]([^\'"]+)[\'"]\s*\))')

root = sys.argv[1]
problems = 0
for mod in sorted(os.listdir(root)):
    mf = os.path.join(root, mod, '__manifest__.py')
    if not os.path.isfile(mf):
        continue
    try:
        man = ast.literal_eval(open(mf).read())
    except Exception:
        continue
    defined, bad = set(), []
    for rel in man.get('data', []):
        p = os.path.join(root, mod, rel)
        if not os.path.isfile(p) or not rel.endswith('.xml'):
            continue
        src = open(p, encoding='utf-8', errors='replace').read()
        here = set(DEF.findall(src))
        for m in REF.finditer(src):
            r = next(g for g in m.groups() if g)
            if '.' in r:           # other module, resolved by dependency order
                continue
            # auto-generated ids (ir.model / ir.model.fields records) exist
            # before any data file loads; URLs are not xml ids at all
            if r.startswith(('model_', 'field_', '/', 'http')) or r == 'base_url':
                continue
            if r not in defined and r not in here:
                bad.append((rel, r))
        defined |= here
    if bad:
        problems += 1
        print(f"  {mod}")
        for rel, r in dict.fromkeys(bad):
            print(f"      {rel}  ->  {r}")
print(f"\nmodules with forward references: {problems}")
