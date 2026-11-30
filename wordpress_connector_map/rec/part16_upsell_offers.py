"""Part 16 — Upsell and cross-sell offers made in Odoo: set on the product,
shown on the shop (product page and cart), a customer buying from them, the
order lines marked, the Upsell & Cross-sell Sales report, and an offer set in
WordPress coming into Odoo. Seed: none (clears the demo products' offers)."""
import re
from live_common import *  # noqa: F401,F403
from rpc_helpers import kw

RAW = os.path.join(HERE, 'raw_part16')
OUT = os.path.join(OUT_DIR, '16_Upsell_cross_sell_offers.mp4')
MUG = int(sql("select product_tmpl_id from product_product where default_code='MUG-001'"))
BOT = int(sql("select product_tmpl_id from product_product where default_code='BOT-001'"))
TOTE = int(sql("select product_tmpl_id from product_product where default_code='TOTE-001'"))


def to(page, selector):
    page.locator(selector).first.scroll_into_view_if_needed()
    page.wait_for_timeout(500)


def pick(page, h, field, text):
    h.click(page.locator('div[name=%s] input' % field), after=200)
    h.type(text)
    page.wait_for_timeout(1200)
    h.click(page.locator('.o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option) a').first, after=800)


def wp_offers(sku):
    return wp_eval('$p=wc_get_product(wc_get_product_id_by_sku("%s")); echo implode(",", $p->get_upsell_ids()), "|", '
                   'implode(",", $p->get_cross_sell_ids());' % sku)


# Start clean: no offers on the demo products, here or on the shop.
kw('product.template', 'write', [[MUG, BOT, TOTE], {'ecommerce_upsell_ids': [(5,)], 'ecommerce_cross_sell_ids': [(5,)]}])
wait_until(lambda: wp_offers('MUG-001') == '|', timeout=180)
gift_wc = wp_eval('echo wc_get_product_id_by_sku("GIFT-001");')
bottle_wc = wp_eval('echo wc_get_product_id_by_sku("BOT-001");')

