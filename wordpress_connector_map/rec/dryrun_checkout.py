"""Headless dry run: a guest COD order on the real WooCommerce checkout, then
watch Odoo for it. Prints selectors that work and how long Odoo took."""
import json, sys, time, urllib.request
from playwright.sync_api import sync_playwright

SHOP = 'http://localhost:8090'
ODOO = 'http://localhost:8080'
OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp'


def odoo_orders():
    def call(url, params):
        req = urllib.request.Request(ODOO + url, json.dumps({'jsonrpc': '2.0', 'params': params}).encode(),
                                     {'Content-Type': 'application/json'})
        return opener.open(req, timeout=30)
    import http.cookiejar
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    call('/web/session/authenticate', {'db': 'woo_live_test', 'login': 'admin', 'password': 'admin'})
    r = json.load(call('/web/dataset/call_kw', {
        'model': 'sale.order', 'method': 'search_read', 'args': [[]],
        'kwargs': {'fields': ['name', 'client_order_ref', 'state', 'amount_total', 'amount_tax', 'partner_id']}}))
    return r.get('result') or r


def add(page, url, qty=1, variant=None):
    page.goto(SHOP + url)
    if variant:
        for name, value in variant.items():
            page.select_option(f'select[name="attribute_pa_{name}"]', label=value)
        page.wait_for_timeout(500)
    qty_box = page.locator('input.qty')
    if qty_box.is_visible():  # hidden when only one is left in stock
        qty_box.fill(str(qty))
    page.click('button.single_add_to_cart_button')
    page.wait_for_load_state('domcontentloaded')
    msg = page.locator('.wc-block-components-notice-banner, .woocommerce-message, .woocommerce-error').first.inner_text(timeout=5000)
    print('  add', url, qty, variant or '', '->', msg.strip().splitlines()[0][:90])


with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome')
    page = b.new_page(viewport={'width': 1440, 'height': 900})
    add(page, '/product/ceramic-coffee-mug/', 2)
    add(page, '/product/cotton-t-shirt/', 1, {'color': 'Red', 'size': 'M'})
    add(page, '/product/leather-wallet/', 1)
    page.goto(SHOP + '/checkout/')
    page.wait_for_selector('#billing_first_name')
    for k, v in {'billing_first_name': 'Rahim', 'billing_last_name': 'Uddin',
                 'billing_address_1': '12 Lake Road', 'billing_city': 'Austin',
                 'billing_postcode': '73301', 'billing_phone': '+1 512 555 0199',
                 'billing_email': 'rahim.guest@example.com'}.items():
        page.fill('#' + k, v)
    page.select_option('#billing_state', 'TX')
    page.wait_for_timeout(1500)
    page.check('#payment_method_cod')
    page.screenshot(path=OUT + '/dry_checkout.png', full_page=True)
    page.click('#place_order')
    page.wait_for_url('**/order-received/**', timeout=60000)
    t0 = time.time()
    import re
    num = re.search(r'order-received/(\d+)', page.url).group(1)
    print('order placed on shop:', num)
    page.screenshot(path=OUT + '/dry_thankyou.png')
    b.close()

for i in range(40):
    orders = odoo_orders()
    hit = [o for o in orders if o['client_order_ref'] == num]
    if hit:
        print('Odoo got it after %.1fs:' % (time.time() - t0), hit[0])
        break
    time.sleep(1)
else:
    print('NOT in Odoo after 40s; orders:', orders)
