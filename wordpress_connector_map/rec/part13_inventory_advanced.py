"""Part 13 — inventory, advanced: stock pushed on every movement, pushing
selected products, importing the shop's stock into a warehouse, and the
stock of all companies. Seed: odoo_seed_part13.py."""
from live_common import *  # noqa: F401,F403
from rpc_helpers import kw

RAW = os.path.join(HERE, 'raw_part13')
OUT = os.path.join(OUT_DIR, '13_Inventory_realtime_import_all_companies.mp4')
SHOP_FORM = '/odoo/action-dotbd_wordpress_connector.action_ecommerce_backend/1'


def to(page, selector):
    page.locator(selector).first.scroll_into_view_if_needed()
    page.wait_for_timeout(500)


def save(page, h):
    h.click(page.locator('.o_form_button_save').first, after=2000)


def shop_qty(sku):
    return wp_eval('echo wc_get_product(wc_get_product_id_by_sku("%s"))->get_stock_quantity();' % sku)


def count(sku, qty, warehouse=1):
    pid = int(sql("select id from product_product where default_code='%s'" % sku))
    loc = kw('stock.warehouse', 'read', [[warehouse], ['lot_stock_id']])[0]['lot_stock_id'][0]
    q = kw('stock.quant', 'create', [{'product_id': pid, 'location_id': loc, 'inventory_quantity': qty}],
           context={'inventory_mode': True})
    kw('stock.quant', 'action_apply_inventory', [[q]], context={'inventory_mode': True})


def tmpl(code):
    return sql("select product_tmpl_id from product_product where default_code='%s'" % code)


with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)

    # ── 1. settings ────────────────────────────────────────────────────
    odoo(page, SHOP_FORM, '.o_form_view')
    to(page, 'div[name=stock_realtime]')
    h.sub("Inventory. Push Stock on Every Movement is on: any receipt, delivery or count goes to the shop within seconds.")
    h.box('div[name=stock_realtime]', 'Real time', 'right')
    h.box('div[name=stock_all_companies]', 'All companies', 'right')
    h.finish_voice(); h.clear()

    # ── 2. real time ───────────────────────────────────────────────────
    shop(page, '/product/canvas-tote-bag/', '.stock')
    before = shop_qty('TOTE-001')
    h.sub("The tote bag on the shop right now.")
    h.box('.stock', '%s in stock' % before, 'right')
    h.finish_voice(); h.clear()
    odoo(page, '/odoo/action-sale.product_template_action/%s' % tmpl('TOTE-001'), '.o_form_view')
    h.sub("A delivery of twenty tote bags arrives in the warehouse.")
    current = float(sql("select coalesce(sum(quantity),0) from stock_quant q join stock_location l on l.id=q.location_id "
                        "where l.usage='internal' and l.warehouse_id=1 and q.product_id=(select id from product_product where default_code='TOTE-001')"))
    count('TOTE-001', current + 20)
    page.reload(); page.wait_for_selector('.o_form_view'); page.wait_for_timeout(1500); resub(page)
    h.box('button[name=action_open_quants]', '+20 on hand', 'below')
    h.finish_voice(); h.clear()
    wait_until(lambda: shop_qty('TOTE-001') != before, timeout=180)
    shop(page, '/product/canvas-tote-bag/', '.stock')
    h.sub("Seconds later the shop has them too — no button, no waiting for a schedule.")
    h.box('.stock', '%s in stock' % shop_qty('TOTE-001'), 'right')
    h.finish_voice(); h.clear()

    # ── 3. push selected products ──────────────────────────────────────
    odoo(page, '/odoo/action-sale.product_template_action', '.o_kanban_view, .o_list_view')
    lst = page.locator('.o_switch_view.o_list, button[data-tooltip="List"]')
    if lst.count():
        h.click(lst.first, after=1500)
    page.wait_for_selector('.o_list_view')
    h.sub("Or push chosen products on demand: select them, Actions, Push Stock to Shops.")
    for name in ('Canvas Tote Bag', 'Ceramic Coffee Mug'):
        h.click(page.locator('.o_data_row:has-text("%s") .o_list_record_selector' % name).first, after=500)
    h.click(page.locator('.o_cp_action_menus button, .o_control_panel_actions button:has-text("Actions")').first, after=900)
    h.click(page.locator('.o-dropdown-item:has-text("Push Stock to Shops"), .dropdown-item:has-text("Push Stock to Shops")').first, after=500)
    page.wait_for_selector('.o_notification', timeout=60000); page.wait_for_timeout(800)
    h.box('.o_notification', 'Sent', 'left')
    h.finish_voice(); h.clear()

    # ── 4. import the shop's stock ─────────────────────────────────────
    wp_eval('$p=wc_get_product(wc_get_product_id_by_sku("BOT-001")); $p->set_stock_quantity(77); $p->save();')
    odoo(page, SHOP_FORM, '.o_form_view')
    to(page, 'div[name=stock_import_warehouse_id]')
    h.sub("Going live, the shop's own stock is the truth: the bottles were counted on the shop, seventy-seven. Import Stock from Shop sets that in the warehouse.")
    h.click(page.locator('div[name=stock_import_warehouse_id] input'), after=200); h.type('My Comp')
    page.wait_for_timeout(1200)
    h.click(page.locator('.o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option) a').first, after=800)
    save(page, h)
    h.click(page.locator('button[name=action_import_stock]'), after=1200)
    h.click(page.locator('.modal .btn-primary').first, after=500)
    page.wait_for_selector('.o_notification', timeout=90000); page.wait_for_timeout(800)
    h.box('.o_notification', 'Stock set in the warehouse', 'left')
    h.finish_voice(); h.clear()
    odoo(page, '/odoo/action-sale.product_template_action/%s' % tmpl('BOT-001'), '.o_form_view')
    h.sub("The bottle's on-hand quantity in Odoo is now the shop's seventy-seven.")
    h.box('button[name=action_open_quants]', '77 on hand', 'below')
    h.finish_voice(); h.clear()

    # ── 5. stock of all companies ──────────────────────────────────────
    kw('dotbd.ecommerce.backend', 'action_push_stock', [[1]])     # start from this company's own stock
    odoo(page, SHOP_FORM, '.o_form_view')
    before = shop_qty('MUG-001')
    to(page, 'div[name=stock_all_companies]')
    h.sub("One shop can also sell the whole group's stock: Green Leaf's warehouse holds ten more mugs; the shop offers %s now." % before + " I tick Stock of All Companies and push.")
    h.click(page.locator('div[name=stock_all_companies] input'), after=600)
    save(page, h)
    h.click(page.locator('button[name=action_push_stock]'), after=500)
    page.wait_for_selector('.o_notification', timeout=60000); page.wait_for_timeout(800)
    h.finish_voice(); h.clear()
    shop(page, '/product/ceramic-coffee-mug/', '.stock')
    h.sub("The shop now offers both companies' mugs: %s before, %s now." % (before, shop_qty('MUG-001')))
    h.box('.stock', 'Both companies', 'right')
    h.finish_voice(); h.clear()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
