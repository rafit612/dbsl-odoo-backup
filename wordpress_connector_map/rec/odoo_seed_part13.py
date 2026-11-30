"""Seed for parts 13-14: Green Leaf's warehouse holds 10 mugs (for "stock of
all companies"), and an analytic account for the DBSL shop."""
from rpc_helpers import kw

CTX = {'allowed_company_ids': [1, 2]}
mug = kw('product.product', 'search', [[('default_code', '=', 'MUG-001')]])[0]
gl_loc = kw('stock.warehouse', 'read', [[2], ['lot_stock_id']], context=CTX)[0]['lot_stock_id'][0]
q = kw('stock.quant', 'create', [{'product_id': mug, 'location_id': gl_loc, 'inventory_quantity': 10}],
       context=dict(CTX, inventory_mode=True))
kw('stock.quant', 'action_apply_inventory', [[q]], context=dict(CTX, inventory_mode=True))
plan = kw('account.analytic.plan', 'search', [[('name', '=', 'Shops')]]) or [kw('account.analytic.plan', 'create', [{'name': 'Shops'}])]
if not kw('account.analytic.account', 'search', [[('name', '=', 'DBSL Demo Store')]]):
    kw('account.analytic.account', 'create', [{'name': 'DBSL Demo Store', 'plan_id': plan[0], 'company_id': 1}])
print('seeded')
