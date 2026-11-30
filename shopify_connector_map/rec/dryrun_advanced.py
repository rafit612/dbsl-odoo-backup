"""Live check of phase 4: import by date, order edited on Shopify, order edited
in Odoo, customer + order sent to Shopify, segments, B2B companies, a return
from Odoo."""
import datetime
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


def key():
    return secrets.token_hex(8)


r = kw('dotbd.shopify.store', 'action_register_webhooks', [[1]])
print('webhooks:', r['params']['message'])

# 1. import by date
today = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
wiz = kw('dotbd.shopify.import.wizard', 'create', [{'store_id': 1, 'what': 'order', 'mode': 'date',
                                                    'date_from': today, 'date_field': 'created_at'}])
r = kw('dotbd.shopify.import.wizard', 'action_import', [[wiz]])
check('Import by Date (orders created today)', 'read' in r['params']['message'], r['params']['message'])

variant_a = sql("select b.shopify_gid from dotbd_shopify_binding b join product_product p on p.id=b.res_id join product_template t "
                "on t.id=p.product_tmpl_id where b.model_name='product.product' and t.name->>'en_US'='The Collection Snowboard: Oxygen' limit 1")
variant_b = sql("select b.shopify_gid from dotbd_shopify_binding b join product_product p on p.id=b.res_id join product_template t "
                "on t.id=p.product_tmpl_id where b.model_name='product.product' and t.name->>'en_US'='The Videographer Snowboard' limit 1")
order = gql('''mutation($o: OrderCreateOrderInput!) { orderCreate(order: $o, options: {sendReceipt: false}) {
  order { id name } userErrors { message } } }''', {'o': {
    'email': 'edit.%s@example.com' % secrets.token_hex(2), 'test': True, 'financialStatus': 'PENDING',
    'lineItems': [{'variantId': variant_a, 'quantity': 1}],
    'shippingAddress': {'firstName': 'Edit', 'lastName': 'Me', 'address1': '7 Orchard Rd', 'city': 'Singapore',
                        'zip': '238827', 'countryCode': 'SG'}}})['orderCreate']['order']
so = int(wait(lambda: sql("select id from sale_order where client_order_ref='%s'" % order['name'])) or 0)

# 2. edited on Shopify (post-purchase add) -> Odoo lines follow
calc = gql('mutation($id: ID!) { orderEditBegin(id: $id) { calculatedOrder { id } userErrors { message } } }',
           {'id': order['id']})['orderEditBegin']['calculatedOrder']['id']
gql('mutation($id: ID!, $v: ID!) { orderEditAddVariant(id: $id, variantId: $v, quantity: 2) { userErrors { message } } }',
    {'id': calc, 'v': variant_b})
gql('mutation($id: ID!) { orderEditCommit(id: $id, notifyCustomer: false) { userErrors { message } } }', {'id': calc})
lines = wait(lambda: (lambda n: n if n == '2' else None)(sql("select count(*) from sale_order_line where order_id=%s and shopify_line_gid like '%%LineItem%%'" % so)))
check('Item added on Shopify -> added to the Odoo order', lines, '%s Shopify lines' % lines)

# 3. edited in Odoo -> Shopify
line_id = int(sql("select id from sale_order_line where order_id=%s and shopify_line_gid like '%%LineItem%%' order by id limit 1" % so))
kw('sale.order.line', 'write', [[line_id], {'product_uom_qty': 3}])
qty = wait(lambda: (lambda n: n if 3 in n else None)([l['currentQuantity'] for l in gql(
    'query($id: ID!) { order(id: $id) { lineItems(first: 5) { nodes { currentQuantity } } } }',
    {'id': order['id']})['order']['lineItems']['nodes']]))
check('Quantity changed in Odoo -> edited on Shopify', qty, str(qty))

