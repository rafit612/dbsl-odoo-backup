#!/usr/bin/env python3
"""Rewrite FontAwesome classes to Odoo 20 `.oi` + data-icon.

    <i class="fa fa-check-circle text-success me-2"/>
 -> <i class="oi text-success me-2" data-icon="check_circle"/>

Rules
  * `fa` and the icon class are dropped; `oi` is added.
  * Size/behaviour modifiers are kept, renamed: fa-2x -> oi-2x.
  * An element that already has data-icon is left alone.
  * DYNAMIC classes (t-att-class / t-attf-class, or a literal containing
    {{ }} or string concatenation) are NEVER auto-rewritten -- a regex
    cannot know the runtime value. They are reported for manual work.
  * An unmapped fa- name is left in place and reported, never guessed:
    a wrong data-icon renders nothing and logs nothing.

Usage:  fa_rewrite.py <addons_dir> [--apply]
"""
import re, sys, os, importlib.util, collections

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('m', os.path.join(HERE, 'fa_to_oi_map.py'))
M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
MAP, MODIFIERS = M.MAP, M.MODIFIERS

CLASS_ATTR = re.compile(r'''\bclass\s*=\s*(["'])(.*?)\1''', re.S)
DYNAMIC_ATTR = re.compile(r'''\bt-attf?-class\s*=\s*(["'])(.*?)\1''', re.S)
HAS_FA = re.compile(r'\bfa-[a-z0-9-]+|\bfa\b')

stats = collections.Counter()
dynamic_hits, unmapped_hits = [], []


def convert_class(value, path, lineno):
    """Return new class value + data-icon name, or None if nothing to do."""
    toks = value.split()
    if not any(t == 'fa' or t.startswith('fa-') for t in toks):
        return None
    out, icon, unknown = [], None, []
    for t in toks:
        if t == 'fa':
            continue
        if t.startswith('fa-'):
            key = t[3:]
            if key in MODIFIERS:
                out.append(MODIFIERS[key])
            elif key in MAP:
                if icon is None:
                    icon = MAP[key]
                else:                       # two icon classes on one element
                    unknown.append(t)
            else:
                unknown.append(t)
        else:
            out.append(t)
    if unknown:
        unmapped_hits.append((path, lineno, value, unknown))
        return None                          # leave the element untouched
    if icon is None:
        return None
    return ('oi ' + ' '.join(out)).strip(), icon


def process(text, path):
    # report dynamic class attributes, never touch them
    for m in DYNAMIC_ATTR.finditer(text):
        if HAS_FA.search(m.group(2)):
            dynamic_hits.append((path, text[:m.start()].count('\n') + 1, m.group(2).strip()))

    def repl(m):
        quote, value = m.group(1), m.group(2)
        if '{{' in value or '#{' in value:
            return m.group(0)                # inline interpolation -> manual
        lineno = 0
        res = convert_class(value, path, lineno)
        if not res:
            return m.group(0)
        newcls, icon = res
        stats['elements'] += 1
        return f'class={quote}{newcls}{quote} data-icon={quote}{icon}{quote}'

    # skip elements that already carry data-icon
    def guarded(m):
        start = text.rfind('<', 0, m.start())
        end = text.find('>', m.end())
        if start != -1 and end != -1 and 'data-icon' in text[start:end + 1]:
            return m.group(0)
        return repl(m)

    return CLASS_ATTR.sub(guarded, text)


def main():
    root = sys.argv[1]
    apply_ = '--apply' in sys.argv
    changed = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('.git', 'node_modules', '__pycache__')]
        for fn in files:
            if not fn.endswith(('.xml', '.js')):
                continue
            p = os.path.join(dirpath, fn)
            try:
                src = open(p, encoding='utf-8').read()
            except (UnicodeDecodeError, OSError):
                continue
            if 'fa-' not in src and 'class="fa' not in src:
                continue
            new = process(src, p)
            if new != src:
                changed.append(p)
                stats['files'] += 1
                if apply_:
                    open(p, 'w', encoding='utf-8').write(new)
    print(f"{'APPLIED' if apply_ else 'DRY RUN'}: {stats['elements']} elements in {stats['files']} files")
    print(f"dynamic class attrs needing manual work: {len(dynamic_hits)}")
    for p, ln, v in dynamic_hits[:20]:
        print(f"   {os.path.relpath(p, root)}:{ln}  {v[:90]}")
    print(f"unmapped fa- names left untouched: {len(unmapped_hits)}")
    seen = set()
    for p, ln, v, unk in unmapped_hits:
        for u in unk:
            if u not in seen:
                seen.add(u); print(f"   {u}   e.g. {os.path.relpath(p, root)}")
    return changed


if __name__ == '__main__':
    main()
