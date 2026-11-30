"""Seed for part 17 (net profit by shop): product costs on the demo products,
a Courier and an Advertising expense account, the courier cost rule on the
demo shop (the video adds the gateway fee itself), and a Meta Ads vendor.
Run after the module update (whose migration gives old shop orders their
cost). Idempotent."""
from rpc_helpers import kw, sql

ctx = {'allowed_company_ids': [1]}


def account(code, name, kind):
    found = kw('account.account', 'search', [[('code', '=', code)]], context=ctx)
    return found[0] if found else kw('account.account', 'create', [{
        'code': code, 'name': name, 'account_type': kind}], context=ctx)


COSTS = {'MUG-001': 4.5, 'BOT-001': 9, 'TOTE-001': 7, 'WAL-001': 21, 'GIFT-001': 16}
for code, cost in COSTS.items():
    pid = int(sql("select id from product_product where default_code='%s'" % code))
    kw('product.product', 'write', [[pid], {'standard_price': cost}], context=ctx)
for pid in sql("select id from product_product where default_code like 'TSH-001-%'").split():
    kw('product.product', 'write', [[int(pid)], {'standard_price': 8}], context=ctx)
# Orders already in Odoo: their lines' cost, as the update's migration would.
lines = kw('sale.order.line', 'search_read', [[('order_id.ecommerce_backend_id', '=', 1), ('product_id', '!=', False)]],
           fields=['product_id'], context=ctx)
costs = {p['id']: p['standard_price'] for p in kw('product.product', 'read', [list({l['product_id'][0] for l in lines}), ['standard_price']], context=ctx)}
for line in lines:
    if costs.get(line['product_id'][0]):
        kw('sale.order.line', 'write', [[line['id']], {'ecommerce_unit_cost': costs[line['product_id'][0]]}], context=ctx)

courier = account('621000', 'Courier & Shipping', 'expense')
account('622000', 'Advertising', 'expense')
accrued = int(sql("select id from account_account where code_store->>'1'='211100'"))
kw('dotbd.ecommerce.cost.rule', 'unlink', [kw('dotbd.ecommerce.cost.rule', 'search', [[('backend_id', '=', 1)]])])
kw('dotbd.ecommerce.cost.rule', 'create', [{
    'backend_id': 1, 'name': 'Courier', 'cost_type': 'shipping', 'fixed_amount': 5,
    'account_id': courier, 'counterpart_account_id': accrued}])
if not kw('res.partner', 'search', [[('name', '=', 'Meta Ads')]]):
    kw('res.partner', 'create', [{'name': 'Meta Ads', 'is_company': True}])
print('seeded: courier rule, accounts, Meta Ads')
# An accountant sees journal items: Show Full Accounting Features for admin.
group = kw('ir.model.data', 'search_read', [[('module', '=', 'account'), ('name', '=', 'group_account_readonly')]],
           fields=['res_id'])[0]['res_id']
kw('res.users', 'write', [[2], {'group_ids': [(4, group)]}])
