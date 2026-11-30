"""Copy Tiger's master data (names only) from the client's testing server to production (client 2026-11-30).

Customers, products with their selling price, attributes, variants and lot tracking, product categories, warehouses,
journals, chart of accounts. Never quantities, sales, purchases, payments or journal entries: production's books stay
empty. Everything is matched by name / code first, so running it again creates nothing twice.

Reads ~/tiger_master_data/testing_master_data.json (the export of the testing server).
    python3 tiger_copy_master.py           -> dry run: prints what it would create
    python3 tiger_copy_master.py --apply   -> creates it on production
"""
import json
import os
import sys

from tiger_api import call

APPLY = '--apply' in sys.argv
D = json.load(open(os.path.expanduser('~/tiger_master_data/testing_master_data.json')))
SKIP_PRODUCTS = {'Gift Card', 'Top-up eWallet', 'Standard delivery'}  # from apps production does not have
created = {}


def prod(model, method, **kw):
    return call(model, method, server='prod', **kw)


def read(model, fields, domain=None):
    return prod(model, 'search_read', domain=domain or [], fields=fields)


def create(model, vals, label):
    created.setdefault(model, []).append(label)
    if not APPLY:
        return 0
    return prod(model, 'create', vals_list=[vals])[0]


def norm(text):
    return (text or '').strip().lower()


# ------------------------------------------------------------------ accounts
accounts = read('account.account', ['code', 'name'])
by_name = {norm(a['name']): a['id'] for a in accounts}
codes = {a['code'] for a in accounts}
for acc in D['accounts']:
    if norm(acc['name']) in by_name:
        continue
    code = acc['code']
    while code in codes:  # a clash with the country chart: the next free code
        code = str(int(code) + 1)
    codes.add(code)
    by_name[norm(acc['name'])] = create('account.account', {
        'name': acc['name'], 'code': code, 'account_type': acc['account_type'], 'reconcile': acc['reconcile']},
        '%s %s' % (code, acc['name']))
testing_accounts = {a['id']: a['name'] for a in D['accounts']}

# ------------------------------------------------------------------ journals
journals = read('account.journal', ['code', 'name'])
have_codes = {j['code'] for j in journals}
have_names = {norm(j['name']) for j in journals}
for j in D['journals']:
    if j['code'] in have_codes or norm(j['name']) in have_names:
        continue
    vals = {'name': j['name'], 'code': j['code'], 'type': j['type']}
    if j['type'] in ('bank', 'cash') and j['default_account_id']:
        account = by_name.get(norm(testing_accounts.get(j['default_account_id'][0])))
        if account:
            vals['default_account_id'] = account
    create('account.journal', vals, '%s %s (%s)' % (j['code'], j['name'], j['type']))

# ------------------------------------------------------------------ warehouses
warehouses = read('stock.warehouse', ['name', 'code'])
want = D['warehouses']
names = {norm(w['name']) for w in warehouses}
codes_wh = {w['code'] for w in warehouses}
for index, w in enumerate(want):
    if norm(w['name']) in names or w['code'] in codes_wh:
        continue
    if index == 0 and len(warehouses) == 1 and not any(norm(x['name']) in names for x in want):
        # the warehouse Odoo made on install becomes the first one of testing
        created.setdefault('stock.warehouse (renamed)', []).append('%s -> %s / %s' % (warehouses[0]['name'], w['name'], w['code']))
        if APPLY:
            prod('stock.warehouse', 'write', ids=[warehouses[0]['id']], vals={'name': w['name'], 'code': w['code']})
        continue
    create('stock.warehouse', {'name': w['name'], 'code': w['code']}, '%s (%s)' % (w['name'], w['code']))

# ------------------------------------------------------------------ product categories (parents first)
cats = {norm(c['complete_name']): c['id'] for c in read('product.category', ['complete_name'])}
for c in sorted(D['categories'], key=lambda c: c['complete_name'].count('/')):
    if norm(c['complete_name']) in cats:
        continue
    parent = ' / '.join(c['complete_name'].split(' / ')[:-1])
    vals = {'name': c['name'], 'property_cost_method': c['property_cost_method'],
            'property_valuation': c['property_valuation']}
    if parent:
        vals['parent_id'] = cats.get(norm(parent))
    cats[norm(c['complete_name'])] = create('product.category', vals, c['complete_name'])

# ------------------------------------------------------------------ attributes and values
attrs = {norm(a['name']): a['id'] for a in read('product.attribute', ['name'])}
t_attr = {a['id']: a for a in D['attributes']}
for a in D['attributes']:
    if norm(a['name']) not in attrs:
        attrs[norm(a['name'])] = create('product.attribute', {
            'name': a['name'], 'display_type': a['display_type'], 'create_variant': a['create_variant']}, a['name'])
