"""Live test of the Odoo 20 modules against the real local shop (:8090).
Run with ODOO_DB=woo_live_test20 while odoo20-up.sh serves :8080. Start from a
saved snapshot and restore it afterwards: this registers its own webhooks."""
import json
import os
import re
import secrets
import sys
import time
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec')
os.environ.setdefault('ODOO_DB', 'woo_live_test20')
from rpc_helpers import kw, sql, wp, wait_until  # noqa: E402

KEYS = dict(re.findall(r'^(\w+)\s*=\s*(\S+)', open('/home/odoo-dbsl/Downloads/odoo/wp-data/woocommerce-api-keys.txt').read(), re.M))
results = []


def check(name, ok, detail=''):
    results.append((name, bool(ok), detail))
    print('%s %-45s %s' % ('PASS' if ok else 'FAIL', name, detail), flush=True)


def order(sku='MUG-001', qty=1, payment='cod', status='processing'):
    billing = {'first_name': 'Twenty', 'last_name': 'Test', 'email': 'odoo20.%s@example.com' % secrets.token_hex(2),
               'country': 'US', 'state': 'CA', 'city': 'Oakland', 'address_1': '1 Main St', 'postcode': '94601'}
    return wp('''$o=wc_create_order(); $o->add_product(wc_get_product(wc_get_product_id_by_sku("%s")),%s);
$o->set_address(json_decode('%s', true),"billing"); $o->set_address(json_decode('%s', true),"shipping");
$sh=new WC_Order_Item_Shipping(); $sh->set_method_title("Flat rate"); $sh->set_method_id("flat_rate"); $sh->set_total(5); $o->add_item($sh);
$o->set_payment_method("%s"); $o->calculate_totals(); $o->save();
%s echo $o->get_id();''' % (sku, qty, json.dumps(billing), json.dumps(billing), payment,
                             '$o->payment_complete();' if payment == 'dbsl_online' else '$o->update_status("%s");' % status)).splitlines()[-1]


def so_of(ref):
    so, _ = wait_until(lambda: sql("select id from sale_order where client_order_ref='%s'" % ref), timeout=240)
    return int(so)


# 1. connect + automatic setup
B = kw('dotbd.ecommerce.backend', 'search', [[('location', '=', 'http://localhost:8090')]])
B = B[0] if B else kw('dotbd.ecommerce.backend', 'create', [{
    'name': 'DBSL Demo Store (Odoo 20)', 'location': 'http://localhost:8090',
    'woo_consumer_key': KEYS['woocommerce_ck'], 'woo_consumer_secret': KEYS['woocommerce_cs'],
    'webhook_base_url': 'http://localhost:8080'}])
r = kw('dotbd.ecommerce.backend', 'action_auto_setup', [[B]])
check('Run Automatic Setup', r['params']['type'] == 'success', r['params']['message'].replace('\n', ' / '))
gateways = kw('dotbd.ecommerce.payment.map', 'search_read', [[('backend_id', '=', B)]], fields=['woo_gateway_id', 'policy', 'journal_id'])
check('Gateways loaded', len(gateways) >= 2, ', '.join(g['woo_gateway_id'] for g in gateways))
check('Taxes loaded', kw('dotbd.ecommerce.tax.map', 'search_count', [[('backend_id', '=', B)]]) >= 1)
check('Webhooks registered', kw('dotbd.ecommerce.webhook', 'search_count', [[('backend_id', '=', B)]]) >= 7)

# 2. products shop -> Odoo
r = kw('dotbd.ecommerce.backend', 'action_import_products', [[B]])
n = kw('product.template', 'search_count', [[('ecommerce_binding_ids', '!=', False)]])
check('Import Products', n >= 8, r['params']['message'] + ' | bound templates %s' % n)
variants = kw('product.product', 'search_count', [[('default_code', 'like', 'TSH-001-')]])
check('Variable product with variants', variants >= 4, '%s T-shirt variants' % variants)

# 3. order shop -> Odoo (webhook), COD
ref = order()
so = so_of(ref)
o = kw('sale.order', 'read', [[so], ['state', 'amount_total', 'partner_id', 'order_line']])[0]
remote_total = float(wp('echo wc_get_order(%s)->get_total();' % ref))
check('COD order arrives by webhook', o['state'] == 'sale', 'S%s total %s vs shop %s' % (so, o['amount_total'], remote_total))
check('Order total matches the shop', abs(o['amount_total'] - remote_total) < 0.01)

