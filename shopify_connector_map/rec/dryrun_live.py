"""Live check of the Shopify connector against the real dev store, with
webhooks coming back through ngrok to the live-test Odoo (:8072)."""
import secrets
import time

from rpc import kw, sql
from shopq import q

results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print('%s %-48s %s' % ('PASS' if ok else 'FAIL', name, detail), flush=True)


def wait(fn, timeout=120):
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


# 1. Shopify → Odoo: a product renamed on Shopify (webhook products/update)
pid = sql("select shopify_gid from dotbd_shopify_binding where model_name='product.template' and shopify_ref='the-minimal-snowboard'")
new_title = 'The Minimal Snowboard %s' % secrets.token_hex(2)
gql('mutation($p: ProductUpdateInput!) { productUpdate(product: $p) { userErrors { message } } }',
    {'p': {'id': pid, 'title': new_title}})
got = wait(lambda: sql("select 1 from product_template where name->>'en_US'='%s'" % new_title))
check('Renamed on Shopify -> renamed in Odoo (webhook)', got, new_title)

# 2. Odoo → Shopify: price change on the same product
tmpl = int(sql("select res_id from dotbd_shopify_binding where shopify_gid='%s' and model_name='product.template'" % pid))
kw('product.template', 'write', [[tmpl], {'list_price': 899.0 + secrets.randbelow(50)}])
want = '%.2f' % kw('product.template', 'read', [[tmpl], ['list_price']])[0]['list_price']
price = wait(lambda: gql('query($id: ID!) { product(id: $id) { variants(first: 1) { nodes { price } } } }',
                         {'id': pid})['product']['variants']['nodes'][0]['price'] == want and want
             or None, timeout=90)
check('Price changed in Odoo -> Shopify (queue)', price, str(price))

# 3. a new product exported from Odoo, with variants, published as Draft
size = kw('product.attribute', 'search', [[('name', '=', 'Board Size')]]) or [kw('product.attribute', 'create', [{
    'name': 'Board Size', 'value_ids': [(0, 0, {'name': '150 cm'}), (0, 0, {'name': '160 cm'})]}])]
values = kw('product.attribute.value', 'search', [[('attribute_id', '=', size[0])]])
new = kw('product.template', 'create', [{'name': 'Odoo Test Board %s' % secrets.token_hex(2), 'list_price': 450,
                                        'default_code': 'ODOO-BOARD', 'attribute_line_ids': [
                                            (0, 0, {'attribute_id': size[0], 'value_ids': [(6, 0, values)]})]}])
kw('product.template', 'action_shopify_export', [[new]])
gid = sql("select shopify_gid from dotbd_shopify_binding where model_name='product.template' and res_id=%s" % new)
node = gql('query($id: ID!) { product(id: $id) { status variantsCount { count } '
           'resourcePublicationsV2(first: 5, onlyPublished: false) { nodes { publication { name } } } } }', {'id': gid})['product']
pubs = [n['publication']['name'] for n in node['resourcePublicationsV2']['nodes']]
check('Export to Shopify: Draft, 2 variants, Online Store', node['status'] == 'DRAFT'
      and node['variantsCount']['count'] == 2 and 'Online Store' in pubs, '%s %s %s' % (
          node['status'], node['variantsCount']['count'], pubs))

# 4. an order placed on Shopify (webhook orders/create), with a discount and shipping
variant = sql("select b.shopify_gid from dotbd_shopify_binding b join product_product p on p.id=b.res_id "
              "join product_template t on t.id=p.product_tmpl_id where b.model_name='product.product' "
              "and t.name->>'en_US' like 'The Complete Snowboard%' limit 1")
email = 'odoo.live.%s@example.com' % secrets.token_hex(2)
order = gql('''mutation($o: OrderCreateOrderInput!) { orderCreate(order: $o, options: {sendReceipt: false}) {
  order { id name totalPriceSet { shopMoney { amount } } } userErrors { field message } } }''', {'o': {
    'email': email, 'test': True, 'financialStatus': 'PAID', 'currency': 'SGD',
    'lineItems': [{'variantId': variant, 'quantity': 2}],
    'discountCode': {'itemFixedDiscountCode': {'code': 'LIVE20', 'amountSet': {'shopMoney': {'amount': 20, 'currencyCode': 'SGD'}}}},
    'shippingLines': [{'title': 'Courier', 'priceSet': {'shopMoney': {'amount': 15, 'currencyCode': 'SGD'}}}],
    'shippingAddress': {'firstName': 'Live', 'lastName': 'Buyer', 'address1': '1 Orchard Rd', 'city': 'Singapore',
                        'zip': '238823', 'countryCode': 'SG'},
    'billingAddress': {'firstName': 'Live', 'lastName': 'Buyer', 'address1': '1 Orchard Rd', 'city': 'Singapore',
                       'zip': '238823', 'countryCode': 'SG'}}})['orderCreate']
if order['userErrors']:
    print(order['userErrors'])
ogid, total = order['order']['id'], order['order']['totalPriceSet']['shopMoney']['amount']
so = wait(lambda: sql("select id from sale_order where client_order_ref='%s'" % order['order']['name']))
row = sql("select state||' '||amount_total||' '||shopify_total_mismatch from sale_order where id=%s" % so) if so else ''
check('Order on Shopify -> confirmed in Odoo (webhook)', so and row.startswith('sale'), '%s | Shopify %s' % (row, total))
check('Order total matches Shopify', so and float(row.split()[1]) == float(total))

# 5. cancel in Odoo -> cancelled on Shopify
kw('sale.order', 'action_cancel', [[int(so)]], context={'disable_cancel_warning': True})
cancelled = wait(lambda: gql('query($id: ID!) { order(id: $id) { cancelledAt } }', {'id': ogid})['order']['cancelledAt'])
check('Cancelled in Odoo -> cancelled on Shopify', cancelled, str(cancelled))

# 6. a customer created on Shopify (webhook customers/create)
cust_email = 'new.customer.%s@example.com' % secrets.token_hex(2)
gql('mutation($c: CustomerInput!) { customerCreate(input: $c) { userErrors { message } } }',
    {'c': {'firstName': 'Webhook', 'lastName': 'Customer', 'email': cust_email}})
check('New customer on Shopify -> Odoo contact', wait(lambda: sql("select id from res_partner where email='%s'" % cust_email)))

print('\n%s/%s passed' % (sum(results), len(results)))
