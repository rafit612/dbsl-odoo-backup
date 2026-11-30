"""Part 4 — products from Odoo to the shop, with no Export button.

The shop owner picks "Published" for products from Odoo in WooCommerce's own
settings (DBSL Odoo Connector plugin). Then, in Odoo: a new product with an
image, a new category and stock is simply saved — it appears on the shop; a
price edit follows; a product with variants (attribute + terms) arrives as a
variable product; Unpublish / Delete from Shop buttons; a promo code becomes
a shop coupon; the fixed-stock setting. Start from snapshot before4.
"""
import time
from live_common import *  # noqa: F401,F403

RAW = os.path.join(HERE, 'raw_part4')
OUT = os.path.join(OUT_DIR, '4_Odoo_to_shop_automatic.mp4')
IMG = os.path.join(HERE, 'img')


def odoo_new_product(page, h, name, price, sku=None, category=None, qty=None, image=None):
    odoo(page, '/odoo/action-stock.product_template_action_product/new', '.o_form_view')
    resub(page)
    fill_slow(page, h, 'div[name=name] input, div[name=name] textarea', name)
    box = page.locator('div[name=list_price] input')
    h.click(box, after=150); page.keyboard.press('Control+A'); h.type(str(price))
    if category:
        h.click(page.locator('div[name=categ_id] input'), after=200); h.type(category)
        page.wait_for_timeout(1300)
        existing = page.locator('.o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option) a').first
        create = page.locator('.o_m2o_dropdown_option_create a').first
        h.click(existing if existing.count() else create, after=1200)
    if sku:
        h.click(page.locator('div[name=default_code] input'), after=150); h.type(sku)
    if qty is not None:
        q = page.locator('div[name=qty_available] input').first
        h.click(q, after=150); page.keyboard.press('Control+A'); h.type(str(qty))
    if image:
        page.locator('div[name=image_1920] input[type=file]').set_input_files(image)
        page.wait_for_timeout(1500)


