#!/usr/bin/env python3
"""Fold the add-on modules into their connector: one WordPress module, one Shopify module.

    python3 merge_addons.py TREE        e.g. .../odoo_19.0.20260626/custom_addons

* models/tests/wizard files move into the connector (renamed <addon>_<file> when the name is taken);
* views/data/security XML move as <addon>_<file>.xml, appended to the manifest's data in the add-on's order;
* access CSV rows are appended to the connector's CSV;
* every `dotbd_<addon>.` reference becomes `dotbd_<connector>.`;
* depends = union, the add-on folders are deleted;
* a pre-migrate script moves an existing database's add-on records onto the connector.
"""
import ast
import os
import re
import shutil
import sys

FAMILIES = {
    'dotbd_wordpress_connector': ['dotbd_wordpress_stock', 'dotbd_wordpress_account', 'dotbd_wordpress_delivery',
                                  'dotbd_wordpress_loyalty', 'dotbd_wordpress_mrp'],
    'dotbd_shopify_connector': ['dotbd_shopify_stock', 'dotbd_shopify_account', 'dotbd_shopify_crm', 'dotbd_shopify_mrp'],
}
PACKAGES = ('models', 'tests', 'wizard', 'controllers')

MIGRATE = '''"""The add-on modules were folded into this module: their records, models and
fields now belong to it, and the old module entries are marked uninstalled."""

ADDONS = %r


def migrate(cr, version):
    cr.execute("SELECT name FROM ir_module_module WHERE name IN %%s AND state IN ('installed', 'to upgrade', 'to remove')", (tuple(ADDONS),))
    installed = [r[0] for r in cr.fetchall()]
    if not installed:
        return
    cr.execute("""UPDATE ir_model_data d SET module = %%s
                  WHERE d.module IN %%s AND NOT EXISTS (
                      SELECT 1 FROM ir_model_data o WHERE o.module = %%s AND o.name = d.name)""",
               (%r, tuple(installed), %r))
    cr.execute("DELETE FROM ir_model_data WHERE module IN %%s", (tuple(installed),))
    cr.execute("UPDATE ir_module_module SET state = 'uninstalled', latest_version = NULL WHERE name IN %%s",
               (tuple(installed),))
'''


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def write(path, text):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def xml_ids(path):
    text = read(path)
    if path.endswith('.csv'):
        return {line.split(',')[0] for line in text.splitlines()[1:] if line.strip()}
    return set(re.findall(r'<(?:record|template|menuitem|act_window|report)\b[^>]*\bid="([\w.]+)"', text))


def all_ids(module_dir):
    ids = set()
    for root, _d, files in os.walk(module_dir):
        if '/static' in root or '/migrations' in root:
            continue
        for f in files:
            if f.endswith(('.xml', '.csv')):
                ids |= {i for i in xml_ids(os.path.join(root, f)) if '.' not in i}
    return ids


