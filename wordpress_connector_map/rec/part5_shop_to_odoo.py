"""Part 5 — products from the shop into Odoo, done in WordPress admin.

The shop owner adds a product in WooCommerce (photo, new category, tag,
SKU, stock); Odoo creates it (the shop → Odoo setting allows it). A price
edit, unpublishing, a new coupon and moving the product to the trash follow
in Odoo. Runs after part 4 (snapshot after4).
"""
from live_common import *  # noqa: F401,F403

RAW = os.path.join(HERE, 'raw_part5')
OUT = os.path.join(OUT_DIR, '5_Shop_to_Odoo_automatic.mp4')


def odoo_template_id(sku):
    return sql("select id from product_template where default_code='%s'" % sku)


def open_odoo_product(page, tid):
    page.goto('%s/odoo/action-stock.product_template_action_product/%s' % (ODOO, tid))
    page.wait_for_selector('.o_form_view', timeout=60000)
    page.wait_for_timeout(1500)
    resub(page)


with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)

    # ── 0. the Odoo setting ─────────────────────────────────────────────
    odoo(page, '/odoo/action-dotbd_wordpress_connector.action_ecommerce_backend/1', '.o_form_view')
    page.locator('div[name=shop_product_sync]').scroll_into_view_if_needed()
    h.sub("The other way round. In Odoo's shop settings: products from the shop may be created and updated in Odoo.")
    h.box('div[name=shop_product_sync]', 'Shop → Odoo: create and update', 'right')
    h.box('div[name=shop_product_archive]', 'Deleted on the shop → archived', 'right')
    h.finish_voice(); h.clear()

    # ── 1. new product in WordPress ─────────────────────────────────────
    wp_login(page, h)
    wp_admin(page, 'post-new.php?post_type=product', '#title')
    h.sub("In WordPress I add a product: Linen Napkin Set, fourteen dollars.")
    fill_slow(page, h, '#title', 'Linen Napkin Set')
    h.click(page.locator('#_regular_price'), after=150); h.type('14')
    h.finish_voice()
    h.sub("Code NAP-001, twelve in stock.")
    h.click(page.locator('li.inventory_options a'), after=800)
    h.click(page.locator('#_sku'), after=150); h.type('NAP-001')
    h.click(page.locator('#_manage_stock'), after=600)
    h.click(page.locator('#_stock'), after=150); page.keyboard.press('Control+A'); h.type('12')
    h.finish_voice()
    h.sub("A new category, Home Textiles, a tag, Linen, and a photo.")
    h.click(page.locator('#product_cat-add-toggle'), after=600)
    h.click(page.locator('#newproduct_cat'), after=150); h.type('Home Textiles')
    h.click(page.locator('#product_cat-add-submit'), after=1800)
    h.click(page.locator('#new-tag-product_tag'), after=150); h.type('Linen')
    h.click(page.locator('#product_tag .tagadd'), after=900)
    h.click(page.locator('#set-post-thumbnail'), after=2000)
    tab = page.locator('#menu-item-browse')
    if tab.count() and tab.is_visible():
        h.click(tab, after=1500)
    h.click(page.locator('.media-modal .attachments .attachment').first, after=900)
    h.click(page.locator('.media-modal .media-button-select'), after=2000)
    h.finish_voice()
    h.sub("I publish it, on the shop only.")
    page.locator('#publish').scroll_into_view_if_needed()
    h.click(page.locator('#publish'), after=3000)
    page.wait_for_selector('#message, .notice-success', timeout=60000)
    resub(page)
    post_url = page.url
    h.finish_voice()

    tid, _secs = wait_until(lambda: odoo_template_id('NAP-001'), timeout=120)
    open_odoo_product(page, tid)
    h.sub("Odoo created it by itself: the name, the photo, the price, the new category, the code, and it shows Published.")
    h.box('div[name=image_1920]', 'Photo from the shop', 'left')
    h.box('div[name=list_price]', '$14', 'right')
    h.box('div[name=categ_id]', 'Home Textiles', 'right')
    h.box('div[name=default_code]', 'NAP-001', 'right')
    h.box('div[name=ecommerce_shop_status]', 'Published', 'below')
    h.finish_voice(); h.clear()

    # ── 2. price edit on the shop ───────────────────────────────────────
    page.goto(post_url); page.wait_for_selector('#title'); page.wait_for_timeout(1200); resub(page)
    h.sub("Back in WordPress, the price goes up to sixteen dollars. Update.")
    h.click(page.locator('#_regular_price'), after=150); page.keyboard.press('Control+A'); h.type('16')
    page.locator('#publish').scroll_into_view_if_needed()
    h.click(page.locator('#publish'), after=3000)
    h.finish_voice()
    wait_until(lambda: sql("select 1 from product_template where id=%s and list_price=16" % tid), timeout=90)
    open_odoo_product(page, tid)
    h.sub("Odoo has sixteen dollars.")
    h.box('div[name=list_price]', '$16 from the shop', 'right')
    h.finish_voice(); h.clear()

    # ── 3. unpublish on the shop ────────────────────────────────────────
    page.goto(post_url); page.wait_for_selector('#title'); page.wait_for_timeout(1200); resub(page)
    h.sub("Now I unpublish it in WordPress: status Draft, Update.")
    h.click(page.locator('a.edit-post-status'), after=800)
    page.select_option('#post_status', 'draft')
    h.click(page.locator('a.save-post-status'), after=800)
    h.click(page.locator('#publish'), after=3000)
    h.finish_voice()
    wait_until(lambda: sql("select 1 from dotbd_ecommerce_binding where model_name='product.template' and res_id=%s and remote_status='draft'" % tid), timeout=90)
    open_odoo_product(page, tid)
    h.sub("Odoo shows it as Draft on the shop, and offers Publish on Shop.")
    h.box('div[name=ecommerce_shop_status]', 'Draft', 'below')
    h.box('button[name=action_ecommerce_publish]', 'Publish again from Odoo', 'below')
    h.finish_voice(); h.clear()

    # ── 4. coupon made in WooCommerce ───────────────────────────────────
    wp_admin(page, 'post-new.php?post_type=shop_coupon', '#title')
    h.sub("A coupon made in WooCommerce: welcome5, five percent off.")
    fill_slow(page, h, '#title', 'welcome5')
    page.select_option('#discount_type', 'percent')
    h.click(page.locator('#coupon_amount'), after=150); page.keyboard.press('Control+A'); h.type('5')
    desc = page.locator('#woocommerce-coupon-description')
    if desc.count():
        h.click(desc, after=150); h.type('Welcome 5%')
    h.click(page.locator('#publish'), after=3000)
    h.finish_voice()
    wait_until(lambda: sql("select 1 from loyalty_rule where code='welcome5'"), timeout=90)
    odoo(page, '/odoo/action-loyalty.loyalty_program_discount_loyalty_action', '.o_view_controller')
    h.sub("In Odoo's Discount and Loyalty it is a promo code, ready to use on sales orders too.")
    h.box('.o_kanban_record:has-text("Welcome"), .o_data_row:has-text("Welcome")', 'From the shop', 'below')
    h.finish_voice(); h.clear()

    # ── 5. trash on the shop ────────────────────────────────────────────
    page.goto(post_url); page.wait_for_selector('#title'); page.wait_for_timeout(1200); resub(page)
    h.sub("Last, I move the napkins to the trash in WordPress.")
    h.click(page.locator('a.submitdelete'), after=3000)
    h.finish_voice()
    wait_until(lambda: sql("select 1 from product_template where id=%s and active=false" % tid), timeout=90)
    open_odoo_product(page, tid)
    h.sub("Odoo archives it: nothing is deleted, its history stays, and it is hidden from new sales.")
    h.box('.o_widget_web_ribbon, .ribbon', 'Archived', 'below')
    h.box('div[name=ecommerce_shop_status]', 'In shop trash', 'below')
    h.finish_voice(); h.clear()
    h.sub("Shop to Odoo: products, photos, prices, categories, tags, publish status, coupons and deletions.")
    h.finish_voice()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
