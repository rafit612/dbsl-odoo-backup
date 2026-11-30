"""Dry run of the shop options against the live shops (start from snapshot before10)."""
import sys
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec')
from rpc_helpers import kw, sql, wp, wait_until  # noqa: E402

B = 1
CTX = {'allowed_company_ids': [1, 2]}
step = sys.argv[1] if len(sys.argv) > 1 else 'all'


def say(*a):
    print(*a, flush=True)


def order_of(ref, timeout=300):
    so, _ = wait_until(lambda: sql("select id from sale_order where client_order_ref='%s' and ecommerce_backend_id=%s" % (ref, B)), timeout=timeout)
    return int(so)


def new_order(sku='MUG-001', qty=1, status='processing', payment='cod', billing=None, shipping=None, meta=None):
    billing = billing or {}
    php = '''$o=wc_create_order(); $o->add_product(wc_get_product(wc_get_product_id_by_sku("%s")),%s);
$b=array_merge(["first_name"=>"Dry","last_name"=>"Run","email"=>"dry.%s@example.com","country"=>"US","state"=>"CA","city"=>"Oakland","address_1"=>"1 Bill Rd","postcode"=>"94601"], json_decode('%s', true));
$o->set_address($b,"billing"); $s=array_merge($b, json_decode('%s', true)); $o->set_address($s,"shipping");
foreach (json_decode('%s', true) as $k=>$v) { $o->update_meta_data($k,$v); }
$o->set_payment_method("%s"); $o->calculate_totals(); $o->save(); $o->update_status("%s"); echo $o->get_id();''' % (
        sku, qty, __import__('secrets').token_hex(3), __import__('json').dumps(billing),
        __import__('json').dumps(shipping or {}), __import__('json').dumps(meta or {}), payment, status)
    return wp(php).splitlines()[-1]


if step in ('all', 'setup') and 'webhooks' not in sys.argv:
    # Run Automatic Setup on the second shop, after clearing what it had.
    kw('dotbd.ecommerce.tax.map', 'unlink', [kw('dotbd.ecommerce.tax.map', 'search', [[('backend_id', '=', 3)]], context=CTX)], context=CTX)
    kw('dotbd.ecommerce.payment.map', 'unlink', [kw('dotbd.ecommerce.payment.map', 'search', [[('backend_id', '=', 3)]], context=CTX)], context=CTX)
    kw('dotbd.ecommerce.shipping.map', 'unlink', [kw('dotbd.ecommerce.shipping.map', 'search', [[('backend_id', '=', 3)]], context=CTX)], context=CTX)
    kw('dotbd.ecommerce.backend', 'write', [[3], {'state': 'draft'}], context=CTX)
    r = kw('dotbd.ecommerce.backend', 'action_auto_setup', [[3]], context=CTX)
    say('auto setup:', r['params']['type'], '|', r['params']['message'].replace('\n', ' / '))
    say('  shop 2 maps: taxes', kw('dotbd.ecommerce.tax.map', 'search_count', [[('backend_id', '=', 3)]], context=CTX),
        'gateways', kw('dotbd.ecommerce.payment.map', 'search_count', [[('backend_id', '=', 3)]], context=CTX),
        'shipping', kw('dotbd.ecommerce.shipping.map', 'search_count', [[('backend_id', '=', 3)]], context=CTX))
if step in ('all', 'setup', 'webhooks'):
    # Pause / activate a webhook: WooCommerce keeps it, paused.
    wh = kw('dotbd.ecommerce.webhook', 'search', [[('backend_id', '=', B), ('topic', '=', 'product.updated')]])
    kw('dotbd.ecommerce.webhook', 'action_pause', [wh])
    say('pause: woo says', wp('echo wc_get_webhook(4)->get_status();'))
    kw('dotbd.ecommerce.webhook', 'action_activate', [wh])
    say('activate: woo says', wp('echo wc_get_webhook(4)->get_status();'))

if step in ('all', 'import'):
    refs = sql("select string_agg(client_order_ref, ',') from (select client_order_ref from sale_order where ecommerce_backend_id=1 order by id limit 2) x")
    wiz = kw('dotbd.ecommerce.import.wizard', 'create', [{'backend_id': B, 'what': 'order', 'mode': 'ids', 'external_ids': refs}])
    r = kw('dotbd.ecommerce.import.wizard', 'action_import', [[wiz]])
    say('import ids', refs, '->', r['params']['message'])
    wiz = kw('dotbd.ecommerce.import.wizard', 'create', [{'backend_id': B, 'what': 'product', 'mode': 'date', 'date_from': '2026-11-01 00:00:00'}])
    say('import products since Nov 1 ->', kw('dotbd.ecommerce.import.wizard', 'action_import', [[wiz]])['params']['message'])

