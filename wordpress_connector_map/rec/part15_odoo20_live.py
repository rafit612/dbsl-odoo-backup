"""Part 15 — the same connector on Odoo 20, against the same shop: connect a
fresh Odoo 20 database, Run Automatic Setup, import the products, a shop order
arriving, and a price change going to the shop. Run with ODOO_DB=woo_live_test20
on a freshly installed database served by odoo20-up.sh."""
import os
import re
os.environ.setdefault('ODOO_DB', 'woo_live_test20')
from live_common import *  # noqa: F401,F403,E402

RAW = os.path.join(HERE, 'raw_part15')
OUT = os.path.join(OUT_DIR, '15_Odoo_20_live_same_shop.mp4')
KEYS = dict(re.findall(r'^(\w+)\s*=\s*(\S+)', open('/home/odoo-dbsl/Downloads/odoo/wp-data/woocommerce-api-keys.txt').read(), re.M))


def to(page, selector):
    page.locator(selector).first.scroll_into_view_if_needed()
    page.wait_for_timeout(500)


def notified(page):
    page.wait_for_selector('.o_notification', timeout=180000)
    page.wait_for_timeout(1000)


with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)

    # ── 1. connect ─────────────────────────────────────────────────────
    odoo(page, '/odoo/action-dotbd_wordpress_connector.action_ecommerce_backend/new', '.o_form_view')
    h.sub("The same connector on Odoo 20, with the same shop. A fresh Odoo 20 database: a new shop, its address and its WooCommerce key.")
    h.click(page.locator('div[name=name] input'), after=150); h.type('DBSL Demo Store')
    h.click(page.locator('div[name=location] input'), after=150); h.type('http://localhost:8090')
    h.click(page.locator('div[name=woo_consumer_key] input'), after=150)
    page.locator('div[name=woo_consumer_key] input').fill(KEYS['woocommerce_ck'])
    h.click(page.locator('div[name=woo_consumer_secret] input'), after=150)
    page.locator('div[name=woo_consumer_secret] input').fill(KEYS['woocommerce_cs'])
    h.box('div[name=location]', 'The WordPress site', 'right')
    h.click(page.locator('.o_form_button_save').first, after=2500)
    h.finish_voice(); h.clear()

    # ── 2. automatic setup ─────────────────────────────────────────────
    h.sub("Run Automatic Setup: connection, taxes, gateways, shipping methods, webhooks and the automatic sync, in one click.")
    h.click(page.locator('button[name=action_auto_setup]'), after=500)
    notified(page)
    h.box('.o_notification', 'Every step ✔', 'left')
    h.finish_voice(); h.clear()
    page.wait_for_timeout(2000)
    h.sub("Import Products brings in the whole catalogue, with variants.")
    h.click(page.locator('button[name=action_import_products]'), after=500)
    notified(page)
    h.box('.o_notification', 'Products imported', 'left')
    h.finish_voice(); h.clear()

    # A new Odoo has no stock, and Odoo is the stock master: count the mugs.
    from rpc_helpers import kw
    mug_id = int(sql("select id from product_product where default_code='MUG-001'"))
    loc = kw('stock.warehouse', 'search_read', [[]], fields=['lot_stock_id'], limit=1)[0]['lot_stock_id'][0]
    q = kw('stock.quant', 'create', [{'product_id': mug_id, 'location_id': loc, 'inventory_quantity': 40}],
           context={'inventory_mode': True})
    kw('stock.quant', 'action_apply_inventory', [[q]], context={'inventory_mode': True})
    wait_until(lambda: wp_eval('echo wc_get_product(wc_get_product_id_by_sku("MUG-001"))->get_stock_quantity();') == '40', timeout=180)

    # ── 3. an order from the shop ──────────────────────────────────────
    add_to_cart(page, h, 'ceramic-coffee-mug', 2)
    shop(page, '/checkout/', '#billing_first_name')
    h.sub("A customer buys two mugs on the shop, cash on delivery.")
    fill_slow(page, h, '#billing_first_name', 'Omar')
    fill_slow(page, h, '#billing_last_name', 'Faruk')
    page.fill('#billing_address_1', '5 Lake Road'); page.fill('#billing_city', 'Oakland')
    page.select_option('#billing_state', 'CA'); page.fill('#billing_postcode', '94601')
    fill_slow(page, h, '#billing_email', 'omar.faruk@example.com')
    page.locator('#payment').scroll_into_view_if_needed()
    h.click(page.locator('label[for=payment_method_cod]'), after=600)
    h.finish_voice(); h.clear()
    h.click(page.locator('#place_order'), after=500)
    page.wait_for_url('**/order-received/**', timeout=90000, wait_until='domcontentloaded')
    page.wait_for_timeout(1200); resub(page)
    ref = re.search(r'order-received/(\d+)', page.url).group(1)
    so, _s = wait_until(lambda: sql("select id from sale_order where client_order_ref='%s'" % ref), timeout=240)
    page.goto('%s/odoo/action-sale.action_orders/%s' % (ODOO, so)); page.wait_for_selector('.o_form_view')
    page.wait_for_timeout(1500); resub(page)
    h.sub("Seconds later it is a confirmed sales order in Odoo 20, with the customer, the lines, shipping and tax.")
    h.box('div[name=partner_id]', 'Omar Faruk', 'right')
    h.box('div[name=order_line]', 'Mugs + shipping', 'above')
    h.finish_voice(); h.clear()

    # ── 4. Odoo 20 → shop ──────────────────────────────────────────────
    mug = sql("select product_tmpl_id from product_product where default_code='MUG-001'")
    odoo(page, '/odoo/action-sale.product_template_action/%s' % mug, '.o_form_view')
    h.sub("And the other way: the mug's price changes in Odoo 20.")
    h.click(page.locator('div[name=list_price] input'), after=200)
    page.locator('div[name=list_price] input').fill(''); h.type('14.50')
    h.click(page.locator('.o_form_button_save').first, after=2500)
    h.box('div[name=list_price]', '14.50', 'right')
    h.finish_voice(); h.clear()
    wait_until(lambda: wp_eval('echo wc_get_product(wc_get_product_id_by_sku("MUG-001"))->get_regular_price();') == '14.50', timeout=180)
    shop(page, '/product/ceramic-coffee-mug/', '.wc-block-components-product-price')
    h.sub("The shop has the new price. Odoo 19 and Odoo 20 work the same way.")
    h.box('.wc-block-components-product-price', '$14.50 from Odoo 20', 'right')
    h.finish_voice(); h.clear()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