with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)

    # ── 1. offers on the product, in Odoo ──────────────────────────────
    odoo(page, '/odoo/action-sale.product_template_action/%s' % MUG, '.o_form_view')
    h.sub("Offers are made in Odoo. On the Ceramic Coffee Mug, the new Shop Offers tab.")
    h.click(page.locator('a[name=ecommerce_offers]'), after=800)
    h.box('div[name=ecommerce_upsell_ids]', 'Upsells', 'below')
    h.finish_voice(); h.clear()
    h.sub("An upsell, shown on the mug's page: the Coffee Gift Box, the bigger buy.")
    pick(page, h, 'ecommerce_upsell_ids', 'Gift Box')
    h.box('div[name=ecommerce_upsell_ids]', 'Coffee Gift Box', 'below')
    h.finish_voice(); h.clear()
    h.sub("And a cross-sell, shown in the cart next to the mug: the Bamboo Water Bottle.")
    pick(page, h, 'ecommerce_cross_sell_ids', 'Bamboo Water')
    h.box('div[name=ecommerce_cross_sell_ids]', 'Bamboo Water Bottle', 'below')
    h.click(page.locator('.o_form_button_save').first, after=2500)
    h.finish_voice(); h.clear()
    wait_until(lambda: wp_offers('MUG-001') == '%s|%s' % (gift_wc, bottle_wc), timeout=180)

    # ── 2. on the shop ─────────────────────────────────────────────────
    shop(page, '/product/ceramic-coffee-mug/', '.wc-block-components-product-price')
    to(page, '.dbsl-upsells')
    h.sub("Seconds later, on the shop: \"You may also like\", with the gift box.")
    h.box('.dbsl-upsells', 'Upsell from Odoo', 'above')
    h.finish_voice(); h.clear()
    h.sub("The customer takes it.")
    h.click(page.locator('.dbsl-upsells a.add_to_cart_button').first, after=2500)
    h.finish_voice(); h.clear()
    add_to_cart(page, h, 'ceramic-coffee-mug', 1)
    shop(page, '/cart/', '.woocommerce-cart-form')
    to(page, '.cross-sells')
    h.sub("In the cart, next to the mug: \"You may be interested in\", the bottle.")
    h.box('.cross-sells', 'Cross-sell from Odoo', 'above')
    h.finish_voice(); h.clear()
    h.click(page.locator('.cross-sells a.add_to_cart_button').first, after=2500)
    shop(page, '/cart/', '.woocommerce-cart-form')
    h.sub("Added too. Mug, gift box and bottle.")
    h.box('.woocommerce-cart-form', 'Three items', 'right')
    h.finish_voice(); h.clear()

    # ── 3. the order in Odoo ───────────────────────────────────────────
    shop(page, '/checkout/', '#billing_first_name')
    h.sub("Checkout, cash on delivery.")
    fill_slow(page, h, '#billing_first_name', 'Nadia')
    fill_slow(page, h, '#billing_last_name', 'Rahman')
    page.fill('#billing_address_1', '12 Lake Road'); page.fill('#billing_city', 'Oakland')
    page.select_option('#billing_state', 'CA'); page.fill('#billing_postcode', '94601')
    fill_slow(page, h, '#billing_email', 'nadia.offers@example.com')
    page.locator('#payment').scroll_into_view_if_needed()
    h.click(page.locator('label[for=payment_method_cod]'), after=600)
    h.finish_voice(); h.clear()
    h.click(page.locator('#place_order'), after=500)
    page.wait_for_url('**/order-received/**', timeout=90000, wait_until='domcontentloaded')
    page.wait_for_timeout(1200); resub(page)
    ref = re.search(r'order-received/(\d+)', page.url).group(1)
    so, _s = wait_until(lambda: sql("select id from sale_order where client_order_ref='%s'" % ref), timeout=240)
    odoo(page, '/odoo/action-sale.action_orders/%s' % so, '.o_form_view')
    h.sub("In Odoo, every line bought from an offer is marked: the gift box as an Upsell, the bottle as a Cross-sell.")
    h.box('div[name=order_line]', 'Upsell + Cross-sell', 'above')
    h.finish_voice(); h.clear()

    # ── 4. the report ──────────────────────────────────────────────────
    odoo(page, '/odoo/action-dotbd_wordpress_connector.action_ecommerce_offer_report', '.o_pivot')
    h.sub("Reporting, Upsell and Cross-sell Sales: what the offers sold, by shop and by product.")
    h.box('.o_pivot', 'Revenue from offers', 'above')
    h.finish_voice(); h.clear()

    # ── 5. shop -> Odoo ────────────────────────────────────────────────
    tote_wc = wp_eval('echo wc_get_product_id_by_sku("TOTE-001");')
    wp_eval('$p=wc_get_product(%s); $p->set_upsell_ids(array(%s)); $p->save();' % (bottle_wc, tote_wc))
    wait_until(lambda: sql("select count(*) from dotbd_ecommerce_upsell_rel where template_id=%s and offer_id=%s"
                           % (BOT, TOTE)) == '1', timeout=180)
    wp_login(page, h)
    wp_admin(page, 'post.php?post=%s&action=edit' % bottle_wc, '#woocommerce-product-data')
    to(page, '#woocommerce-product-data')
    h.click(page.locator('li.linked_product_options a'), after=800)
    h.sub("It works the other way too. Offers set in WordPress, here a tote bag as the bottle's upsell...")
    h.box('#linked_product_data', 'Set in WordPress', 'above')
    h.finish_voice(); h.clear()
    odoo(page, '/odoo/action-sale.product_template_action/%s' % BOT, '.o_form_view')
    h.click(page.locator('a[name=ecommerce_offers]'), after=800)
    h.sub("...are on the product in Odoo.")
    h.box('div[name=ecommerce_upsell_ids]', 'Canvas Tote Bag', 'below')
    h.finish_voice(); h.clear()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