def merge(tree, connector, addons):
    cdir = os.path.join(tree, connector)
    cman_path = os.path.join(cdir, '__manifest__.py')
    cman_src = read(cman_path)
    cman = ast.literal_eval(cman_src)
    depends, data = list(cman['depends']), list(cman.get('data', []))
    taken_ids = all_ids(cdir)
    renames = {}           # odoo.addons.<addon>.<pkg>.<file> -> odoo.addons.<connector>.<pkg>.<newfile>
    present = [a for a in addons if os.path.isdir(os.path.join(tree, a))]
    for addon in present:
        adir = os.path.join(tree, addon)
        short = addon.rsplit('_', 1)[1]
        aman = ast.literal_eval(read(os.path.join(adir, '__manifest__.py')))
        clash = all_ids(adir) & taken_ids
        if clash:
            sys.exit('%s: XML ids already used by %s: %s' % (addon, connector, sorted(clash)))
        taken_ids |= all_ids(adir)
        for dep in aman['depends']:
            if dep not in depends and dep != connector and dep not in addons:
                depends.append(dep)
        # python packages
        for pkg in PACKAGES:
            src = os.path.join(adir, pkg)
            if not os.path.isdir(src):
                continue
            dst = os.path.join(cdir, pkg)
            os.makedirs(dst, exist_ok=True)
            if not os.path.exists(os.path.join(dst, '__init__.py')):
                write(os.path.join(dst, '__init__.py'), '')
                ci = read(os.path.join(cdir, '__init__.py'))
                write(os.path.join(cdir, '__init__.py'), ci.rstrip('\n') + '\nfrom . import %s\n' % pkg)
            imports, local, copied = [], {}, []
            for line in read(os.path.join(src, '__init__.py')).splitlines():
                m = re.match(r'from \. import (.+)$', line.strip())
                if m:
                    imports += [n.strip() for n in m.group(1).split(',')]
            for name in imports:
                new = name if not os.path.exists(os.path.join(dst, name + '.py')) else '%s_%s' % (short, name)
                shutil.copy(os.path.join(src, name + '.py'), os.path.join(dst, new + '.py'))
                renames['odoo.addons.%s.%s.%s' % (addon, pkg, name)] = 'odoo.addons.%s.%s.%s' % (connector, pkg, new)
                local[name] = new
                copied.append(os.path.join(dst, new + '.py'))
                init = os.path.join(dst, '__init__.py')
                write(init, read(init).rstrip('\n') + '\nfrom . import %s\n' % new)
            for f in os.listdir(src):    # non-imported helpers (e.g. tests/common.py)
                if f.endswith('.py') and f != '__init__.py' and f[:-3] not in imports:
                    new = f if not os.path.exists(os.path.join(dst, f)) else '%s_%s' % (short, f)
                    shutil.copy(os.path.join(src, f), os.path.join(dst, new))
                    renames['odoo.addons.%s.%s.%s' % (addon, pkg, f[:-3])] = \
                        'odoo.addons.%s.%s.%s' % (connector, pkg, new[:-3])
                    local[f[:-3]] = new[:-3]
                    copied.append(os.path.join(dst, new))
            for path in copied:
                text = read(path)
                for old, new in local.items():
                    if old != new:
                        text = re.sub(r'from \.%s import' % old, 'from .%s import' % new, text)
                write(path, text)
        # data files, in the add-on's order
        for rel in aman.get('data', []):
            folder, name = os.path.split(rel)
            new_rel = os.path.join(folder, '%s_%s' % (short, name))
            os.makedirs(os.path.join(cdir, folder), exist_ok=True)
            if name.endswith('.csv'):      # the file name is the model: keep it, in a sub-folder
                new_rel = os.path.join(folder, short, name)
                os.makedirs(os.path.join(cdir, folder, short), exist_ok=True)
            shutil.copy(os.path.join(adir, rel), os.path.join(cdir, new_rel))
            data.append(new_rel)
        # docs
        if os.path.isdir(os.path.join(adir, 'doc')):
            os.makedirs(os.path.join(cdir, 'doc'), exist_ok=True)
            for f in os.listdir(os.path.join(adir, 'doc')):
                shutil.copy(os.path.join(adir, 'doc', f), os.path.join(cdir, 'doc', '%s_%s' % (short, f)))
        shutil.rmtree(adir)
    if not present:
        return
    # references: module names and python paths, in the connector and the hub
    targets = [cdir, os.path.join(tree, 'dotbd_ecommerce_hub')]
    for target in targets:
        for root, _d, files in os.walk(target):
            if '/static/' in root + '/' or '/migrations' in root:
                continue
            for f in files:
                if not f.endswith(('.py', '.xml', '.csv')) or f == '__manifest__.py':
                    continue
                path = os.path.join(root, f)
                text = new = read(path)
                for old, repl in renames.items():
                    new = new.replace(old, repl)
                for addon in addons:
                    new = re.sub(r'\b%s\b' % addon, connector, new)
                if new != text:
                    write(path, new)
    # manifest
    parts = cman['version'].split('.')
    new_version = '.'.join(parts[:3] + [str(int(parts[3]) + 1), '0'])
    cman_src = re.sub(r"('version':\s*)'[^']*'", lambda m: m.group(1) + repr(new_version), cman_src, count=1)
    cman_src = re.sub(r"('depends':\s*)\[[^\]]*\]", lambda m: m.group(1) + repr(depends), cman_src, count=1, flags=re.S)
    cman_src = re.sub(r"('data':\s*)\[.*?\n\s*\]", lambda m: m.group(1) + '[\n' + ''.join(
        "        %r,\n" % d for d in data) + '    ]', cman_src, count=1, flags=re.S)
    write(cman_path, cman_src)
    mig = os.path.join(cdir, 'migrations', new_version)
    os.makedirs(mig, exist_ok=True)
    write(os.path.join(mig, 'pre-migrate.py'), MIGRATE % (present, connector, connector))
    print('merged %s into %s %s, depends %s' % (', '.join(present), connector, new_version, depends))


def main():
    tree = sys.argv[1]
    for connector, addons in FAMILIES.items():
        merge(tree, connector, addons)


if __name__ == '__main__':
    main()