if step in ('all', 'status'):
    statuses = kw('dotbd.ecommerce.order.status', 'search', [[('code', 'in', ['processing', 'completed'])]])
    kw('dotbd.ecommerce.backend', 'write', [[B], {'order_status_ids': [(6, 0, statuses)]}])
    held = new_order(status='on-hold', payment='bacs')
    ok = new_order()
    order_of(ok)
    say('status filter: on-hold order imported?', bool(sql("select id from sale_order where client_order_ref='%s'" % held)), '| processing imported: yes')
    kw('dotbd.ecommerce.backend', 'write', [[B], {'order_status_ids': [(5,)]}])

if step in ('all', 'orders'):
    ref = new_order(status='on-hold', payment='bacs')
    so = order_of(ref)
    # An upsell plugin adds a product after checkout; the address changes.
    wp('''$o=wc_get_order(%s); $o->add_product(wc_get_product(wc_get_product_id_by_sku("MUG-001")),2);
$s=$o->get_address("shipping"); $s["address_1"]="9 Changed Ave"; $s["city"]="Berkeley"; $s["postcode"]="94704"; $o->set_address($s,"shipping");
$o->calculate_totals(); $o->save();''' % ref)
    wait_until(lambda: sql("select count(*) from sale_order_line where order_id=%s and ecommerce_line_id is not null" % so) == '2', timeout=300)
    say('upsell: lines', sql("select string_agg(product_uom_qty::text, ',') from sale_order_line where order_id=%s and ecommerce_line_id is not null" % so),
        '| ship to', sql("select street||', '||city from res_partner where id=(select partner_shipping_id from sale_order where id=%s)" % so))

if step in ('all', 'warehouse'):
    west = kw('stock.warehouse', 'search', [[('code', '=', 'WWH')]]) or [kw('stock.warehouse', 'create', [{'name': 'West Coast WH', 'code': 'WWH'}])]
    kw('dotbd.ecommerce.warehouse.rule', 'create', [{'backend_id': B, 'zip_from': '90000', 'zip_to': '96199', 'warehouse_id': west[0]}])
    so = order_of(new_order(shipping={'postcode': '94704', 'city': 'Berkeley'}))
    say('zip rule: 94704 ->', kw('sale.order', 'read', [[so], ['warehouse_id']])[0]['warehouse_id'])
    so = order_of(new_order(billing={'postcode': '10001', 'state': 'NY', 'city': 'New York'}))
    say('zip rule: 10001 ->', kw('sale.order', 'read', [[so], ['warehouse_id']])[0]['warehouse_id'])
    kw('dotbd.ecommerce.backend', 'write', [[B], {'warehouse_by_stock': True}])
    so = order_of(new_order(shipping={'postcode': '94704', 'city': 'Berkeley'}))
    say('by stock: 94704 (west has none) ->', kw('sale.order', 'read', [[so], ['warehouse_id']])[0]['warehouse_id'])
    kw('dotbd.ecommerce.backend', 'write', [[B], {'warehouse_by_stock': False}])

if step in ('all', 'tracking'):
    ref = new_order()
    so = order_of(ref)
    wp('''$o=wc_get_order(%s); $o->update_meta_data("_wc_shipment_tracking_items", [["tracking_provider"=>"UPS","tracking_number"=>"1Z999AA10123456784","date_shipped"=>time()]]); $o->save();''' % ref)
    wait_until(lambda: sql("select ecommerce_tracking_ref from sale_order where id=%s" % so), timeout=300)
    say('tracking from shop:', sql("select ecommerce_tracking_ref from sale_order where id=%s" % so),
        '| picking:', sql("select carrier_tracking_ref from stock_picking where sale_id=%s" % so))
    kw('dotbd.ecommerce.backend', 'write', [[B], {'shop_completed_validates': True}])
    wp('wc_get_order(%s)->update_status("completed");' % ref)
    wait_until(lambda: sql("select state from stock_picking where sale_id=%s" % so) == 'done', timeout=300)
    say('completed on shop -> picking', sql("select state from stock_picking where sale_id=%s" % so),
        '| shop still', wp('echo wc_get_order(%s)->get_status();' % ref))
    kw('dotbd.ecommerce.backend', 'write', [[B], {'shop_completed_validates': False}])
    say('shipped without tracking:', kw('sale.order', 'search_count', [[('ecommerce_backend_id', '!=', False), ('delivery_status', 'in', ['partial', 'full']), ('ecommerce_tracking_ref', '=', False)]]))

if step in ('all', 'stock'):
    pid = int(sql("select id from product_product where default_code='MUG-001'"))
    wh = kw('stock.warehouse', 'search', [[('code', '=', 'WH')]])[0]
    loc = kw('stock.warehouse', 'read', [[wh], ['lot_stock_id']])[0]['lot_stock_id'][0]
    q = kw('stock.quant', 'create', [{'product_id': pid, 'location_id': loc, 'inventory_quantity': 41}], context={'inventory_mode': True})
    kw('stock.quant', 'action_apply_inventory', [[q]], context={'inventory_mode': True})
    free = kw('product.product', 'read', [[pid], ['free_qty']], context={'warehouse_id': wh})[0]['free_qty']
    wait_until(lambda: wp('echo wc_get_product(wc_get_product_id_by_sku("MUG-001"))->get_stock_quantity();') == '%d' % free, timeout=300)
    say('realtime: on hand 41, free to use %d in Odoo -> shop' % free, wp('echo wc_get_product(wc_get_product_id_by_sku("MUG-001"))->get_stock_quantity();'))
