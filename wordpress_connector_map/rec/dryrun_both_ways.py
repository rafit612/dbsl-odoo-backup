"""Dry run of the both-ways catalogue sync against the live shop + Odoo.
Shop-side actions use WordPress's own PHP API (what WP admin does), Odoo-side
actions use Odoo's JSON-RPC as admin (what the Odoo UI does). Each step waits
for the other side to change and prints how long it took."""
import base64, http.cookiejar, json, subprocess, sys, time, urllib.request

sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec')
from live_common import sql, wp_eval, wait_until, WPCLI, HERE  # noqa: E402

ODOO = 'http://localhost:8080'
_jar = http.cookiejar.CookieJar()
_op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_jar))


def rpc(url, params):
    req = urllib.request.Request(ODOO + url, json.dumps({'jsonrpc': '2.0', 'params': params}).encode(),
                                 {'Content-Type': 'application/json'})
    r = json.load(_op.open(req, timeout=60))
    if r.get('error'):
        raise RuntimeError(json.dumps(r['error'])[:800])
    return r['result']


def kw(model, method, args, **kwargs):
    return rpc('/web/dataset/call_kw', {'model': model, 'method': method, 'args': args, 'kwargs': kwargs})


rpc('/web/session/authenticate', {'db': 'woo_live_test', 'login': 'admin', 'password': 'admin'})
PNG = base64.b64encode(open('/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec/img/coaster.png', 'rb').read()).decode()


def step(name, fn, check, timeout=150):
    t0 = time.time()
    fn()
    try:
        value, _secs = wait_until(check, timeout=timeout)
        print('OK   %-55s %5.1fs  %s' % (name, time.time() - t0, str(value)[:90]))
    except TimeoutError:
        print('FAIL %-55s (no change after %ss)' % (name, timeout))


def wp(php):
    return wp_eval(php)


# ── shop → Odoo ─────────────────────────────────────────────────────────
step('shop: new product w/ new category, tag, image, stock',
     lambda: wp('''$cat=wp_insert_term("Home","product_cat"); $cid=is_wp_error($cat)?get_term_by("name","Home","product_cat")->term_id:$cat["term_id"];
       $att=wp_insert_attachment(["post_mime_type"=>"image/png","post_title"=>"napkin"], "/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec/img/napkin.png");
       require_once ABSPATH."wp-admin/includes/image.php"; $up=wp_upload_dir(); copy("/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec/img/napkin.png",$up["path"]."/napkin.png");
       update_attached_file($att,$up["path"]."/napkin.png"); wp_update_attachment_metadata($att, wp_generate_attachment_metadata($att,$up["path"]."/napkin.png"));
       $p=new WC_Product_Simple(); $p->set_name("Linen Napkin Set"); $p->set_sku("NAP-001"); $p->set_regular_price("14.00");
       $p->set_category_ids([$cid]); $p->set_tag_ids([wp_insert_term("Linen","product_tag")["term_id"] ?? 0]); $p->set_image_id($att);
       $p->set_manage_stock(true); $p->set_stock_quantity(12); $p->set_status("publish"); echo $p->save();'''),
     lambda: sql("select t.id||' categ='||c.name||' img='||(select count(*) from ir_attachment a where a.res_model='product.template' and a.res_field='image_1920' and a.res_id=t.id) from product_template t join product_category c on c.id=t.categ_id where t.default_code='NAP-001'"))
step('shop: price 14 -> 16',
     lambda: wp('$p=wc_get_product(wc_get_product_id_by_sku("NAP-001")); $p->set_regular_price("16.00"); $p->save();'),
     lambda: sql("select list_price from product_template where default_code='NAP-001' and list_price=16"))
step('shop: unpublish (draft)',
     lambda: wp('$p=wc_get_product(wc_get_product_id_by_sku("NAP-001")); $p->set_status("draft"); $p->save();'),
     lambda: sql("select b.remote_status from dotbd_ecommerce_binding b join product_template t on t.id=b.res_id where b.model_name='product.template' and t.default_code='NAP-001' and b.remote_status='draft'"))
step('shop: new coupon WELCOME5',
     lambda: wp('$c=new WC_Coupon(); $c->set_code("welcome5"); $c->set_amount(5); $c->set_discount_type("percent"); $c->set_description("Welcome 5%"); $c->save();'),
     lambda: sql("select p.name->>'en_US' from loyalty_program p join loyalty_rule r on r.program_id=p.id where r.code='welcome5'"))

