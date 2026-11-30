"""Video 7, Odoo part: markets and their prices, metafields, translations, bundles as kits."""
from lc import *  # noqa: F401,F403

RAW = os.path.join(RAWDIR, 'rv7_odoo')
OUT = os.path.join(RAWDIR, 'v7_part_odoo.mp4')
STORE = '/odoo/action-dotbd_shopify_connector.action_shopify_store/1'

with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)

    def bx(sel, note='', side='right'):
        page.locator(sel).first.evaluate("e => e.scrollIntoView({block: 'center'})")
        page.wait_for_timeout(300)
        h.box(sel, note, side)

    odoo(page, STORE, '.o_form_view')
    h.sub("Catalogs and markets: the store's Catalog and Markets tab.")
    h.click(page.locator('a[name=catalog]'), after=1200)
    h.finish_voice(); h.clear()
    h.sub("Load Markets reads Shopify's markets. Each gets an Odoo pricelist: Canada sells in Canadian dollars from the Canada pricelist.")
    bx('div[name=market_ids]', 'Market → Odoo pricelist', 'above')
    h.finish_voice(); h.clear()
    h.sub("Send Market Prices puts each pricelist's prices into that market's Shopify catalog.")
    h.click(page.locator('button[name=action_push_market_prices]'), after=600)
    page.wait_for_selector('.o_notification', timeout=120000)
    page.wait_for_timeout(800)
    h.box('.o_notification', 'Prices sent', 'left')
    h.finish_voice(); h.clear()
    page.wait_for_timeout(2000)
    h.sub("Metafields: any Shopify metafield can be tied to an Odoo field, one way or both. Here the care instructions.")
    bx('div[name=metafield_map_ids]', 'custom.care ↔ Odoo field', 'above')
    h.finish_voice(); h.clear()
    odoo(page, '/odoo/action-sale.product_template_action/19', '.o_form_view')
    h.sub("Translations. The Oxygen board's name, in Odoo's languages.")
    h.click(page.locator('.o_field_input_buttons button.o_field_translate').first, after=1800)
    h.finish_voice(); h.clear()
    h.sub("The French name here is the product's French translation on Shopify. Change either one, and the other follows.")
    h.box('.modal .modal-content', 'French ↔ Shopify French', 'left')
    h.finish_voice(); h.clear()
    close = page.locator('.modal .btn-close').first
    if close.count():
        h.click(close, after=800)
    odoo(page, '/odoo/action-mrp.mrp_bom_form_action/1', '.o_form_view')
    h.sub("Bundles. The Shopify bundle Board and Wax Starter Kit is a kit in Odoo: its components are one board and two waxes.")
    h.box('div[name=bom_line_ids]', 'Bundle components', 'above')
    h.box('div[name=type]', 'Kit', 'right')
    h.finish_voice(); h.clear()
    h.sub("Selling one kit takes those from stock, and the kit's stock on Shopify is what those components allow.")
    page.wait_for_timeout(500)
    h.finish_voice(); h.clear()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close(); browser.close()

finish(RAW, events, OUT)