if step in ('all', 'stock', 'stock2'):
    pid = int(sql("select id from product_product where default_code='MUG-001'"))
    wh = kw('stock.warehouse', 'search', [[('code', '=', 'WH')]])[0]
    # Shop is the master for a moment: import its stock into the warehouse.
    wp('$p=wc_get_product(wc_get_product_id_by_sku("MUG-001")); $p->set_stock_quantity(55); $p->save();')
    kw('dotbd.ecommerce.backend', 'write', [[B], {'stock_import_warehouse_id': wh}])
    r = kw('dotbd.ecommerce.backend', 'action_import_stock', [[B]])
    say('import stock:', r['params']['message'], '| odoo on hand', kw('product.product', 'read', [[pid], ['qty_available']], context={'warehouse_id': wh})[0]['qty_available'])
    tmpl = kw('product.product', 'read', [[pid], ['product_tmpl_id']])[0]['product_tmpl_id'][0]
    r = kw('product.template', 'action_ecommerce_push_stock', [[tmpl]])
    say('push selected:', r['params']['message'])
    # All companies: Green Leaf's warehouse holds 10 mugs too.
    gl_loc = kw('stock.warehouse', 'read', [[2], ['lot_stock_id']], context=CTX)[0]['lot_stock_id'][0]
    q = kw('stock.quant', 'create', [{'product_id': pid, 'location_id': gl_loc, 'inventory_quantity': 10}], context=dict(CTX, inventory_mode=True))
    kw('stock.quant', 'action_apply_inventory', [[q]], context=dict(CTX, inventory_mode=True))
    kw('dotbd.ecommerce.backend', 'write', [[B], {'stock_all_companies': True}])
    kw('dotbd.ecommerce.backend', 'action_push_stock', [[B]])
    say('all companies: shop shows', wp('echo wc_get_product(wc_get_product_id_by_sku("MUG-001"))->get_stock_quantity();'))
    kw('dotbd.ecommerce.backend', 'write', [[B], {'stock_all_companies': False}])

if step in ('all', 'customers'):
    kw('dotbd.ecommerce.backend', 'write', [[B], {'vat_meta_key': '_billing_vat', 'customer_match': 'email_phone_name'}])
    so = order_of(new_order(billing={'company': 'Bay Traders Inc', 'email': 'buyer@baytraders.example', 'first_name': 'Maya'},
                            meta={'_billing_vat': 'US-EIN-12-3456789'}))
    p = kw('sale.order', 'read', [[so], ['partner_id']])[0]['partner_id'][0]
    say('company contact:', kw('res.partner', 'read', [[p], ['name', 'parent_id', 'commercial_partner_id']])[0],
        '| vat', kw('res.partner', 'read', [[p], ['commercial_partner_id']])[0]['commercial_partner_id'][1],
        sql("select vat from res_partner where id=(select commercial_partner_id from res_partner where id=%s)" % p))
    existing = kw('res.partner', 'create', [{'name': 'Walk In', 'city': 'Fresno'}])
    so = order_of(new_order(billing={'first_name': 'Walk', 'last_name': 'In', 'city': 'Fresno', 'email': 'walkin.new@example.com'}))
    say('name+city match:', kw('sale.order', 'read', [[so], ['partner_id']])[0]['partner_id'][0] == existing)

if step in ('all', 'accounting'):
    grp = kw('ir.model.data', 'check_object_reference', ['analytic', 'group_analytic_accounting'])[1]
    kw('res.users', 'write', [[2], {'group_ids': [(4, grp)]}])
    plan = kw('account.analytic.plan', 'search', [[('name', '=', 'Shops')]]) or [kw('account.analytic.plan', 'create', [{'name': 'Shops'}])]
    acc = kw('account.analytic.account', 'search', [[('name', '=', 'DBSL Demo Store')]]) or [kw('account.analytic.account', 'create', [{'name': 'DBSL Demo Store', 'plan_id': plan[0]}])]
    kw('dotbd.ecommerce.backend', 'write', [[B], {'analytic_account_id': acc[0]}])
    so = order_of(new_order())
    say('analytic on lines:', sql("select string_agg(distinct analytic_distribution::text, ',') from sale_order_line where order_id=%s" % so))
    rows = kw('sale.report', 'formatted_read_group', [[('ecommerce_backend_id', '!=', False)]], groupby=['ecommerce_backend_id'], aggregates=['price_subtotal:sum'], context=CTX)
    say('sales by shop:', [(r['ecommerce_backend_id'][1], r['price_subtotal:sum']) for r in rows])