# 4. paid online order: invoice + payment
ref2 = order(payment='dbsl_online')
so2 = so_of(ref2)
wait_until(lambda: sql("select payment_state from account_move where invoice_origin=(select name from sale_order where id=%s) and state='posted'" % so2) in ('paid', 'in_payment'), timeout=240)
check('Online order invoiced and paid', True, sql("select name||' '||payment_state from account_move where invoice_origin=(select name from sale_order where id=%s)" % so2))

# 5. Odoo -> shop: price change and a new product
mug_t = int(sql("select product_tmpl_id from product_product where default_code='MUG-001'"))
kw('product.template', 'write', [[mug_t], {'list_price': 13.5}])
wait_until(lambda: wp('echo wc_get_product(wc_get_product_id_by_sku("MUG-001"))->get_regular_price();') == '13.50', timeout=180)
check('Price change Odoo -> shop', True, '13.50 on the shop')
new_t = kw('product.template', 'create', [{'name': 'Odoo 20 Travel Mug', 'default_code': 'O20-MUG', 'list_price': 21, 'type': 'consu', 'is_storable': True}])
wait_until(lambda: wp('echo wc_get_product_id_by_sku("O20-MUG");') not in ('', '0'), timeout=180)
check('New product Odoo -> shop', True, 'status ' + wp('echo wc_get_product(wc_get_product_id_by_sku("O20-MUG"))->get_status();'))

# 6. stock on every movement
pid = int(sql("select id from product_product where default_code='BOT-001'"))
loc = kw('stock.warehouse', 'search_read', [[]], fields=['lot_stock_id'], limit=1)[0]['lot_stock_id'][0]
q = kw('stock.quant', 'create', [{'product_id': pid, 'location_id': loc, 'inventory_quantity': 33}], context={'inventory_mode': True})
kw('stock.quant', 'action_apply_inventory', [[q]], context={'inventory_mode': True})
free = int(kw('product.product', 'read', [[pid], ['free_qty']])[0]['free_qty'])
wait_until(lambda: wp('echo wc_get_product(wc_get_product_id_by_sku("BOT-001"))->get_stock_quantity();') == str(free), timeout=180)
check('Stock count -> shop in real time', True, 'shop shows %s' % free)

# 7. ship: delivery validated with tracking -> shop Completed
picks = kw('stock.picking', 'search', [[('sale_id', '=', so)]])
if 'carrier_tracking_ref' in kw('stock.picking', 'fields_get', [], attributes=['type']):
    kw('stock.picking', 'write', [picks, {'carrier_tracking_ref': 'O20-TRK-1'}])
for mv in kw('stock.move', 'search_read', [[('picking_id', 'in', picks)]], fields=['product_uom_qty']):
    kw('stock.move', 'write', [[mv['id']], {'quantity': mv['product_uom_qty'], 'picked': True}])
kw('stock.picking', 'button_validate', [picks])
wait_until(lambda: wp('echo wc_get_order(%s)->get_status();' % ref) == 'completed', timeout=240)
check('Shipped in Odoo -> Completed on the shop', True)

# 8. cancel in Odoo -> shop
ref3 = order()
so3 = so_of(ref3)
kw('sale.order', 'action_cancel', [[so3]])
wait_until(lambda: wp('echo wc_get_order(%s)->get_status();' % ref3) == 'cancelled', timeout=240)
check('Cancel in Odoo -> cancelled on the shop', True)

# 9. a customer registered on the shop
uid = wp('''$id=wc_create_new_customer("odoo20.%s@example.com","odoo20%s","Pass#12345"); update_user_meta($id,"first_name","Twenty"); update_user_meta($id,"billing_city","Fresno"); echo $id;''' % (secrets.token_hex(2), secrets.token_hex(2))).splitlines()[-1]
wait_until(lambda: sql("select res_id from dotbd_ecommerce_binding where model_name='res.partner' and external_id='%s'" % uid), timeout=240)
check('New shop customer -> Odoo contact', True)

print('\n%s/%s passed' % (sum(ok for _, ok, _ in results), len(results)))
