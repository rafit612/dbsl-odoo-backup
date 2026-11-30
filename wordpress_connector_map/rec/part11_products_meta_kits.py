"""Part 11 — products: metadata (GTIN) both ways, a kit whose shop stock is
what its components can make, excluding a product from the sync, and
Import by Date / ID. Run odoo_seed_part11.py first."""
from live_common import *  # noqa: F401,F403

RAW = os.path.join(HERE, 'raw_part11')
OUT = os.path.join(OUT_DIR, '11_Products_metadata_kits_exclude_import.mp4')
SHOP_FORM = '/odoo/action-dotbd_wordpress_connector.action_ecommerce_backend/1'
ROW = '.o_data_row'


def to(page, selector):
    page.locator(selector).first.scroll_into_view_if_needed()
    page.wait_for_timeout(500)


def save(page, h):
    h.click(page.locator('.o_form_button_save').first, after=2000)


def tmpl(code):
    return sql("select product_tmpl_id from product_product where default_code='%s'" % code)


def set_qty(code, qty):
    from rpc_helpers import kw
    pid = int(sql("select id from product_product where default_code='%s'" % code))
    loc = kw('stock.warehouse', 'read', [[1], ['lot_stock_id']])[0]['lot_stock_id'][0]
    q = kw('stock.quant', 'search', [[('product_id', '=', pid), ('location_id', '=', loc)]], limit=1)
    return pid, loc, q


