"""Part 7 — install and configure, from nothing.

WordPress: upload the DBSL Odoo Connector plugin zip, activate it, set it,
create the WooCommerce REST API key. Odoo (a fresh database with Sales,
Inventory, Invoicing, Discount & Loyalty): install the app from Apps — the
stock, accounting and coupon bridges come by themselves — then create the
shop, paste the keys, test, map payments, register webhooks, import, and turn
on automatic sync. Odoo serves database woo_install_demo on :8080.
"""
from live_common import *  # noqa: F401,F403

RAW = os.path.join(HERE, 'raw_part7')
OUT = os.path.join(OUT_DIR, '7_Install_and_configure.mp4')
ZIP = os.path.join(OUT_DIR, 'dbsl-odoo-connector.zip')

with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)

    # ── WordPress: the plugin ───────────────────────────────────────────
    h.sub("Installing from scratch. First the WordPress side: I log in to the shop's admin.")
    wp_login(page, h)
    h.finish_voice()
    wp_admin(page, 'plugin-install.php', '.upload-view-toggle')
    h.sub("Plugins, Add New, Upload Plugin. I choose the file dbsl-odoo-connector.zip.")
    h.click(page.locator('.upload-view-toggle').first, after=900)
    page.locator('#pluginzip').set_input_files(ZIP)
    page.wait_for_timeout(800)
    h.box('.upload-plugin form, .upload-plugin-wrap', 'dbsl-odoo-connector.zip', 'below')
    h.finish_voice(); h.clear()
    h.click(page.locator('#install-plugin-submit'), after=3000)
    page.wait_for_selector('a.button-primary:has-text("Activate")', timeout=60000)
    resub(page)
    h.sub("Installed. Activate Plugin.")
    h.click(page.locator('a.button-primary:has-text("Activate")').first, after=3000)
    page.wait_for_selector('#wpbody'); resub(page)
    h.box('tr[data-slug="dbsl-odoo-connector"]', 'Active', 'below')
    h.finish_voice(); h.clear()

    wp_admin(page, 'admin.php?page=wc-settings&tab=products&section=dbsl_odoo', '#dbsl_odoo_new_product_status')
    h.sub("Its setting is under WooCommerce, Settings, Products, Odoo: products from Odoo arrive as Draft or Published.")
    h.box('#dbsl_odoo_new_product_status', 'Draft = review first', 'right')
    h.box('#dbsl_odoo_logging', 'odoo-sync log', 'right')
    h.finish_voice(); h.clear()

    wp_admin(page, 'admin.php?page=wc-settings&tab=advanced&section=keys&create-key=1', '#key_description')
    h.sub("Now a key for Odoo: WooCommerce, Settings, Advanced, REST API, Add key. Read and write.")
    fill_slow(page, h, '#key_description', 'Odoo')
    page.select_option('#key_permissions', 'read_write')
    h.box('#key_permissions', 'Read/Write', 'right')
    h.click(page.locator('#update_api_key'), after=3000)
    page.wait_for_selector('#key_consumer_key', timeout=60000)
    ck = page.input_value('#key_consumer_key')
    cs = page.input_value('#key_consumer_secret')
    resub(page)
    h.box('#key_consumer_key', 'Consumer key', 'right')
    h.box('#key_consumer_secret', 'Consumer secret', 'right')
    h.sub("WooCommerce shows the consumer key and secret once. I copy both into Odoo.")
    h.finish_voice(); h.clear()

    # ── Odoo: install the app ───────────────────────────────────────────
    odoo(page, '/odoo/apps', '.o_kanban_view')
    h.sub("In Odoo, Apps. The connector modules are in the server's addons folder. I search for WooCommerce.")
    h.click(page.locator('.o_searchview_input'), after=200)
    h.type('WooCommerce'); page.keyboard.press('Enter')
    page.wait_for_timeout(2000)
    card = page.locator('.o_kanban_record:has-text("E-commerce Connector")').first
    h.box('.o_kanban_record:has-text("E-commerce Connector")', 'The connector app', 'below')
    h.finish_voice(); h.clear()
    h.sub("Activate. Its helpers for Inventory, Invoicing and Discount and Loyalty install by themselves.")
    h.click(card.locator('button[name=button_immediate_install]'), after=1000)
    page.wait_for_selector('.o_main_navbar', timeout=300000)
    wait_until(lambda: sql_demo("select count(*) from ir_module_module where name like 'dotbd_ecommerce%' and state='installed'") == '4',
               timeout=300)
    page.wait_for_timeout(3000)
    h.finish_voice()
    odoo(page, '/odoo/apps', '.o_kanban_view')
    for _ in range(3):
        if page.locator('.o_searchview_facet .o_facet_remove').count():
            page.locator('.o_searchview_facet .o_facet_remove').first.click(); page.wait_for_timeout(800)
    h.click(page.locator('.o_searchview_input'), after=200)
    h.type('DotBD E-commerce'); page.keyboard.press('Enter'); page.wait_for_timeout(2000)
    h.sub("Four modules installed: the connector, and the stock, accounting and coupons bridges.")
    h.box('.o_kanban_renderer', 'Installed', 'above')
    h.finish_voice(); h.clear()

    # ── Odoo: configure the shop ────────────────────────────────────────
    odoo(page, '/odoo/action-dotbd_wordpress_connector.action_ecommerce_backend/new', '.o_form_view')
    h.sub("E-commerce, Shops, New. A name, the shop's address, and the two keys.")
    fill_slow(page, h, 'div[name=name] input', 'DBSL Demo Store')
    fill_slow(page, h, 'div[name=location] input', 'http://localhost:8090')
    h.click(page.locator('div[name=woo_consumer_key] input'), after=150); page.keyboard.insert_text(ck)
    h.click(page.locator('div[name=woo_consumer_secret] input'), after=150); page.keyboard.insert_text(cs)
    page.wait_for_timeout(600)
    h.box('div[name=woo_consumer_key]', 'Pasted', 'right')
    h.finish_voice(); h.clear()
    h.click(page.locator('.o_form_button_save'), after=2000)
    h.sub("Test Connection.")
    h.click(page.locator('button[name=action_test_connection]'), after=3500)
    h.box('div[name=state]', 'Connected', 'below')
    h.box('.o_notification', 'WooCommerce version, currency', 'left')
    h.finish_voice(); h.clear()

    page.locator('div[name=payment_map_ids]').scroll_into_view_if_needed()
    h.sub("Payment methods. Cash on delivery: confirm only. Online payment: invoice and payment into the bank.")
    pm = 'div[name=payment_map_ids]'
    for gateway, title, journal, policy in (('cod', 'Cash on delivery', None, 'confirm'),
                                            ('dbsl_online', 'Online payment', 'Bank', None)):
        h.click(page.locator(pm + ' a:has-text("Add a line")').first, after=900)
        row = pm + ' .o_selected_row'
        h.click(page.locator(row + ' td[name=woo_gateway_id] input'), after=150); h.type(gateway)
        h.click(page.locator(row + ' td[name=gateway_title] input'), after=150); h.type(title)
        if journal:
            h.click(page.locator(row + ' td[name=journal_id] input'), after=200); h.type(journal)
            page.wait_for_timeout(1200)
            h.click(page.locator('.o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option) a').first, after=800)
        if policy:
            sel = page.locator(row + ' td[name=policy] select')
            if sel.count():
                sel.select_option(label='Confirm only')
            else:
                h.click(page.locator(row + ' td[name=policy]'), after=500)
                h.click(page.locator('.o_select_menu_item:has-text("Confirm only"), .dropdown-item:has-text("Confirm only")').first, after=600)
    h.box(pm, 'Gateway → journal + what to do', 'above')
    h.finish_voice(); h.clear()
    h.click(page.locator('.o_form_button_save'), after=2000)

    page.locator('div[name=webhook_base_url]').scroll_into_view_if_needed()
    h.sub("The webhook address is this Odoo's own address. Register Webhooks: the shop will now tell Odoo about every change.")
    h.box('div[name=webhook_base_url]', 'Odoo address the shop can reach', 'right')
    page.locator('.o_form_view').first.evaluate('e => window.scrollTo(0, 0)')
    h.click(page.locator('button[name=action_register_webhooks]'), after=4000)
    h.box('button[name=action_view_webhooks]', '10 webhooks', 'below')
    h.finish_voice(); h.clear()
    h.sub("Import Products, then Import Customers, once.")
    h.click(page.locator('button[name=action_import_products]'), after=5000)
    h.box('.o_notification', '', 'left')
    h.click(page.locator('button[name=action_import_customers]'), after=4000)
    h.finish_voice(); h.clear()
    h.sub("Last: Turn On Automatic Sync. From now on everything syncs by itself.")
    h.click(page.locator('button[name=action_enable_auto_sync]'), after=3000)
    h.box('.o_notification', 'Automatic sync is on', 'left')
    h.finish_voice(); h.clear()
    odoo(page, '/odoo/action-stock.product_template_action_product', '.o_kanban_view, .o_list_view')
    h.sub("The shop's products are in Odoo, with photos, categories and variants. The shop is connected.")
    h.box('.o_kanban_renderer, .o_list_renderer', 'Imported from the shop', 'above')
    h.finish_voice(); h.clear()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
