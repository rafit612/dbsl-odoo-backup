"""Part 12 — orders, advanced: which statuses to import, items and address
changed on the shop after checkout (upsell), the warehouse chosen by ZIP
code, tracking numbers from the shop, Completed on the shop validating the
delivery, and the "shipped without tracking" filter. Seed: odoo_seed_part12.py."""
import json
import secrets
from live_common import *  # noqa: F401,F403

RAW = os.path.join(HERE, 'raw_part12')
OUT = os.path.join(OUT_DIR, '12_Orders_upsell_address_warehouse_tracking.mp4')
SHOP_FORM = '/odoo/action-dotbd_wordpress_connector.action_ecommerce_backend/1'


def to(page, selector):
    page.locator(selector).first.scroll_into_view_if_needed()
    page.wait_for_timeout(500)


def save(page, h):
    h.click(page.locator('.o_form_button_save').first, after=2000)


def new_order(first, last, city, postcode, sku='MUG-001', qty=1):
    billing = {'first_name': first, 'last_name': last, 'email': '%s.%s@example.com' % (first.lower(), secrets.token_hex(2)),
               'country': 'US', 'state': 'CA', 'city': city, 'address_1': '1 Main St', 'postcode': postcode}
    return wp_eval('''$o=wc_create_order(); $o->add_product(wc_get_product(wc_get_product_id_by_sku("%s")),%s);
$b=json_decode('%s', true); $o->set_address($b,"billing"); $o->set_address($b,"shipping");
$sh=new WC_Order_Item_Shipping(); $sh->set_method_title("Flat rate"); $sh->set_method_id("flat_rate"); $sh->set_total(5); $o->add_item($sh);
$o->set_payment_method("cod"); $o->set_payment_method_title("Cash on delivery"); $o->calculate_totals(); $o->save();
$o->update_status("processing"); echo $o->get_id();''' % (sku, qty, json.dumps(billing))).splitlines()[-1]


def odoo_so(ref):
    so, _s = wait_until(lambda: sql("select id from sale_order where client_order_ref='%s' and ecommerce_backend_id=1" % ref), timeout=240)
    return so


def open_so(page, so):
    page.goto('%s/odoo/action-sale.action_orders/%s' % (ODOO, so)); page.wait_for_selector('.o_form_view')
    page.wait_for_timeout(1500); resub(page)


