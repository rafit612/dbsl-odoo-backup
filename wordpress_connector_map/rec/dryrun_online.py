"""Headless dry run 2: Jane logs in, buys T-shirt Blue L (last one) + 3 mugs,
pays with the online test gateway. Then Odoo is checked for order, invoice,
payment. Also probes the stock-out behaviour on the shop."""
import re, sys, time
from playwright.sync_api import sync_playwright
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec')
from dryrun_checkout import add, odoo_orders, SHOP  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp'
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome')
    page = b.new_page(viewport={'width': 1440, 'height': 900})
    page.goto(SHOP + '/my-account/')
    page.fill('#username', 'jane@example.com')
    page.fill('#password', 'Customer#2026')
    page.click('button[name=login]')
    page.wait_for_load_state('domcontentloaded')
    print('logged in:', 'Log out' in page.content())
    add(page, '/product/cotton-t-shirt/', 1, {'color': 'Blue', 'size': 'L'})
    add(page, '/product/ceramic-coffee-mug/', 3)
    page.goto(SHOP + '/checkout/')
    page.wait_for_selector('#billing_first_name')
    print('prefilled:', page.input_value('#billing_first_name'), page.input_value('#billing_email'))
    page.wait_for_timeout(1500)
    page.check('#payment_method_dbsl_online')
    page.click('#place_order')
    page.wait_for_url('**/order-received/**', timeout=60000)
    t0 = time.time()
    num = re.search(r'order-received/(\d+)', page.url).group(1)
    print('online order', num)

    # Stock-out probes
    page.goto(SHOP + '/product/cotton-t-shirt/')
    page.select_option('select[name="attribute_pa_color"]', label='Blue')
    page.select_option('select[name="attribute_pa_size"]', label='L')
    page.wait_for_timeout(800)
    print('Blue L now:', page.locator('.woocommerce-variation-availability').inner_text().strip())
    page.goto(SHOP + '/product/canvas-tote-bag/')
    print('Tote:', page.locator('.stock').first.inner_text().strip(),
          '| add-to-cart button present:', page.locator('button.single_add_to_cart_button').count())
    page.goto(SHOP + '/product/leather-wallet/')
    print('Wallet:', page.locator('.stock').first.inner_text().strip(),
          '| qty max:', page.get_attribute('input.qty', 'max'))
    page.screenshot(path=OUT + '/dry_wallet.png')
    b.close()

for i in range(60):
    hit = [o for o in odoo_orders() if o['client_order_ref'] == num]
    if hit:
        print('Odoo got it after %.1fs:' % (time.time() - t0), hit[0])
        break
    time.sleep(1)
else:
    print('NOT in Odoo after 60s')
