#!/usr/bin/env python3
"""Pass 2a: rewrite the Odoo button `icon="fa-X"` attribute.

Odoo 20's view_button.js does:
    icon.class = "o_button_icon oi"
    ... t-att-data-icon="this.icon.name"
so `icon="fa-eye"` becomes data-icon="fa-eye" -- no such ligature, so the
button renders with no icon at all, silently. The attribute now takes a bare
Material Symbols name: icon="visibility".

Only the `icon=` attribute is touched. `class=` was handled in pass 1, and
paired python/JS value+template sites are done by hand -- changing a value
without its template breaks the pair.
"""
import re, sys, os, importlib.util, collections

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('m', os.path.join(HERE, 'fa_to_oi_map.py'))
M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
MAP = M.MAP

ICON_ATTR = re.compile(r'''(\bicon\s*=\s*)(["'])fa-([a-z0-9-]+)\2''')

def main():
    root, apply_ = sys.argv[1], '--apply' in sys.argv
    n = collections.Counter(); unmapped = collections.Counter()
    for dp, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('.git', 'node_modules', '__pycache__')]
        for fn in files:
            if not fn.endswith('.xml'):
                continue
            p = os.path.join(dp, fn)
            try:
                src = open(p, encoding='utf-8').read()
            except (UnicodeDecodeError, OSError):
                continue
            if 'icon=' not in src or 'fa-' not in src:
                continue

            def repl(m):
                key = m.group(3)
                if key not in MAP:
                    unmapped[key] += 1
                    return m.group(0)
                t = MAP[key]
                n['attrs'] += 1
                return f'{m.group(1)}{m.group(2)}{t}{m.group(2)}'

            new = ICON_ATTR.sub(repl, src)
            if new != src:
                n['files'] += 1
                if apply_:
                    open(p, 'w', encoding='utf-8').write(new)
    print(f"{'APPLIED' if apply_ else 'DRY RUN'}: {n['attrs']} icon= attributes in {n['files']} files")
    if unmapped:
        print("unmapped (left alone):")
        for k, c in unmapped.most_common():
            print(f"   fa-{k}  x{c}")

main()