with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)

    # ── 1. which orders ────────────────────────────────────────────────
    odoo(page, SHOP_FORM, '.o_form_view')
    to(page, 'div[name=order_status_ids]')
    h.sub("Orders, advanced. First: which orders to import. Only Processing and Completed — unpaid bank transfers wait on the shop.")
    for label in ('Processing', 'Completed'):
        h.click(page.locator('div[name=order_status_ids] input'), after=200); h.type(label[:6])
        page.wait_for_timeout(1000)
        h.click(page.locator('.o-autocomplete--dropdown-item a:has-text("%s")' % label).first, after=600)
    h.box('div[name=order_status_ids]', 'Processing, Completed', 'right')
    h.box('div[name=order_update_lines]', 'Follow item changes', 'right')
    h.box('div[name=order_update_shipping]', 'Follow address changes', 'right')
    h.finish_voice(); h.clear()

    # ── 2. warehouse by ZIP ────────────────────────────────────────────
    to(page, 'div[name=warehouse_rule_ids]')
    h.sub("Ship from the nearest warehouse: ZIP codes 90000 to 96199 ship from the West Coast warehouse.")
    wr = 'div[name=warehouse_rule_ids]'
    h.click(page.locator(wr + ' a:has-text("Add a line")').first, after=900)
    h.click(page.locator(wr + ' .o_selected_row td[name=zip_from] input'), after=150); h.type('90000')
    h.click(page.locator(wr + ' .o_selected_row td[name=zip_to] input'), after=150); h.type('96199')
    h.click(page.locator(wr + ' .o_selected_row td[name=warehouse_id] input'), after=200); h.type('West')
    page.wait_for_timeout(1200)
    h.click(page.locator('.o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option) a').first, after=800)
    h.box(wr, '90000–96199 → West Coast WH', 'above')
    h.finish_voice(); h.clear()
    to(page, 'div[name=shop_completed_validates]')
    h.sub("Some shops ship outside Odoo: an order marked Completed on the shop then validates its delivery in Odoo, with the tracking number.")
    h.click(page.locator('div[name=shop_completed_validates] input'), after=600)
    h.box('div[name=tracking_meta_key]', 'Shipment-tracking plugin key', 'right')
    h.box('div[name=shop_completed_validates]', 'On', 'right')
    save(page, h)
    h.finish_voice(); h.clear()

    # ── 3. an order, then an upsell and a new address ──────────────────
    ref = new_order('Nora', 'Quinn', 'Berkeley', '94704')
    so = odoo_so(ref)
    open_so(page, so)
    h.sub("A customer in Berkeley orders a mug. Odoo has it, shipping from the West Coast warehouse because of the ZIP code.")
    oi = page.locator('a[name=other_information]')
    h.click(oi.first, after=1200)
    to(page, 'div[name=warehouse_id]')
    h.box('div[name=warehouse_id]', 'West Coast WH (ZIP 94704)', 'right')
    h.finish_voice(); h.clear()
    h.click(page.locator('a[name=order_lines]').first, after=800)
    wp_eval('''$o=wc_get_order(%s); $o->add_product(wc_get_product(wc_get_product_id_by_sku("TOTE-001")),2);
$s=$o->get_address("shipping"); $s["address_1"]="48 Oak Street"; $s["city"]="Oakland"; $s["postcode"]="94607"; $o->set_address($s,"shipping");
$o->calculate_totals(); $o->save();''' % ref)
    wp_login(page, h)
    wp_admin(page, 'admin.php?page=wc-orders&action=edit&id=%s' % ref, '#order_line_items, .woocommerce_order_items')
    h.sub("After checkout she takes a post-purchase offer — two tote bags — and asks to ship to her office in Oakland.")
    h.box('#order_line_items', 'Upsell: 2 tote bags', 'above')
    h.box('.order_data_column:nth-child(3) .address', 'New shipping address', 'left')
    h.finish_voice(); h.clear()
    wait_until(lambda: sql("select count(*) from sale_order_line where order_id=%s and ecommerce_line_id is not null" % so) == '2', timeout=240)
    open_so(page, so)
    h.sub("Odoo followed: the tote bags are on the order, the delivery address is Oakland, and the chatter says what changed.")
    h.box('div[name=order_line]', '+ 2 tote bags', 'above')
    h.box('div[name=partner_shipping_id]', '48 Oak Street, Oakland', 'right')
    h.box('.o-mail-Message:has-text("Items changed on the shop")', 'What changed', 'left')
    h.finish_voice(); h.clear()

    # ── 4. tracking + completed on the shop ────────────────────────────
    wp_admin(page, 'admin.php?page=wc-orders&action=edit&id=%s' % ref, '#order_status')
    h.sub("The parcel ships with UPS. On the shop the clerk enters the tracking number and marks the order Completed.")
    h.click(page.locator('input[name=dbsl_tracking_provider]'), after=150); h.type('UPS')
    h.click(page.locator('input[name=dbsl_tracking_number]'), after=150); h.type('1Z999AA10123456784')
    h.box('#dbsl-tracking', 'Shipment tracking', 'left')
    page.evaluate("jQuery('#order_status').val('wc-completed').trigger('change')")
    page.wait_for_timeout(800)
    h.box('#select2-order_status-container, #order_status', 'Completed', 'right')
    h.click(page.locator('button.save_order').first, after=3000)
    h.finish_voice(); h.clear()
    wait_until(lambda: sql("select state from stock_picking where sale_id=%s and state<>'cancel' order by id desc limit 1" % so) == 'done', timeout=240)
    open_so(page, so)
    h.sub("In Odoo: the tracking number is on the order, and the delivery was validated by itself.")
    h.click(page.locator('a[name=other_information]').first, after=1000)
    h.box('div[name=ecommerce_tracking_ref]', '1Z999AA10123456784', 'right')
    h.box('button[name=action_view_delivery]', 'Delivery done', 'below')
    h.finish_voice(); h.clear()

    # ── 5. shipped without tracking ────────────────────────────────────
    odoo(page, '/odoo/action-sale.action_orders', '.o_list_view')
    h.sub("And a filter finds shop orders that shipped without a tracking number, so none slips through.")
    h.click(page.locator('.o_searchview_dropdown_toggler').first, after=1000)
    page.wait_for_selector('.o_filter_menu')
    h.click(page.locator('.o_filter_menu .o-dropdown-item:has-text("Shipped Without Tracking")').first, after=1500)
    page.wait_for_selector('.o_facet_value:has-text("Shipped Without Tracking")', timeout=15000)
    page.mouse.click(700, 760); page.wait_for_timeout(1200)     # close the menu, keep the filter
    h.box('.o_searchview', 'Shipped Without Tracking', 'below')
    h.finish_voice(); h.clear()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
