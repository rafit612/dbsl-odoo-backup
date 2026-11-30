"""Part 8 — several companies, each with its own WooCommerce website.

One Odoo, two companies: DBSL Demo Store (shop on :8090) and Green Leaf Ltd
(shop on :8091). An order on Green Leaf's shop lands in Green Leaf: its
warehouse, its invoice journal, its stock. Each company only sees its own
shop and orders. A product made in Green Leaf goes only to Green Leaf's
shop. Start from snapshot "mc".
"""
import re, time
from live_common import *  # noqa: F401,F403

RAW = os.path.join(HERE, 'raw_part8')
OUT = os.path.join(OUT_DIR, '8_Multi_company_many_websites.mp4')
SHOP2 = 'http://localhost:8091'
ROW = '.o_data_row'


def companies(ctx, ids):
    ctx.add_cookies([{'name': 'cids', 'value': '-'.join(str(i) for i in ids), 'url': ODOO}])


def shop2(page, path, ready='body'):
    page.goto(SHOP2 + path)
    page.wait_for_selector(ready, timeout=60000)
    page.wait_for_timeout(900)
    resub(page)


with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)
    A, B = 1, int(sql("select id from res_company where name='Green Leaf Ltd'"))
    wp_eval2('update_option("dbsl_odoo_new_product_status", "publish");')  # Green Leaf publishes products from Odoo

    # ── 1. two companies, two websites ──────────────────────────────────
    companies(ctx, [A, B])
    odoo(page, '/odoo/action-dotbd_wordpress_connector.action_ecommerce_backend', '.o_list_view')
    h.sub("One Odoo, two companies, each with its own WooCommerce website.")
    h.box('.o_switch_company_menu', 'Two companies', 'below')
    h.box(f'{ROW}:has-text("DBSL Demo Store (WooCommerce)")', 'Shop of DBSL Demo Store', 'below')
    h.box(f'{ROW}:has-text("Green Leaf Store")', 'Shop of Green Leaf Ltd', 'below')
    h.finish_voice(); h.clear()
    h.click(page.locator(f'{ROW}:has-text("Green Leaf Store") td[name=name]').first, after=2500)
    page.wait_for_selector('.o_form_view')
    h.sub("Green Leaf's shop is its own WordPress site, linked to the company Green Leaf Ltd, with its own keys and payment journal.")
    h.box('div[name=location]', 'Second website', 'right')
    h.box('div[name=company_id]', 'Green Leaf Ltd', 'right')
    h.finish_voice(); h.clear()
    page.locator('div[name=products_company_only]').scroll_into_view_if_needed()
    h.sub("Its products belong to Green Leaf only: each company keeps its own catalogue. Or leave this off to share one catalogue.")
    h.box('div[name=products_company_only]', 'Separate catalogue', 'right')
    h.finish_voice(); h.clear()

    # ── 2. an order on the second website ───────────────────────────────
    shop2(page, '/shop/', '.products, .wc-block-product-template, main')
    h.sub("This is Green Leaf's website. A customer buys a blue watering can and a herb seed kit, and pays online.")
    h.box('h1, .wp-block-site-title', 'Green Leaf Store', 'below')
    h.finish_voice(); h.clear()
    page.goto(SHOP2 + '/product/watering-can/'); page.wait_for_selector('select[name=attribute_pa_color]'); resub(page)
    page.select_option('select[name="attribute_pa_color"]', label='Blue'); page.wait_for_timeout(800)
    h.click(page.locator('button.single_add_to_cart_button'), after=1800)
    page.goto(SHOP2 + '/product/herb-seed-kit/'); page.wait_for_selector('button.single_add_to_cart_button'); resub(page)
    h.click(page.locator('button.single_add_to_cart_button'), after=1800)
    page.goto(SHOP2 + '/checkout/'); page.wait_for_selector('#billing_first_name'); resub(page)
    fill_slow(page, h, '#billing_first_name', 'Mira')
    fill_slow(page, h, '#billing_last_name', 'Hossain')
    page.fill('#billing_address_1', '5 Garden Lane'); page.fill('#billing_city', 'Portland')
    page.select_option('#billing_state', 'OR'); page.fill('#billing_postcode', '97201')
    fill_slow(page, h, '#billing_email', 'mira.hossain@example.com')
    page.wait_for_timeout(1500)
    page.locator('#payment').scroll_into_view_if_needed()
    h.click(page.locator('label[for=payment_method_dbsl_online]'), after=600)
    h.click(page.locator('#place_order'), after=500)
    page.wait_for_url('**/order-received/**', timeout=90000, wait_until='domcontentloaded')
    page.wait_for_timeout(1500); resub(page)
    ref = re.search(r'order-received/(\d+)', page.url).group(1)
    h.box('text=Order #:', 'Green Leaf order %s, paid' % ref, 'below')
    h.finish_voice(); h.clear()

    def order_b():
        return sql("select so.id from sale_order so join dotbd_ecommerce_backend b on b.id=so.ecommerce_backend_id "
                   "where so.client_order_ref='%s' and b.company_id=%s and so.invoice_status='invoiced'" % (ref, B))
    order_id, _secs = wait_until(order_b, timeout=150)

    # ── 3. it lands in Green Leaf ───────────────────────────────────────
    companies(ctx, [A, B])
    odoo(page, '/odoo/action-sale.action_orders', '.o_list_view')
    h.sub("In Odoo the order arrived. It belongs to Green Leaf, not to the first company.")
    h.box(f'{ROW}:has-text("Mira Hossain")', 'From the second website', 'below')
    h.finish_voice(); h.clear()
    h.click(page.locator(f'{ROW}:has-text("Mira Hossain") td[name=name]').first, after=2500)
    page.wait_for_selector('.o_form_view')
    page.locator('a[name=other_information], a:has-text("Other Info")').first.click(); page.wait_for_timeout(1200)
    h.sub("Company Green Leaf Ltd, shipped from Green Leaf's warehouse, and invoiced and paid in Green Leaf's books.")
    h.box('div[name=company_id]', 'Green Leaf Ltd', 'right')
    h.box('div[name=warehouse_id]', 'Its own warehouse', 'right')
    h.box('button[name=action_view_invoice]', 'Invoice in Green Leaf', 'below')
    h.finish_voice(); h.clear()
    h.click(page.locator('button[name=action_view_invoice]'), after=2500)
    page.wait_for_selector('.o_form_view')
    h.sub("The invoice is in Green Leaf's sales journal, with its own numbering, and paid.")
    h.box('div[name=journal_id]', "Green Leaf's journal", 'right')
    h.box('.ribbon, .o_widget_web_ribbon', 'Paid', 'below')
    h.finish_voice(); h.clear()

    # ── 4. each company sees only its own ───────────────────────────────
    companies(ctx, [A])
    odoo(page, '/odoo/action-dotbd_wordpress_connector.action_ecommerce_backend', '.o_list_view')
    h.sub("Now I work only in DBSL Demo Store. I see only its own shop, and none of Green Leaf's orders.")
    h.box('.o_switch_company_menu', 'Only DBSL Demo Store', 'below')
    h.box('.o_list_renderer', 'One shop', 'above')
    h.finish_voice(); h.clear()
    odoo(page, '/odoo/action-sale.action_orders', '.o_list_view')
    h.box('.o_list_renderer', 'No Green Leaf orders here', 'above')
    h.sub("Green Leaf's order is not in this list: the companies are kept apart.")
    h.finish_voice(); h.clear()

    # ── 5. a product made in Green Leaf goes only to Green Leaf's site ─
    companies(ctx, [B])
    odoo(page, '/odoo/action-stock.product_template_action_product/new', '.o_form_view')
    h.sub("Working in Green Leaf, I create a new product: a garden trowel, twelve dollars.")
    fill_slow(page, h, 'div[name=name] input, div[name=name] textarea', 'Garden Trowel')
    box = page.locator('div[name=list_price] input')
    h.click(box, after=150); page.keyboard.press('Control+A'); h.type('12')
    h.click(page.locator('div[name=default_code] input'), after=150); h.type('GL-TROWEL')
    h.click(page.locator('.o_form_button_save'), after=2500)
    if page.url.rstrip('/').endswith('/new'):      # the click missed: Odoo's own shortcut
        page.keyboard.press('Alt+s'); page.wait_for_timeout(2500)
    wait_until(lambda: sql("select id from product_template where default_code='GL-TROWEL'"), timeout=30)
    h.finish_voice()
    wait_until(lambda: wp_eval2('echo wc_get_product_id_by_sku("GL-TROWEL");') not in ('', '0'), timeout=120)
    shop2(page, '/product/garden-trowel/', '.product')
    h.sub("It is on Green Leaf's website, published, as Green Leaf's plugin setting says.")
    h.box('h1', 'On Green Leaf Store', 'right')
    h.finish_voice(); h.clear()
    first_has = wp_eval('echo wc_get_product_id_by_sku("GL-TROWEL");')
    shop(page, '/?s=Garden+Trowel&post_type=product', 'body')
    h.sub("And not on the first company's website: searching DBSL Demo Store finds nothing.")
    h.box('main, .woocommerce-info, .wp-block-query-no-results', 'Not here' if first_has in ('', '0') else 'CHECK', 'below')
    h.finish_voice(); h.clear()
    h.sub("Many companies, many WooCommerce websites, one Odoo: each shop works in its own company.")
    h.finish_voice()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