with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)

    # ── 0. the shop owner's setting ─────────────────────────────────────
    h.sub("Products made in Odoo now go to the shop by themselves. First, the shop owner chooses how they arrive.")
    wp_login(page, h)
    wp_admin(page, 'admin.php?page=wc-settings&tab=products&section=dbsl_odoo', '#dbsl_odoo_new_product_status')
    h.finish_voice()
    h.sub("In WooCommerce settings, Odoo tab: new products from Odoo, Published. I save.")
    h.click(page.locator('#dbsl_odoo_new_product_status'), after=300)
    page.keyboard.press('Escape')
    page.select_option('#dbsl_odoo_new_product_status', 'publish')
    h.box('#dbsl_odoo_new_product_status', 'Draft or Published', 'right')
    h.click(page.locator('.woocommerce-save-button'), after=2500)
    page.wait_for_selector('#dbsl_odoo_new_product_status')
    resub(page)
    h.finish_voice(); h.clear()

    # ── 1. a new product in Odoo: image, new category, stock ─────────────
    h.sub("In Odoo I create a cork coaster: price eight dollars, a new category Home and Table, thirty in stock, and a photo.")
    odoo_new_product(page, h, 'Cork Coaster', 8, sku='CRK-001', category='Home & Table', qty=30,
                     image=os.path.join(IMG, 'coaster.png'))
    h.box('div[name=categ_id]', 'New category', 'right')
    h.finish_voice(); h.clear()
    h.sub("I only save. I don't press any export button.")
    h.click(page.locator('.o_form_button_save'), after=2500)
    h.finish_voice()
    wait_until(lambda: woo_product_id('CRK-001') not in ('', '0'), timeout=120)
    t_url = page.url
    shop(page, '/product/cork-coaster/', '.product')
    h.sub("It is already on the shop: the photo, the price, the new category, and thirty in stock. Published, as the shop owner chose.")
    h.box('.woocommerce-product-gallery, .wp-block-woocommerce-product-image-gallery', 'Photo from Odoo', 'right')
    h.box('p.price', '$8 from Odoo', 'right')
    h.box('p.stock', '30 in stock', 'right')
    h.box('.posted_in, .product_meta', 'Home & Table', 'above')
    h.finish_voice(); h.clear()

    # ── 2. buttons on the Odoo product, then a price edit ───────────────
    page.goto(t_url); page.wait_for_selector('.o_form_view'); page.wait_for_timeout(1500); resub(page)
    h.sub("Back on the product in Odoo: it shows Published, and the manual buttons: Update, Unpublish, Delete from Shop.")
    h.box('div[name=ecommerce_shop_status]', 'Published on the shop', 'below')
    h.box('button[name=action_ecommerce_update]', '', 'below')
    h.box('button[name=action_ecommerce_unpublish]', '', 'below')
    h.box('button[name=action_ecommerce_delete]', 'Manual, as a fail-safe', 'below')
    h.finish_voice(); h.clear()
    h.sub("I change the price to nine dollars and save.")
    box = page.locator('div[name=list_price] input')
    h.click(box, after=150); page.keyboard.press('Control+A'); h.type('9')
    h.click(page.locator('.o_form_button_save'), after=2000)
    h.finish_voice()
    wait_until(lambda: wp_eval('echo wc_get_product(wc_get_product_id_by_sku("CRK-001"))->get_regular_price();') == '9.00', timeout=90)
    shop(page, '/product/cork-coaster/', '.product')
    h.sub("On the shop it is nine dollars, a second later.")
    h.box('p.price', '$9 from Odoo', 'right')
    h.finish_voice(); h.clear()

    # ── 3. variants: attribute + terms ──────────────────────────────────
    h.sub("Now a product with variants: a bamboo bowl in sizes M and L.")
    odoo_new_product(page, h, 'Bamboo Bowl', 15, category='Home & Table', image=os.path.join(IMG, 'bowl.png'))
    h.click(page.locator('a[name=variants], a:has-text("Attributes & Variants")').first, after=1200)
    h.click(page.locator('div[name=attribute_line_ids] a:has-text("Add a line"), div[name=attribute_line_ids] button:has-text("Add a line")').first, after=1000)
    h.click(page.locator('div[name=attribute_line_ids] .o_selected_row div[name=attribute_id] input').first, after=200)
    h.type('Size'); page.wait_for_timeout(1300)
    h.click(page.locator('.o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option) a').first, after=900)
    vals = page.locator('div[name=attribute_line_ids] .o_selected_row div[name=value_ids] input').first
    for value in ('M', 'L'):
        h.click(vals, after=200); h.type(value); page.wait_for_timeout(1200)
        h.click(page.locator('.o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option) a').first, after=900)
    h.box('div[name=attribute_line_ids]', 'Attribute Size: M, L', 'above')
    h.finish_voice(); h.clear()
    h.click(page.locator('.o_form_button_save'), after=3000)
    wait_until(lambda: wp_eval('foreach(wc_get_products(["name"=>"Bamboo Bowl","limit"=>1]) as $p) echo count($p->get_children());') == '2', timeout=120)
    shop(page, '/product/bamboo-bowl/', 'form.variations_form')
    h.sub("The shop has it as a variable product: the size attribute, its terms M and L, and both variations.")
    h.click(page.locator('select[name=attribute_pa_size]'), after=300); page.keyboard.press('Escape')
    page.select_option('select[name=attribute_pa_size]', label='L'); page.wait_for_timeout(1200)
    h.box('select[name=attribute_pa_size]', 'Size from Odoo', 'right')
    h.box('.woocommerce-variation-price, .single_variation', 'Variation L', 'right')
    h.finish_voice(); h.clear()

    # ── 4. unpublish + delete ───────────────────────────────────────────
    page.goto(t_url); page.wait_for_selector('.o_form_view'); page.wait_for_timeout(1500); resub(page)
    h.sub("Unpublish: the coaster is hidden on the shop.")
    h.click(page.locator('button[name=action_ecommerce_unpublish]'), after=2500)
    h.box('div[name=ecommerce_shop_status]', 'Draft on the shop', 'below')
    h.finish_voice(); h.clear()
    wp_admin(page, 'edit.php?post_type=product', '.wp-list-table')
    h.sub("In WordPress the coaster is now a draft.")
    h.box('tr:has-text("Cork Coaster")', 'Draft', 'below')
    h.finish_voice(); h.clear()
    page.goto(t_url); page.wait_for_selector('.o_form_view'); page.wait_for_timeout(1500); resub(page)
    h.sub("Delete from Shop moves it to the shop's trash. It stays in Odoo, and Export to Shop comes back.")
    h.click(page.locator('button[name=action_ecommerce_delete]'), after=1200)
    h.click(page.locator('.modal-footer .btn-primary').first, after=2500)
    h.box('button[name=action_ecommerce_export]', 'Export to Shop again', 'below')
    h.finish_voice(); h.clear()
    wp_admin(page, 'edit.php?post_status=trash&post_type=product', '.wp-list-table')
    h.sub("And here it is, in the shop's trash, where it can be restored.")
    h.box('tr:has-text("Cork Coaster")', 'In the trash', 'below')
    h.finish_voice(); h.clear()

    # ── 5. promo code → coupon ──────────────────────────────────────────
    h.sub("Coupons go both ways too. In Odoo, Discount and Loyalty, I add a promo code, ODOO10, ten percent off.")
    odoo(page, '/odoo/action-loyalty.loyalty_program_discount_loyalty_action', '.o_view_controller')
    import json, http.cookiejar, urllib.request  # noqa: E401
    jar = http.cookiejar.CookieJar(); op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def rpc(url, params):
        req = urllib.request.Request(ODOO + url, json.dumps({'jsonrpc': '2.0', 'params': params}).encode(),
                                     {'Content-Type': 'application/json'})
        return json.load(op.open(req, timeout=60)).get('result')
    rpc('/web/session/authenticate', {'db': 'woo_live_test', 'login': 'admin', 'password': 'admin'})
    rpc('/web/dataset/call_kw', {'model': 'loyalty.program', 'method': 'create', 'kwargs': {}, 'args': [{
        'name': 'Odoo 10% off', 'program_type': 'promo_code', 'trigger': 'with_code', 'applies_on': 'current',
        'rule_ids': [(5, 0, 0), (0, 0, {'mode': 'with_code', 'code': 'ODOO10', 'minimum_qty': 0})],
        'reward_ids': [(5, 0, 0), (0, 0, {'reward_type': 'discount', 'discount': 10, 'discount_mode': 'percent',
                                          'discount_applicability': 'order'})]}]})
    page.reload(); page.wait_for_selector('.o_view_controller'); page.wait_for_timeout(1500); resub(page)
    h.box('.o_kanban_record:has-text("Odoo 10%"), .o_data_row:has-text("Odoo 10%")', 'Promo code in Odoo', 'below')
    h.finish_voice(); h.clear()
    wait_until(lambda: wp_eval('$c=new WC_Coupon("odoo10"); echo $c->get_id();') not in ('', '0'), timeout=90)
    wp_admin(page, 'edit.php?post_type=shop_coupon', '.wp-list-table')
    h.sub("On the shop it is a coupon: code odoo10, percentage discount, ten.")
    h.box('tr:has-text("odoo10")', 'Coupon from Odoo', 'below')
    h.finish_voice(); h.clear()

    # ── 6. fixed stock ──────────────────────────────────────────────────
    odoo(page, '/odoo/action-dotbd_wordpress_connector.action_ecommerce_backend/1', '.o_form_view')
    page.locator('div[name=stock_export_rule]').scroll_into_view_if_needed()
    h.sub("Fixed stock export: the shop can show a fixed quantity instead of the real one. I set fifty.")
    h.click(page.locator('div[name=stock_export_rule] select, div[name=stock_export_rule] input').first, after=600)
    opt = page.locator('.o_select_menu_item:has-text("A fixed quantity"), .dropdown-item:has-text("A fixed quantity")').first
    if opt.count():
        h.click(opt, after=800)
    else:
        page.select_option('div[name=stock_export_rule] select', label='A fixed quantity')
    q = page.locator('div[name=stock_fixed_qty] input').first
    h.click(q, after=150); page.keyboard.press('Control+A'); h.type('50')
    h.box('div[name=stock_export_rule]', 'Fixed', 'right')
    h.click(page.locator('.o_form_button_save'), after=2000)
    h.finish_voice(); h.clear()
    wait_until(lambda: woo_stock('MUG-001') == '50', timeout=150)
    shop(page, '/product/ceramic-coffee-mug/', '.stock')
    h.sub("The shop shows fifty mugs. Switch it back to Real quantity, and the true stock returns.")
    h.box('p.stock', 'Fixed: 50', 'right')
    h.finish_voice(); h.clear()
    rpc('/web/dataset/call_kw', {'model': 'dotbd.ecommerce.backend', 'method': 'write', 'kwargs': {},
                                 'args': [[1], {'stock_export_rule': 'real'}]})
    h.sub("Odoo to the shop: products, photos, prices, categories, variants, publish, delete and coupons, without an export button.")
    h.finish_voice()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