# 4. customer and order sent from Odoo
partner = kw('res.partner', 'create', [{'name': 'Odoo Native Buyer', 'email': 'native.%s@example.com' % secrets.token_hex(2),
                                        'street': '8 Marina Blvd', 'city': 'Singapore', 'zip': '018981',
                                        'country_id': int(sql("select id from res_country where code='SG'"))}])
kw('res.partner', 'action_shopify_export_customer', [[partner]])
cgid = sql("select shopify_gid from dotbd_shopify_binding where model_name='res.partner' and res_id=%s" % partner)
check('Contact sent to Shopify', cgid and gql('query($id: ID!) { customer(id: $id) { displayName } }', {'id': cgid})['customer'],
      cgid)
pid = int(sql("select res_id from dotbd_shopify_binding where shopify_gid='%s'" % variant_b))
sale = kw('sale.order', 'create', [{'partner_id': partner, 'order_line': [(0, 0, {'product_id': pid, 'product_uom_qty': 1})]}])
kw('sale.order', 'action_confirm', [[sale]])
kw('sale.order', 'action_shopify_export_order', [[sale]])
ogid = sql("select shopify_gid from dotbd_shopify_binding where model_name='sale.order' and res_id=%s" % sale)
remote = ogid and gql('query($id: ID!) { order(id: $id) { name sourceName customer { id } } }', {'id': ogid})['order']
check('Odoo order sent to Shopify', remote and remote['customer'] and remote['customer']['id'] == cgid, str(remote))

# 5. segments and B2B companies
r = kw('dotbd.shopify.store', 'action_import_segments', [[1]])
check('Customer segments -> contact tags', 'read' in r['params']['message'], r['params']['message'])
r = kw('dotbd.shopify.store', 'action_import_companies', [[1]])
companies = sql("select string_agg(p.name, ', ') from dotbd_shopify_binding b join res_partner p on p.id=b.res_id "
                "where b.model_name='res.partner' and b.shopify_gid like '%Company/%'")
check('B2B companies imported', companies, '%s | %s' % (r['params']['message'], companies))

# 6. a return made in Odoo for a delivered Shopify order -> return on Shopify
delivered = sql("select p.id||'|'||s.id from stock_picking p join sale_order s on s.id=p.sale_id join stock_picking_type t "
                "on t.id=p.picking_type_id where t.code='outgoing' and p.state='done' and s.shopify_store_id=1 "
                "and s.shopify_tracking_ref like 'DBSL-TRK%' order by p.id desc limit 1").split('|')
pick, sid = int(delivered[0]), int(delivered[1])
wiz = kw('stock.return.picking', 'create', [{}], context={'active_id': pick, 'active_ids': [pick], 'active_model': 'stock.picking'})
lines = kw('stock.return.picking', 'read', [[wiz], ['product_return_moves']])[0]['product_return_moves']
kw('stock.return.picking.line', 'write', [lines, {'quantity': 1}])
res = kw('stock.return.picking', 'action_create_returns', [[wiz]], context={'active_id': pick, 'active_ids': [pick], 'active_model': 'stock.picking'})
ret = res['res_id']
for mv in kw('stock.move', 'search_read', [[('picking_id', '=', ret)]], fields=['product_uom_qty']):
    kw('stock.move', 'write', [[mv['id']], {'quantity': mv['product_uom_qty'], 'picked': True}])
kw('stock.picking', 'button_validate', [[ret]])
sgid = sql("select shopify_gid from dotbd_shopify_binding where model_name='sale.order' and res_id=%s" % sid)
returns = wait(lambda: gql('query($id: ID!) { order(id: $id) { returns(first: 3) { nodes { name status } } } }',
                           {'id': sgid})['order']['returns']['nodes'])
err = sql("select left(error, 300) from dotbd_shopify_queue_line where resource='return_export' order by id desc limit 1")
check('Return validated in Odoo -> return on Shopify', returns, str(returns or err))

print('\n%s/%s passed' % (sum(results), len(results)))
