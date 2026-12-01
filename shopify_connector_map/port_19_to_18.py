#!/usr/bin/env python3
"""Copy the WordPress + Shopify connector modules (and the hub) from the Odoo 19
tree to the Odoo 18 tree and re-apply what differs in Odoo 18:

* SQL constraints: ``_x = models.Constraint(def, msg)`` -> ``_sql_constraints``;
* groups hang off ``category_id`` (no res.groups.privilege), ``users`` not
  ``user_ids``; actions/menus use ``groups_id`` not ``group_ids``;
* the cron progress API is ``_notify_progress`` (no ``_commit_progress``):
  a plain commit does the job;
* versions 18.0.*, no 19.0 migrations.

    python3 port_19_to_18.py            # all modules
"""
import os
import re
import shutil

BASE = '/home/odoo-dbsl/Downloads/odoo'
SRC, DST = BASE + '/odoo_19.0.20260626/custom_addons', BASE + '/odoo_18.0.20260626/custom_addons'
MODULES = sorted(m for m in os.listdir(SRC)
                 if m.startswith(('dotbd_shopify_', 'dotbd_wordpress_')) or m == 'dotbd_ecommerce_hub')

def _split_args(body):
    """'a' 'b', 'msg' -> ("'a' 'b'", "'msg'") — split on the top-level comma."""
    depth, quote, parts, cur = 0, None, [], ''
    for ch in body:
        if quote:
            cur += ch
            if ch == quote:
                quote = None
            continue
        if ch in '\'"':
            quote = ch
        elif ch in '([':
            depth += 1
        elif ch in ')]':
            depth -= 1
        elif ch == ',' and depth == 0:
            parts.append(cur.strip()); cur = ''
            continue
        cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


def port_constraints(src):
    """Each class's ``models.Constraint`` attributes become one ``_sql_constraints``
    list, placed where the class's first constraint was."""
    found, out, pos = [], [], 0
    for match in re.finditer(r"^([ \t]+)_(\w+) = models\.Constraint\(", src, re.M):
        depth, i, quote = 1, match.end(), None
        while depth:
            ch = src[i]
            if quote:
                if ch == quote:
                    quote = None
            elif ch in '\'"':
                quote = ch
            elif ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
            i += 1
        args = _split_args(src[match.end():i - 1])
        owner = src.rfind('\nclass ', 0, match.start())
        found.append((owner, match.group(1), match.group(2), args[0], args[1] if len(args) > 1 else "''"))
        out.append(src[pos:match.start()]); out.append('\x00%d\x00' % (len(found) - 1))
        pos = i + (1 if src[i:i + 1] == '\n' else 0)
    if not found:
        return src
    out.append(src[pos:])
    text = ''.join(out)
    done = set()
    for n, (owner, ind, _name, _sql, _msg) in enumerate(found):
        mark = '\x00%d\x00' % n
        if owner in done:
            text = text.replace(mark, '')
            continue
        done.add(owner)
        block = ind + '_sql_constraints = [\n' + ''.join(
            '%s    (%r, %s,\n%s     %s),\n' % (i2, nm, sql, i2, msg)
            for o2, i2, nm, sql, msg in found if o2 == owner) + ind + ']\n'
        text = text.replace(mark, block)
    return text


def port_file(path):
    with open(path, encoding='utf-8') as f:
        src = f.read()
    new = src
    if path.endswith('.py'):
        if 'models.Constraint(' in new:
            new = port_constraints(new)
        new = new.replace("self.env['ir.cron']._commit_progress(processed=len(lines))", 'self.env.cr.commit()')
        if path.endswith('__manifest__.py'):
            new = re.sub(r"'version': '19\.0\.", "'version': '18.0.", new)
    elif path.endswith('.xml'):
        # security: the privilege record becomes nothing, groups point at the category
        new = re.sub(r'\s*<!--[^>]*res\.groups\.privilege[^>]*-->', '', new)
        m = re.search(r'\s*<record id="(\w+)" model="res\.groups\.privilege">.*?<field name="category_id" '
                      r'ref="(\w+)"/>.*?</record>', new, re.S)
        if m:
            new = new.replace(m.group(0), '')
            new = new.replace('<field name="privilege_id" ref="%s"/>' % m.group(1),
                              '<field name="category_id" ref="%s"/>' % m.group(2))
        new = new.replace('<field name="user_ids" eval="[Command.link(ref(\'base.user_admin\'))]"/>',
                          '<field name="users" eval="[Command.link(ref(\'base.user_admin\'))]"/>')
        new = re.sub(r'<field name="group_ids" eval=', '<field name="groups_id" eval=', new)
    if new != src:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(new)


