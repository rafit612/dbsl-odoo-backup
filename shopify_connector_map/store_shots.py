"""Clean Apps Store screenshots of the live Odoo databases (no captions, no cursor).

    python store_shots.py shopify|wordpress OUTDIR
Shopify: Odoo on :8072 (shopify_live_test). WordPress: Odoo on :8080 (woo_live_test) + shop on :8090.
"""
import os
import sys

from playwright.sync_api import sync_playwright

WHICH, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
ODOO = 'http://localhost:8072' if WHICH == 'shopify' else 'http://localhost:8080'
DB = 'shopify_live_test' if WHICH == 'shopify' else 'woo_live_test'

SA = '/odoo/action-dotbd_shopify_connector.'
WA = '/odoo/action-dotbd_wordpress_connector.'
SHOTS = {
    'shopify': [
        ('01_app_setup', SA + 'action_shopify_store/1', None),
        ('02_store_products', SA + 'action_shopify_store/1', 'a[name=products]'),
        ('03_store_orders', SA + 'action_shopify_store/1', 'a[name=orders]'),
        ('04_store_stock', SA + 'action_shopify_store/1', 'a[name=stock]'),
        ('05_store_accounting', SA + 'action_shopify_store/1', 'a[name=accounting]'),
        ('06_store_markets', SA + 'action_shopify_store/1', 'a[name=catalog]'),
        ('07_webhooks', SA + 'action_shopify_store/1', 'a[name=webhooks]'),
        ('08_orders', SA + 'action_shopify_orders', None),
        ('09_order_form', SA + 'action_shopify_orders/17', None),
        ('10_product_variants', '/odoo/action-sale.product_template_action/10', 'a[name=shopify]'),
        ('11_bindings', SA + 'action_shopify_binding', None),
        ('12_sync_logs', SA + 'action_shopify_log', None),
        ('13_queue', SA + 'action_shopify_queue', None),
        ('14_profit', '/odoo/action-dotbd_shopify_account.action_shopify_profit_report', None),
    ],
    'wordpress': [
        ('01_shops', WA + 'action_ecommerce_backend', None),
        ('02_shop_form', WA + 'action_ecommerce_backend/1', None),
        ('03_orders', '/odoo/action-sale.action_orders', None),
        ('04_order_form', '/odoo/action-sale.action_orders/14', None),
        ('05_product_variants', '/odoo/action-sale.product_template_action/4', None),
        ('06_bindings', WA + 'action_ecommerce_binding', None),
        ('07_sync_logs', WA + 'action_ecommerce_log', None),
        ('08_queue', WA + 'action_ecommerce_queue_line', None),
        ('09_webhooks', WA + 'action_ecommerce_webhook', None),
        ('10_profit', '/odoo/action-dotbd_wordpress_account.action_ecommerce_profit_report', None),
        ('11_offers', WA + 'action_ecommerce_offer_report', None),
        ('12_hub_settings', '/odoo/action-sale.action_sale_config_settings', None),
    ],
}

with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=True)
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    page = ctx.new_page()
    page.goto(ODOO + '/web/login?db=' + DB)
    page.fill('input[name=login]', 'admin')
    page.fill('input[name=password]', 'admin')
    page.click('button[type=submit]')
    page.wait_for_url('**/odoo**')
    for name, path, tab in SHOTS[WHICH]:
        page.goto(ODOO + path)
        page.wait_for_selector('.o_action_manager .o_view_controller', timeout=30000)
        page.wait_for_timeout(1500)
        if tab:
            page.click(tab)
            page.wait_for_timeout(1000)
        if name == '12_hub_settings':
            page.locator('#dotbd_online_shops, div[name=relay_shopify_to_wordpress]').first.scroll_into_view_if_needed()
            page.wait_for_timeout(600)
        page.mouse.move(1430, 890)
        page.screenshot(path=os.path.join(OUT, name + '.png'))
        print('shot', name)
    if WHICH == 'wordpress':
        page.goto('http://localhost:8090/wp-login.php')
        page.fill('#user_login', 'admin'); page.fill('#user_pass', 'admin'); page.click('#wp-submit')
        page.wait_for_timeout(2000)
        for name, path in (('13_woo_products', '/wp-admin/edit.php?post_type=product'),
                           ('14_woo_orders', '/wp-admin/admin.php?page=wc-orders'),
                           ('15_woo_plugin_settings', '/wp-admin/admin.php?page=wc-settings&tab=products&section=dbsl_odoo')):
            page.goto('http://localhost:8090' + path)
            page.wait_for_timeout(2500)
            page.screenshot(path=os.path.join(OUT, name + '.png'))
            print('shot', name)
    browser.close()
