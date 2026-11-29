"""Part 2 — products both ways, live.

Odoo → shop: a new product with a NEW category is created in Odoo, exported,
and appears on the shop in that category with Odoo's stock; an inventory
change in Odoo reaches the shop by itself (scheduled stock push). The limit is
shown honestly: products with variants cannot be exported from Odoo yet.
Shop → Odoo: the shop adds a new colour to the T-shirt; Odoo gets the new
attribute value and variant through the product webhook.
Runs right after part 1 (same data).
"""
import subprocess, time
from live_common import *  # noqa: F401,F403

RAW = os.path.join(HERE, 'raw_part2')
OUT = os.path.join(OUT_DIR, '2_Products_both_ways.mp4')
ROW = '.o_data_row'

with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)

    # ── 1. new product in Odoo, new category ────────────────────────────
    odoo(page, '/odoo/action-stock.product_template_action_product/new', '.o_form_view')
    h.sub("Now the other direction. I create a new product in Odoo: a bamboo water bottle.")
    fill_slow(page, h, 'div[name=name] input, div[name=name] textarea', 'Bamboo Water Bottle')
    price = page.locator('div[name=list_price] input')
    h.click(price, after=150); page.keyboard.press('Control+A'); h.type('24')
    h.finish_voice()
    h.sub("A brand-new category, Outdoor, that the shop does not have yet.")
    categ = page.locator('div[name=categ_id] input')
    h.click(categ, after=200); h.type('Outdoor')
    page.wait_for_timeout(1200)
    h.click(page.locator('.o-autocomplete--dropdown-item:has-text("Create")').first, after=1200)
    ref = page.locator('div[name=default_code] input')
    h.click(ref, after=150); h.type('BOT-001')
    h.box('div[name=categ_id]', 'New category', 'right')
    h.finish_voice(); h.clear()
    h.sub("Fifteen bottles in stock, and I save.")
    qty = page.locator('div[name=qty_available] input').first
    h.click(qty, after=150); page.keyboard.press('Control+A'); h.type('15')
    h.click(page.locator('.o_form_button_save'), after=2500)
    h.finish_voice()

    h.sub("Action, Export to Shop. I publish it right away.")
    h.click(page.locator('.o_cp_action_menus .dropdown-toggle').first, after=900)
    h.click(page.locator('.dropdown-item:has-text("Export to Shop")').first, after=2000)
    page.wait_for_selector('.modal .o_form_view')
    h.click(page.locator('.modal label:has-text("Publish immediately")').first, after=600)
    h.box('.modal div[name=backend_id]', 'My shop', 'right')
    h.finish_voice(); h.clear()
    h.click(page.locator('.modal button[name=action_export]'), after=2500)
    wait_until(lambda: sql("select 1 from dotbd_ecommerce_binding b join product_template t on t.id=b.res_id where b.model_name='product.template' and t.default_code='BOT-001'"), timeout=30)
    h.box('.o_notification', '', 'left')
    h.sub("Exported. Now I look at the shop.")
    h.finish_voice(); h.clear()

    wait_until(lambda: woo_stock('BOT-001') == '15', timeout=150)
    shop(page, '/product-category/outdoor/', 'body')
    h.sub("The shop now has the Outdoor category, made by Odoo, with the bottle in it.")
    h.box('h1', 'Category from Odoo', 'below')
    h.box('li.product, .wc-block-product, .product', 'Bamboo Water Bottle', 'below')
    h.finish_voice(); h.clear()
    shop(page, '/product/bamboo-water-bottle/', '.stock')
    h.sub("Price twenty-four dollars, fifteen in stock: both came from Odoo.")
    h.box('p.price', '$24 from Odoo', 'right')
    h.box('p.stock', '15 in stock from Odoo', 'right')
    h.finish_voice(); h.clear()

    # ── 2. inventory change in Odoo reaches the shop ────────────────────
    shop(page, '/product/ceramic-coffee-mug/', '.stock')
    before = page.locator('p.stock').inner_text().strip()
    h.sub("The mug shows %s on the shop. A new delivery of mugs arrives in the warehouse." % before.lower())
    h.box('p.stock', before, 'right')
    h.finish_voice(); h.clear()
    odoo(page, '/odoo/action-stock.action_view_inventory_tree', '.o_list_view')
    h.sub("In Odoo I count forty mugs on the shelf and apply.")
    row = page.locator(f'{ROW}:has-text("Ceramic Coffee Mug")').first
    h.click(row.locator('td[name=inventory_quantity]'), after=500)
    page.keyboard.press('Control+A'); h.type('40')
    h.click(page.locator('.o_list_button_save').first, after=1500)
    row = page.locator(f'{ROW}:has-text("Ceramic Coffee Mug")').first
    h.click(row.locator('button[name=action_apply_inventory]'), after=2500)
    h.box(f'{ROW}:has-text("Ceramic Coffee Mug") td[name=quantity]', 'On hand 40', 'below')
    h.finish_voice(); h.clear()
    free = round(float(sql("select free_qty from (select sum(quantity)-sum(reserved_quantity) free_qty from stock_quant q join stock_location l on l.id=q.location_id join product_product pp on pp.id=q.product_id where l.usage='internal' and pp.default_code='MUG-001') x") or 0))
    h.sub("I don't press anything else. Odoo sends the stock to the shop by itself, every minute.")
    h.finish_voice()
    wait_until(lambda: woo_stock('MUG-001') == str(free), timeout=180)
    shop(page, '/product/ceramic-coffee-mug/', '.stock')
    h.sub("The shop shows %d: forty on hand, minus the mugs reserved for Jane's order, not shipped yet." % free)
    h.box('p.stock', '%d in stock, from Odoo' % free, 'right')
    h.finish_voice(); h.clear()

    # ── 3. the limit: variants cannot be exported from Odoo yet ─────────
    odoo(page, '/odoo/action-stock.product_template_action_product', '.o_kanban_view, .o_list_view')
    h.click(page.locator('.o_kanban_record:has-text("Cotton T-Shirt"), .o_data_row:has-text("Cotton T-Shirt")').first, after=2500)
    page.wait_for_selector('.o_form_view')
    h.sub("One limit: a product with variants, like this T-shirt, cannot be sent from Odoo to the shop yet.")
    h.click(page.locator('.o_cp_action_menus .dropdown-toggle').first, after=900)
    h.click(page.locator('.dropdown-item:has-text("Export to Shop")').first, after=2000)
    page.wait_for_selector('.modal .o_form_view')
    h.box('.modal .alert-warning', 'Variants: not supported yet', 'below')
    h.finish_voice(); h.clear()
    h.click(page.locator('.modal button:has-text("Cancel")').first, after=1200)

    # ── 4. shop → Odoo: a new colour with its variant ───────────────────
    h.sub("But the other way works: the shop owner adds a new colour, Green, to the T-shirt in WordPress.")
    subprocess.run(WPCLI + ['eval-file', os.path.join(HERE, 'wp_add_green.php')], capture_output=True)
    h.finish_voice()
    shop(page, '/product/cotton-t-shirt/', 'select[name=attribute_pa_color]')
    h.click(page.locator('select[name="attribute_pa_color"]'), after=300)
    page.keyboard.press('Escape')
    page.select_option('select[name="attribute_pa_color"]', label='Green')
    page.select_option('select[name="attribute_pa_size"]', label='M')
    page.wait_for_timeout(1200)
    h.sub("Green, size M is on sale on the shop.")
    h.box('select[name=attribute_pa_color]', 'New colour', 'right')
    h.box('.woocommerce-variation-availability', '5 in stock', 'right')
    h.finish_voice(); h.clear()
    wait_until(lambda: sql("select 1 from product_product where default_code='TSH-001-GM'"), timeout=150)
    odoo(page, '/odoo/action-stock.stock_product_normal_action', '.o_kanban_view, .o_list_view')
    if page.locator('.o_switch_view.o_list').count():
        h.click(page.locator('.o_switch_view.o_list').first, after=1500)
    h.click(page.locator('.o_searchview_input'), after=200); h.type('T-Shirt'); page.keyboard.press('Enter')
    page.wait_for_timeout(1800)
    h.sub("Odoo got it by itself: the Green colour, and the Green M variant with the shop's code.")
    h.box(f'{ROW}:has-text("TSH-001-GM")', 'From the shop, automatically', 'below')
    h.to(page.locator(f'{ROW}:has-text("TSH-001-GM")').first)
    h.finish_voice(); h.clear()
    h.sub("Orders, stock, categories, attributes and variants: the shop and Odoo stay in step.")
    h.finish_voice()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