# Odoo 18 names: the sale order line's taxes are `tax_id` (19: `tax_ids`); a fiscal position maps
# taxes through account.fiscal.position.tax (19: the tax's fiscal_position_ids); HttpCase.url_open
# has no `method` (data= makes it a POST).
EDITS = {
    'dotbd_wordpress_connector/models/account_ecommerce_backend.py': [("values['tax_ids']", "values['tax_id']")],
    'dotbd_wordpress_connector/models/ecommerce_backend_fiscal.py': [("filtered('tax_ids')", "filtered('tax_id')"),
                                                                  ('line.tax_ids', 'line.tax_id')],
    'dotbd_shopify_connector/models/shopify_store_orders.py': [("'tax_ids': [Command.clear()]", "'tax_id': [Command.clear()]")],
    'dotbd_shopify_connector/models/shopify_store_advanced.py': [('in line.tax_ids]', 'in line.tax_id]')],
    'dotbd_shopify_connector/models/shopify_store_account.py': [
        ("values['tax_ids'] = [Command.set(taxes.ids)]", "values['tax_id'] = [Command.set(taxes.ids)]"),
        ("filtered('tax_ids')", "filtered('tax_id')"), ('fpos.map_tax(line.tax_ids)', 'fpos.map_tax(line.tax_id)'),
        ('mapped != line.tax_ids', 'mapped != line.tax_id'), ('line.tax_ids = mapped', 'line.tax_id = mapped'),
        ('sale_line.tax_ids.ids', 'sale_line.tax_id.ids')],
    'dotbd_wordpress_connector/tests/test_woo_fiscal_profit.py': [
        ("""cls.export_tax.write({'fiscal_position_ids': [Command.link(cls.fpos.id)],
                              'original_tax_ids': [Command.link(cls.vat.id)]})""",
         """cls.fpos.write({'tax_ids': [Command.create({'tax_src_id': cls.vat.id,
                                                     'tax_dest_id': cls.export_tax.id})]})"""),
        ('order_line.tax_ids', 'order_line.tax_id')],
    'dotbd_wordpress_connector/tests/test_woo_accounting.py': [('line.tax_ids', 'line.tax_id')],
    'dotbd_wordpress_connector/tests/test_woo_default_tax.py': [('assertFalse(line.tax_ids', 'assertFalse(line.tax_id')],
    'dotbd_shopify_connector/tests/test_shopify_account.py': [('order_line.tax_ids', 'order_line.tax_id')],
    'dotbd_wordpress_connector/tests/test_woo_webhook.py': [(", method='POST'", '')],
}


def apply_edits(dst_root):
    for rel, pairs in EDITS.items():
        path = os.path.join(dst_root, rel)
        if not os.path.exists(path):
            continue
        with open(path, encoding='utf-8') as f:
            text = f.read()
        for old, new in pairs:
            if old not in text:
                print('  ! not found in %s: %s' % (rel, old[:60]))
            text = text.replace(old, new)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)


def main():
    for name in os.listdir(DST):
        if (name.startswith(('dotbd_shopify_', 'dotbd_wordpress_')) or name == 'dotbd_ecommerce_hub') \
                and name not in MODULES:
            shutil.rmtree(os.path.join(DST, name))
            print('removed', name)
    for module in MODULES:
        dst = os.path.join(DST, module)
        if os.path.exists(dst):
            shutil.rmtree(dst)
        shutil.copytree(os.path.join(SRC, module), dst, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        mig = os.path.join(dst, 'migrations')
        if os.path.isdir(mig):
            shutil.rmtree(mig)
        for root, _dirs, files in os.walk(dst):
            for name in files:
                if name.endswith(('.py', '.xml')):
                    port_file(os.path.join(root, name))
        print('ported', module)
    apply_edits(DST)


if __name__ == '__main__':
    main()