values = {(v['attribute_id'][1].lower(), norm(v['name'])): v['id']
          for v in read('product.attribute.value', ['name', 'attribute_id'])} if APPLY or True else {}
t_values = {v['id']: v for v in D['attribute_values']}
for v in D['attribute_values']:
    key = (norm(v['attribute_id'][1]), norm(v['name']))
    if key not in values:
        values[key] = create('product.attribute.value', {
            'name': v['name'], 'attribute_id': attrs[norm(v['attribute_id'][1])], 'sequence': v['sequence']},
            '%s: %s' % (v['attribute_id'][1], v['name']))

# ------------------------------------------------------------------ products, variants and lot tracking
uoms = {norm(u['name']): u['id'] for u in read('uom.uom', ['name'])}
templates = {norm(t['name']): t['id'] for t in read('product.template', ['name'])}
t_lines = {}
for line in D['attribute_lines']:
    t_lines.setdefault(line['product_tmpl_id'][0], []).append(line)
for t in D['templates']:
    if t['name'] in SKIP_PRODUCTS or norm(t['name']) in templates or not t['active']:
        continue
    vals = {'name': t['name'], 'list_price': t['list_price'], 'type': t['type'], 'is_storable': t['is_storable'],
            'tracking': t['tracking'], 'categ_id': cats.get(norm(t['categ_id'][1])) if t['categ_id'] else False,
            'uom_id': uoms.get(norm(t['uom_id'][1])), 'sale_ok': t['sale_ok'], 'purchase_ok': t['purchase_ok'],
            'attribute_line_ids': [[0, 0, {
                'attribute_id': attrs[norm(line['attribute_id'][1])],
                'value_ids': [[6, 0, [values[(norm(line['attribute_id'][1]), norm(t_values[v]['name']))] for v in line['value_ids']]]],
            }] for line in t_lines.get(t['id'], [])]}
    if t['default_code']:
        vals['default_code'] = t['default_code']
    templates[norm(t['name'])] = create('product.template', vals, '%s (%s, %s, %s variants line(s))' % (
        t['name'], t['list_price'], t['tracking'], len(t_lines.get(t['id'], []))))

# variants: keep the combinations testing has, with their codes
t_ptav = {p['id']: (norm(p['attribute_id'][1]), norm(p['product_attribute_value_id'][1])) for p in D['ptav']}
wanted = {}
for v in D['variants']:
    if not v['active'] or v['product_tmpl_id'][1] in SKIP_PRODUCTS:
        continue
    combo = frozenset(t_ptav[i] for i in v['product_template_variant_value_ids'])
    wanted[(norm(v['product_tmpl_id'][1]), combo)] = v['default_code'] or False
if APPLY:
    p_ptav = {p['id']: (norm(p['attribute_id'][1]), norm(p['product_attribute_value_id'][1]))
              for p in read('product.template.attribute.value', ['attribute_id', 'product_attribute_value_id'])}
    archive, coded = [], 0
    for v in read('product.product', ['product_tmpl_id', 'product_template_variant_value_ids', 'default_code']):
        key = (norm(v['product_tmpl_id'][1]), frozenset(p_ptav[i] for i in v['product_template_variant_value_ids']))
        if key[0] not in {k[0] for k in wanted}:
            continue  # a product of the module (Discount, charges)
        if key not in wanted:
            archive.append(v['id'])
        elif wanted[key] and v['default_code'] != wanted[key]:
            prod('product.product', 'write', ids=[v['id']], vals={'default_code': wanted[key]})
            coded += 1
    if archive:
        prod('product.product', 'write', ids=archive, vals={'active': False})
    created['variants'] = ['%s kept as on testing, %s codes set, %s extra combinations archived' % (len(wanted), coded, len(archive))]
else:
    created['variants'] = ['%s variants to keep as on testing (%s with a code)' % (len(wanted), sum(1 for c in wanted.values() if c))]

# ------------------------------------------------------------------ customers
partners = {norm(p['name']) for p in read('res.partner', ['name'])}
for c in D['customers']:
    if norm(c['name']) in partners:
        continue
    partners.add(norm(c['name']))
    vals = {k: c[k] for k in ('name', 'is_company', 'phone', 'email', 'street', 'city', 'vat') if c.get(k)}
    vals['customer_rank'] = 1
    create('res.partner', vals, c['name'])

print('APPLIED' if APPLY else 'DRY RUN (nothing written)')
for model, labels in created.items():
    print('%-28s %4s  %s' % (model, len(labels), '; '.join(labels[:6]) + (' ...' if len(labels) > 6 else '')))
