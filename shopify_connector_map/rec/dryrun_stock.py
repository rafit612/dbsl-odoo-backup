"""Live check of the Shopify stock bridge: locations, import, real-time push,
fulfilment both ways with tracking."""
import secrets
import time

from rpc import kw, sql
from shopq import q

results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print('%s %-50s %s' % ('PASS' if ok else 'FAIL', name, detail), flush=True)


def wait(fn, timeout=150):
    t0 = time.time()
    while time.time() - t0 < timeout:
        value = fn()
        if value:
            return value
        time.sleep(2)
    return None


def gql(query, variables=None):
    r = q(query, variables)
    if r.get('errors'):
        raise RuntimeError(r['errors'])
    return r['data']


def shop_available(item, location):
    data = gql('query($i: ID!, $l: ID!) { inventoryItem(id: $i) { inventoryLevel(locationId: $l) { '
               'quantities(names: ["available"]) { quantity } } } }', {'i': item, 'l': location})
    level = data['inventoryItem']['inventoryLevel']
    return level and level['quantities'][0]['quantity']


# 0. products imported before Inventory existed: a new import makes the tracked ones storable
kw('dotbd.shopify.store', 'action_import_products', [[1]])

# 1. locations
r = kw('dotbd.shopify.store', 'action_load_locations', [[1]])
locs = kw('dotbd.shopify.location', 'search_read', [[]], fields=['name', 'location_gid', 'sync_stock'])
check('Load Locations', len(locs) >= 2, ', '.join('%s%s' % (l['name'], ' (sends)' if l['sync_stock'] else '')
                                                   for l in locs))
# The test store's sample stock sits at "Shop location": that one sends.
main = [l for l in locs if l['name'] == 'Shop location'][0]
kw('dotbd.shopify.location', 'write', [[l['id'] for l in locs], {'sync_stock': False}])
wh = kw('stock.warehouse', 'search', [[]], limit=1)[0]
kw('dotbd.shopify.location', 'write', [[main['id']], {'sync_stock': True, 'warehouse_ids': [(6, 0, [wh])]}])
wh = kw('stock.warehouse', 'search', [[]], limit=1)[0]
kw('dotbd.shopify.store', 'write', [[1], {'shopify_fulfilled_validates': True}])

# 2. import Shopify's stock into the warehouse
kw('dotbd.shopify.location', 'write', [[main['id']], {'import_warehouse_id': wh}])
r = kw('dotbd.shopify.store', 'action_import_stock', [[1]])
row = sql("select b.inventory_item_gid, p.id from dotbd_shopify_binding b join product_product p on p.id=b.res_id "
          "join product_template t on t.id=p.product_tmpl_id where b.model_name='product.product' "
          "and t.name->>'en_US'='The Complete Snowboard' and b.inventory_tracked limit 1").split('|')
item, pid = row[0], int(row[1])
odoo_qty = kw('product.product', 'read', [[pid], ['qty_available']])[0]['qty_available']
check('Import Stock from Shopify', odoo_qty == shop_available(item, main['location_gid']),
      '%s | Odoo %s = Shopify %s' % (r['params']['message'], odoo_qty, shop_available(item, main['location_gid'])))

# 3. a stock count in Odoo -> Shopify in real time
new_qty = 40 + secrets.randbelow(20)
loc = kw('stock.warehouse', 'read', [[wh], ['lot_stock_id']])[0]['lot_stock_id'][0]
quant = kw('stock.quant', 'create', [{'product_id': pid, 'location_id': loc, 'inventory_quantity': new_qty}],
           context={'inventory_mode': True})
kw('stock.quant', 'action_apply_inventory', [[quant]], context={'inventory_mode': True})
free = int(kw('product.product', 'read', [[pid], ['free_qty']])[0]['free_qty'])
got = wait(lambda: shop_available(item, main['location_gid']) == free and free)
check('Stock count in Odoo -> Shopify (real time)', got, 'Shopify shows %s' % shop_available(item, main['location_gid']))

