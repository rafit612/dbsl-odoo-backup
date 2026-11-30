"""Video 8, part F: the change made on Shopify reaches Odoo, and from Odoo the WordPress shop."""
from rv8_common import *  # noqa: F401,F403

RAW = os.path.join(RAWDIR, 'rv8f')
OUT = os.path.join(RAWDIR, 'v8f.mp4')

with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)
    wait_until(lambda: float(sql("select list_price from product_template where id=5") or 0) == 31.0, timeout=240)
    odoo(page, TOTE, '.o_form_view')
    h.sub("In Odoo: 31, from Shopify.")
    bx(page, h, 'div[name=list_price]', '31 from Shopify')
    h.finish_voice(); h.clear()
    h.sub("And the WordPress shop: 31 as well. One change on Shopify, the same price everywhere.")
    shop_price(page, h, '31', '31 on WordPress')
    h.finish_voice(); h.clear()
    odoo(page, '/odoo/settings#sale_management', '.o_setting_container, .settings')
    page.wait_for_timeout(1200)
    h.sub("A shop that should keep its own prices? Untick its relay here. Stock is always shared: an order on either shop takes stock from Odoo, and both shops get the new quantity.")
    bx(page, h, '#relay_shopify_to_wordpress, div[name=relay_shopify_to_wordpress]', 'Shopify → WordPress', 'right')
    bx(page, h, '#relay_wordpress_to_shopify, div[name=relay_wordpress_to_shopify]', 'WordPress → Shopify', 'right')
    h.finish_voice(); h.clear()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close(); browser.close()

finish(RAW, events, OUT)