with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)

    # ── 1. metadata: GTIN ⇄ Barcode ────────────────────────────────────
    odoo(page, SHOP_FORM, '.o_form_view')
    to(page, 'div[name=meta_map_ids]')
    h.sub("Products. The shop keeps each product's GTIN in its meta data. I map that key to Odoo's Barcode, both ways.")
    mm = 'div[name=meta_map_ids]'
    h.click(page.locator(mm + ' a:has-text("Add a line")').first, after=900)
    h.click(page.locator(mm + ' .o_selected_row td[name=meta_key] input'), after=150); h.type('_gtin')
    h.click(page.locator(mm + ' .o_selected_row td[name=field_id] input'), after=200); h.type('Barcode')
    page.wait_for_timeout(1300)
    h.click(page.locator('.o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option) a').first, after=800)
    h.click(page.locator(mm + ' .o_selected_row td[name=direction] .o_select_menu').first, after=700)
    h.click(page.locator('.o_select_menu_item:has-text("Both ways")').first, after=700)
    h.box(mm, 'Product _gtin ⇄ Barcode', 'above')
    save(page, h)
    h.finish_voice(); h.clear()

    odoo(page, '/odoo/action-sale.product_template_action/%s' % tmpl('MUG-001'), '.o_form_view')
    h.sub("I give the mug its barcode in Odoo and save.")
    h.click(page.locator('div[name=barcode] input'), after=200)
    page.locator('div[name=barcode] input').fill(''); h.type('4006381333931')
    h.box('div[name=barcode]', 'Barcode', 'right')
    save(page, h)
    h.finish_voice(); h.clear()
    wait_until(lambda: wp_eval('echo wc_get_product(wc_get_product_id_by_sku("MUG-001"))->get_meta("_gtin");') == '4006381333931', timeout=180)
    shop(page, '/product/ceramic-coffee-mug/', '.product_meta')
    page.locator('.product_meta').scroll_into_view_if_needed(); page.wait_for_timeout(600)
    h.sub("Seconds later the shop shows it as the product's GTIN.")
    h.box('.dbsl-gtin', 'GTIN from Odoo', 'right')
    h.finish_voice(); h.clear()

    wp_eval('$p=wc_get_product(wc_get_product_id_by_sku("MUG-001")); $p->update_meta_data("_gtin","4006381333948"); $p->save();')
    wait_until(lambda: sql("select barcode from product_product where default_code='MUG-001'") == '4006381333948', timeout=180)
    odoo(page, '/odoo/action-sale.product_template_action/%s' % tmpl('MUG-001'), '.o_form_view')
    h.sub("And the other way: a feed plugin on the shop corrected the GTIN. Odoo's barcode followed.")
    h.box('div[name=barcode]', '4006381333948 from the shop', 'right')
    h.finish_voice(); h.clear()

    # ── 2. a kit ───────────────────────────────────────────────────────
    box = tmpl('GIFT-001')
    odoo(page, '/odoo/action-sale.product_template_action/%s' % box, '.o_form_view')
    h.sub("A kit: the Coffee Gift Box is two mugs and four cork coasters, a kit bill of materials. Odoo has twenty coasters, so it can make five boxes.")
    bom = page.locator('button[name=action_view_bom], button:has-text("Bill of Materials")')
    h.box('.o_form_view .oe_button_box', 'Kit: 2 mugs + 4 coasters', 'below')
    h.finish_voice(); h.clear()
    h.sub("Export to Shop, published.")
    h.click(page.locator('button[name=action_ecommerce_export]'), after=1500)
    h.click(page.locator('.modal div[name=status] label[for$="_publish"]').first, after=600)
    h.click(page.locator('.modal button[name=action_export]'), after=3500)
    h.finish_voice(); h.clear()
    wait_until(lambda: wp_eval('$i=wc_get_product_id_by_sku("GIFT-001"); echo $i ? wc_get_product($i)->get_stock_quantity() : "";') == '5', timeout=120)
    shop(page, '/?p=%s' % wp_eval('echo wc_get_product_id_by_sku("GIFT-001");'), '.product')
    h.sub("On the shop: five gift boxes in stock — what the components can make.")
    h.box('.stock', '5 in stock', 'right')
    h.finish_voice(); h.clear()

    from rpc_helpers import kw
    pid, loc, _q = set_qty('CRK-001', 0)
    odoo(page, '/odoo/action-sale.product_template_action/%s' % tmpl('CRK-001'), '.o_form_view')
    h.sub("The warehouse counts the coasters again: only eight. That is two boxes.")
    q = kw('stock.quant', 'create', [{'product_id': pid, 'location_id': loc, 'inventory_quantity': 8}], context={'inventory_mode': True})
    kw('stock.quant', 'action_apply_inventory', [[q]], context={'inventory_mode': True})
    page.reload(); page.wait_for_selector('.o_form_view'); page.wait_for_timeout(1500); resub(page)
    h.box('button[name=action_open_quants]', 'On hand: 8', 'below')
    h.finish_voice(); h.clear()
    wait_until(lambda: wp_eval('echo wc_get_product(wc_get_product_id_by_sku("GIFT-001"))->get_stock_quantity();') == '2', timeout=180)
    shop(page, '/?p=%s' % wp_eval('echo wc_get_product_id_by_sku("GIFT-001");'), '.product')
    h.sub("The shop followed by itself: two gift boxes left. A kit's stock follows every component.")
    h.box('.stock', '2 in stock', 'right')
    h.finish_voice(); h.clear()

    # ── 3. exclude a product ───────────────────────────────────────────
    wallet = tmpl('WAL-001')
    odoo(page, '/odoo/action-sale.product_template_action/%s' % wallet, '.o_form_view')
    h.sub("Some products should stay out of the sync. I tick Exclude from Shop Sync on the wallet, then change its price.")
    h.click(page.locator('div[name=ecommerce_exclude] input'), after=700)
    h.box('span[name=ecommerce_exclude_option]', 'Exclude from Shop Sync', 'below')
    h.click(page.locator('div[name=list_price] input'), after=200)
    page.locator('div[name=list_price] input').fill(''); h.type('49')
    save(page, h)
    h.finish_voice(); h.clear()
    page.wait_for_timeout(8000)
    shop(page, '/product/leather-wallet/', '.product')
    h.sub("The shop still sells it at forty-five: nothing was sent, and shop edits to it are ignored too.")
    h.box('.wc-block-components-product-price', 'Unchanged', 'right')
    h.finish_voice(); h.clear()

    # ── 4. import by date / ID ─────────────────────────────────────────
    odoo(page, SHOP_FORM, '.o_form_view')
    h.sub("Last, Import by Date or ID: bring in products, customers or orders changed in a date range, or chosen by their shop IDs.")
    h.click(page.locator('button[name=action_open_import_wizard]'), after=1500)
    h.click(page.locator('.modal div[name=what] label[for$="_product"]').first, after=500)
    h.click(page.locator('.modal div[name=date_from] input'), after=300)
    page.locator('.modal div[name=date_from] input').fill('11/01/2026 00:00:00')
    page.keyboard.press('Escape') if page.locator('.o_datetime_picker').count() else None
    page.locator('.modal .modal-title').click()
    h.box('.modal .modal-body', 'Products changed since Nov 1', 'right')
    h.finish_voice(); h.clear()
    h.click(page.locator('.modal button[name=action_import]'), after=500)
    page.wait_for_selector('.o_notification', timeout=90000); page.wait_for_timeout(800)
    h.sub("Done: every product changed since the first of November was read again from the shop, and the sync log has the counts.")
    h.box('.o_notification', 'Imported', 'left')
    h.finish_voice(); h.clear()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