# 4. order on Shopify, delivered in Odoo with tracking -> fulfilled on Shopify
variant = sql("select shopify_gid from dotbd_shopify_binding where model_name='product.product' and res_id=%s" % pid)
order = gql('''mutation($o: OrderCreateOrderInput!) { orderCreate(order: $o, options: {sendReceipt: false, inventoryBehaviour: DECREMENT_OBEYING_POLICY}) {
  order { id name } userErrors { message } } }''', {'o': {
    'email': 'stock.%s@example.com' % secrets.token_hex(2), 'test': True, 'financialStatus': 'PAID',
    'lineItems': [{'variantId': variant, 'quantity': 1}],
    'shippingAddress': {'firstName': 'Stock', 'lastName': 'Test', 'address1': '2 Orchard Rd', 'city': 'Singapore',
                        'zip': '238824', 'countryCode': 'SG'}}})['orderCreate']['order']
so = wait(lambda: sql("select id from sale_order where client_order_ref='%s'" % order['name']))
picks = kw('stock.picking', 'search', [[('sale_id', '=', int(so)), ('picking_type_code', '=', 'outgoing')]])
kw('stock.picking', 'write', [picks, {'shopify_tracking_ref': 'DBSL-TRK-%s' % secrets.randbelow(9999)}])
for mv in kw('stock.move', 'search_read', [[('picking_id', 'in', picks)]], fields=['product_uom_qty']):
    kw('stock.move', 'write', [[mv['id']], {'quantity': mv['product_uom_qty'], 'picked': True}])
kw('stock.picking', 'button_validate', [picks])
status = wait(lambda: gql('query($id: ID!) { order(id: $id) { displayFulfillmentStatus fulfillments(first: 2) { '
                          'trackingInfo { number } } } }', {'id': order['id']})['order'], timeout=150)
fulfilled = wait(lambda: (lambda o: o['displayFulfillmentStatus'] == 'FULFILLED' and o)(
    gql('query($id: ID!) { order(id: $id) { displayFulfillmentStatus fulfillments(first: 2) { trackingInfo { number } } } }',
        {'id': order['id']})['order']))
check('Delivered in Odoo -> fulfilled on Shopify with tracking', fulfilled and fulfilled['fulfillments'][0]['trackingInfo'],
      str(fulfilled and fulfilled['fulfillments']))

# 5. fulfilled on Shopify with tracking -> tracking + delivery validated in Odoo
order2 = gql('''mutation($o: OrderCreateOrderInput!) { orderCreate(order: $o, options: {sendReceipt: false}) {
  order { id name fulfillmentOrders(first: 2) { nodes { id } } } userErrors { message } } }''', {'o': {
    'email': 'stock2.%s@example.com' % secrets.token_hex(2), 'test': True, 'financialStatus': 'PAID',
    'lineItems': [{'variantId': variant, 'quantity': 1}],
    'shippingAddress': {'firstName': 'Ship', 'lastName': 'OnShopify', 'address1': '3 Orchard Rd',
                        'city': 'Singapore', 'zip': '238825', 'countryCode': 'SG'}}})['orderCreate']['order']
so2 = wait(lambda: sql("select id from sale_order where client_order_ref='%s'" % order2['name']))
fo = order2['fulfillmentOrders']['nodes'][0]['id']
gql('''mutation($f: FulfillmentInput!) { fulfillmentCreate(fulfillment: $f) { userErrors { message } } }''',
    {'f': {'lineItemsByFulfillmentOrder': [{'fulfillmentOrderId': fo}],
           'trackingInfo': {'number': '1ZSHOPIFY%s' % secrets.randbelow(999), 'company': 'UPS'}}})
done = wait(lambda: sql("select s.shopify_tracking_ref||' '||p.state from sale_order s join stock_picking p on p.sale_id=s.id "
                        "where s.id=%s and p.state='done'" % so2))
check('Fulfilled on Shopify -> tracking + delivery done in Odoo', done, done)

print('\n%s/%s passed' % (sum(results), len(results)))
