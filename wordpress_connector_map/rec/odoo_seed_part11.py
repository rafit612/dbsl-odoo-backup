"""Seed for part 11: a "Coffee Gift Box" kit (2 mugs + 4 cork coasters) that is
not on the shop yet, and cork coasters in stock."""
from rpc_helpers import kw

Tmpl = 'product.template'
mug = kw('product.product', 'search', [[('default_code', '=', 'MUG-001')]])[0]
coaster = kw('product.product', 'search', [[('default_code', '=', 'CRK-001')]])[0]
box = kw(Tmpl, 'search', [[('default_code', '=', 'GIFT-001')]])
if not box:
    # from-shop context: the seed must not export it; the video does.
    box = [kw(Tmpl, 'create', [{'name': 'Coffee Gift Box', 'default_code': 'GIFT-001', 'type': 'consu',
                                'is_storable': True, 'list_price': 39.0, 'sale_ok': True}],
              context={'ecommerce_from_shop': True})]
    kw('mrp.bom', 'create', [{'product_tmpl_id': box[0], 'type': 'phantom', 'product_qty': 1,
                              'bom_line_ids': [(0, 0, {'product_id': mug, 'product_qty': 2}),
                                               (0, 0, {'product_id': coaster, 'product_qty': 4})]}])
loc = kw('stock.warehouse', 'read', [[1], ['lot_stock_id']])[0]['lot_stock_id'][0]
q = kw('stock.quant', 'create', [{'product_id': coaster, 'location_id': loc, 'inventory_quantity': 20}],
       context={'inventory_mode': True})
kw('stock.quant', 'action_apply_inventory', [[q]], context={'inventory_mode': True})
print('kit', box[0], kw('product.product', 'search_read', [[('product_tmpl_id', '=', box[0])]], fields=['qty_available', 'free_qty']))