# ── Odoo → shop ─────────────────────────────────────────────────────────
wp('update_option("dbsl_odoo_new_product_status","publish");')
home = int(sql("select id from product_category where name='Home'"))
tid = {}
step('odoo: new product w/ image, category -> shop (auto, publish)',
     lambda: tid.update(c=kw('product.template', 'create', [{'name': 'Cork Coaster', 'default_code': 'CRK-001',
                                                                  'list_price': 8.0, 'categ_id': home, 'is_storable': True,
                                                                  'image_1920': PNG}])),
     lambda: wp('$id=wc_get_product_id_by_sku("CRK-001"); if($id){$p=wc_get_product($id); echo $p->get_status()," img=",$p->get_image_id()," cats=",implode(",",wp_get_post_terms($id,"product_cat",["fields"=>"names"]));}'))
step('odoo: price 8 -> 9',
     lambda: kw('product.template', 'write', [[tid['c']], {'list_price': 9.0}]),
     lambda: wp('echo wc_get_product(wc_get_product_id_by_sku("CRK-001"))->get_regular_price()=="9.00"?"9.00":"";'))
step('odoo: variable product (Size S/L) -> shop',
     lambda: (lambda size: tid.update(b=kw('product.template', 'create', [{
         'name': 'Bamboo Bowl', 'list_price': 15.0, 'categ_id': home, 'attribute_line_ids': [(0, 0, {
             'attribute_id': size, 'value_ids': [(6, 0, kw('product.attribute.value', 'search', [[('attribute_id', '=', size)]]))]})]}])))(
         kw('product.attribute', 'search', [[('name', '=', 'Size')]])[0]),
     lambda: wp('foreach(wc_get_products(["name"=>"Bamboo Bowl","limit"=>1]) as $p){ echo $p->get_type()," variations=",count($p->get_children()); }'), )
step('odoo: promo code ODOO10 -> shop coupon',
     lambda: kw('loyalty.program', 'create', [{'name': 'Odoo 10% off', 'program_type': 'promo_code', 'trigger': 'with_code',
                                               'applies_on': 'current',
                                               'rule_ids': [(5, 0, 0), (0, 0, {'mode': 'with_code', 'code': 'ODOO10', 'minimum_qty': 0})],
                                               'reward_ids': [(5, 0, 0), (0, 0, {'reward_type': 'discount', 'discount': 10,
                                                                                 'discount_mode': 'percent', 'discount_applicability': 'order'})]}]),
     lambda: wp('$c=new WC_Coupon("odoo10"); echo $c->get_id()?($c->get_discount_type()." ".$c->get_amount()):"";'))
step('odoo: unpublish button',
     lambda: kw('product.template', 'action_ecommerce_unpublish', [[tid['c']]]),
     lambda: wp('echo wc_get_product(wc_get_product_id_by_sku("CRK-001"))->get_status()=="draft"?"draft":"";'))
step('odoo: delete from shop button',
     lambda: kw('product.template', 'action_ecommerce_delete', [[tid['c']]]),
     lambda: wp('$p=wc_get_product(wc_get_product_id_by_sku("CRK-001")); echo (!$p || $p->get_status()=="trash")?"trash":"";'))
step('shop: trash Linen Napkin -> archived in Odoo',
     lambda: wp('wp_trash_post(wc_get_product_id_by_sku("NAP-001"));'),
     lambda: sql("select 'archived' from product_template where default_code='NAP-001' and active=false"))

# ── offline shop ────────────────────────────────────────────────────────
subprocess.run(['/home/odoo-dbsl/Downloads/odoo/wp-stop.sh'], capture_output=True)
kw('product.template', 'write', [[tid['b']], {'name': 'Bamboo Bowl (offline edit)'}])
time.sleep(8)
print('queue while shop is down:', sql("select state||' waits='||waits||' next='||coalesce(next_attempt_at::text,'') from dotbd_ecommerce_queue_line where resource='product_export' and resource_id='%s' order by id desc limit 1" % tid['b']))
subprocess.run(['/home/odoo-dbsl/Downloads/odoo/wp-start.sh'], capture_output=True)
t0 = time.time()
try:
    wait_until(lambda: wp('foreach(wc_get_products(["sku"=>"","limit"=>-1]) as $p) if(strpos($p->get_name(),"offline edit")) echo "sent";'), timeout=300, every=5)
    print('OK   offline edit delivered after shop came back: %.0fs' % (time.time() - t0))
except TimeoutError:
    print('FAIL offline edit not delivered within 300s')
print('--- odoo-sync log (last 12 lines) ---')
print(subprocess.run('tail -12 $(ls -t /home/odoo-dbsl/Downloads/odoo/wordpress/wp-content/uploads/wc-logs/odoo-sync-* | head -1) | cut -c1-200',
                     shell=True, capture_output=True, text=True).stdout)
