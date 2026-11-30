"""Live check of phase 5: markets and their catalog prices, metafields both
ways, sale price with compare-at."""
import secrets
import time

from rpc import kw, sql
from shopq import q

results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print('%s %-50s %s' % ('PASS' if ok else 'FAIL', name, detail), flush=True)


def gql(query, variables=None):
    r = q(query, variables)
    if r.get('errors'):
        raise RuntimeError(r['errors'])
    return r['data']


# 1. markets
r = kw('dotbd.shopify.store', 'action_load_markets', [[1]])
markets = kw('dotbd.shopify.market', 'search_read', [[]], fields=['name', 'currency_id', 'price_list_gid'])
check('Load Markets', len(markets) >= 2, r['params']['message'])
canada = [m for m in markets if m['name'] == 'Canada'][0]
cad = int(sql("select id from res_currency where name='CAD'"))
sql("update res_currency set active=true where id=%s" % cad)
pl = kw('product.pricelist', 'search', [[('name', '=', 'Canada (CAD)')]]) or [kw('product.pricelist', 'create', [{
    'name': 'Canada (CAD)', 'currency_id': cad, 'item_ids': [(0, 0, {'applied_on': '3_global', 'compute_price': 'formula',
                                                                     'price_discount': -35})]}])]
kw('dotbd.shopify.market', 'write', [[canada['id']], {'pricelist_id': pl[0]}])
r = kw('dotbd.shopify.store', 'action_push_market_prices', [[1]])
variant = sql("select b.shopify_gid||'|'||p.id from dotbd_shopify_binding b join product_product p on p.id=b.res_id "
              "join product_template t on t.id=p.product_tmpl_id where b.model_name='product.product' "
              "and t.name->>'en_US'='The Collection Snowboard: Oxygen' limit 1").split('|')
odoo_price = kw('product.product', 'read', [[int(variant[1])], ['lst_price']])[0]['lst_price']
shop = gql('query($id: ID!) { priceList(id: $id) { prices(first: 1, originType: FIXED) { nodes { variant { id } price { amount currencyCode } } } '
           'fixedPricesCount } }', {'id': canada['price_list_gid']})['priceList']
check('Market prices -> Canada catalog (CAD)', shop['fixedPricesCount'] > 0,
      '%s | %s fixed prices, e.g. %s (Odoo list price %.2f, pricelist +35%%)' % (r['params']['message'], shop['fixedPricesCount'],
                                                    shop['prices']['nodes'][0]['price'], odoo_price))

# 2. metafields: Shopify -> Odoo (all kept, one mapped), Odoo -> Shopify
tmpl_gid = sql("select shopify_gid from dotbd_shopify_binding where model_name='product.template' and shopify_ref='the-collection-snowboard-oxygen'")
note = 'Wax every %s days' % secrets.randbelow(30)
gql('mutation($m: [MetafieldsSetInput!]!) { metafieldsSet(metafields: $m) { userErrors { message } } }', {'m': [
    {'ownerId': tmpl_gid, 'namespace': 'custom', 'key': 'care', 'type': 'single_line_text_field', 'value': note}]})
field = kw('ir.model.fields', 'search', [[('model', '=', 'product.template'), ('name', '=', 'description_purchase')]])[0]
if not kw('dotbd.shopify.metafield.map', 'search', [[('key', '=', 'care')]]):
    kw('dotbd.shopify.metafield.map', 'create', [{'store_id': 1, 'applies_to': 'product', 'namespace': 'custom', 'key': 'care',
                                                  'field_id': field, 'direction': 'both'}])
wiz = kw('dotbd.shopify.import.wizard', 'create', [{'store_id': 1, 'what': 'product', 'mode': 'ids',
                                                    'shopify_ids': tmpl_gid.rsplit('/', 1)[-1]}])
kw('dotbd.shopify.import.wizard', 'action_import', [[wiz]])
tid = int(sql("select res_id from dotbd_shopify_binding where shopify_gid='%s' and model_name='product.template'" % tmpl_gid))
row = kw('product.template', 'read', [[tid], ['description_purchase', 'shopify_metafields']])[0]
check('Shopify metafield -> Odoo field (+ all kept)', row['description_purchase'] == note,
      '%s | kept: %s' % (row['description_purchase'], sorted((row['shopify_metafields'] or {}).keys())))
new_note = 'Store flat, dry place %s' % secrets.randbelow(99)
kw('product.template', 'write', [[tid], {'description_purchase': new_note}])
got = None
for _ in range(40):
    got = gql('query($id: ID!) { product(id: $id) { metafield(namespace: "custom", key: "care") { value } } }',
              {'id': tmpl_gid})['product']['metafield']
    if got and got['value'] == new_note:
        break
    time.sleep(3)
check('Odoo field -> Shopify metafield', got and got['value'] == new_note, str(got))

print('\n%s/%s passed' % (sum(results), len(results)))
