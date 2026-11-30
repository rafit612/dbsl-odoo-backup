"""Part 9 — orders, complete: taxes and tax groups, payment gateways and
shipping methods loaded from the shop, metadata on the order, an order with
every detail, Mark as Shipped (shop → Completed + tracking) and Cancel from
Odoo. Start from snapshot before9."""
import re
from live_common import *  # noqa: F401,F403

RAW = os.path.join(HERE, 'raw_part9')
OUT = os.path.join(OUT_DIR, '9_Orders_complete_shipping_cancel_taxes.mp4')
ROW = '.o_data_row'
SHOP_FORM = '/odoo/action-dotbd_wordpress_connector.action_ecommerce_backend/1'


def to(page, selector):
    page.locator(selector).first.scroll_into_view_if_needed()
    page.wait_for_timeout(500)


def save(page, h):
    h.click(page.locator('.o_form_button_save').first, after=2000)


with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)

    # ── 1. taxes ────────────────────────────────────────────────────────
    odoo(page, SHOP_FORM, '.o_form_view')
    to(page, 'button[name=action_load_shop_taxes]')
    h.sub("Taxes first. The shop charges sales tax. Load Shop Taxes reads its tax rates.")
    h.click(page.locator('button[name=action_load_shop_taxes]'), after=3500)
    resub(page); to(page, 'div[name=tax_map_ids]')
    h.box('div[name=tax_map_ids]', 'Each shop rate → an Odoo tax', 'above')
    h.finish_voice(); h.clear()
    h.sub("Each rate is matched to an Odoo tax, created when missing, in a tax group named after the shop's tax class.")
    h.box(f'div[name=tax_map_ids] {ROW}:has-text("Reduced")', 'Tax group: WooCommerce: Reduced rate', 'below')
    h.finish_voice(); h.clear()

    # ── 2. payment gateways ─────────────────────────────────────────────
    to(page, 'button[name=action_load_payment_gateways]')
    h.sub("Payment gateways: Load Payment Gateways adds the shop's bank transfer, which was not mapped yet.")
    h.click(page.locator('button[name=action_load_payment_gateways]'), after=3500)
    resub(page); to(page, 'div[name=payment_map_ids]')
    h.box(f'div[name=payment_map_ids] {ROW}:has-text("bacs")', 'New: bank transfer', 'below')
    h.finish_voice(); h.clear()

    # ── 3. shipping methods ─────────────────────────────────────────────
    to(page, 'button[name=action_load_shipping_methods]')
    h.sub("Shipping methods: Load Shipping Methods reads every shipping zone, and I pick the Odoo carrier for each.")
    h.click(page.locator('button[name=action_load_shipping_methods]'), after=3500)
    resub(page); to(page, 'div[name=shipping_map_ids]')
    for i in range(page.locator(f'div[name=shipping_map_ids] {ROW}').count()):
        cell = page.locator(f'div[name=shipping_map_ids] {ROW}').nth(i).locator('td[name=carrier_id]')
        h.click(cell, after=600)
        h.click(page.locator(f'div[name=shipping_map_ids] .o_selected_row td[name=carrier_id] input'), after=200)
        h.type('Standard'); page.wait_for_timeout(1200)
        h.click(page.locator('.o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option) a').first, after=700)
    h.box('div[name=shipping_map_ids]', 'Shop method → Odoo carrier', 'above')
    h.finish_voice(); h.clear()

    # ── 4. metadata ─────────────────────────────────────────────────────
    to(page, 'div[name=meta_map_ids]')
    h.sub("Metadata: the shop's checkout has a gift message, kept by a plugin in the order's meta. I map that key to an Odoo field.")
    mm = 'div[name=meta_map_ids]'
    h.click(page.locator(mm + ' a:has-text("Add a line")').first, after=900)
    h.click(page.locator(mm + ' .o_selected_row td[name=applies_to] .o_select_menu').first, after=700)
    h.click(page.locator('.o_select_menu_item:has-text("Order")').first, after=700)
    h.click(page.locator(mm + ' .o_selected_row td[name=meta_key] input'), after=150); h.type('_gift_message')
    h.click(page.locator(mm + ' .o_selected_row td[name=field_id] input'), after=200); h.type('Terms and')
    page.wait_for_timeout(1300)
    h.click(page.locator('.o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option) a').first, after=800)
    h.box(mm, 'Order meta _gift_message → Terms and Conditions', 'above')
    save(page, h)
    h.finish_voice(); h.clear()

    # ── 5. an order with every detail ───────────────────────────────────
    add_to_cart(page, h, 'ceramic-coffee-mug', 2)
    shop(page, '/checkout/', '#billing_first_name')
    h.sub("A customer orders two mugs, ships them to a different address, adds a gift message and a note, and pays cash on delivery.")
    fill_slow(page, h, '#billing_first_name', 'Lena')
    fill_slow(page, h, '#billing_last_name', 'Park')
    page.fill('#billing_address_1', '1 Bill Road'); page.fill('#billing_city', 'Oakland')
    page.select_option('#billing_state', 'CA'); page.fill('#billing_postcode', '94601')
    fill_slow(page, h, '#billing_email', 'lena.park@example.com')
    h.click(page.locator('#ship-to-different-address-checkbox'), after=900)
    page.fill('#shipping_first_name', 'Mia'); page.fill('#shipping_last_name', 'Park')
    fill_slow(page, h, '#shipping_address_1', '7 Gift Lane')
    page.fill('#shipping_city', 'Berkeley'); page.select_option('#shipping_state', 'CA'); page.fill('#shipping_postcode', '94704')
    fill_slow(page, h, '#gift_message', 'Happy birthday Mia!')
    fill_slow(page, h, '#order_comments', 'Leave at the door, please.')
    page.wait_for_timeout(1500)
    page.locator('#payment').scroll_into_view_if_needed()
    h.click(page.locator('label[for=payment_method_cod]'), after=600)
    h.box('#order_review table.shop_table', 'Shipping + tax', 'above')
    h.finish_voice(); h.clear()
    h.click(page.locator('#place_order'), after=500)
    page.wait_for_url('**/order-received/**', timeout=90000, wait_until='domcontentloaded')
    page.wait_for_timeout(1500); resub(page)
    ref = re.search(r'order-received/(\d+)', page.url).group(1)

    so, _secs = wait_until(lambda: sql("select id from sale_order where client_order_ref='%s' and ecommerce_backend_id=1" % ref), timeout=120)
    page.goto('%s/odoo/action-sale.action_orders/%s' % (ODOO, so)); page.wait_for_selector('.o_form_view')
    page.wait_for_timeout(1500); resub(page)
    h.sub("In Odoo: the delivery address is its own contact, the payment method and the customer's note are there, and the shop status.")
    h.box('div[name=partner_shipping_id]', '7 Gift Lane, Berkeley', 'right')
    page.wait_for_timeout(1500)
    h.click(page.locator('a[name=other_information]'), after=1200)
    h.box('div[name=ecommerce_payment_method]', 'Cash on delivery', 'right')
    h.box('div[name=ecommerce_customer_note]', "Customer's note", 'right')
    h.box('div[name=ecommerce_shop_status]', 'processing', 'right')
    h.finish_voice(); h.clear()
    h.click(page.locator('a[name=order_lines]'), after=1200)
    to(page, 'div[name=order_line]')
    h.sub("The lines carry the mapped sales tax, shipping is a Standard Delivery line, and the gift message came through the metadata mapping.")
    h.box('div[name=order_line]', 'Tax + Standard Delivery', 'above')
    h.box('div[name=note]', 'Gift message (metadata)', 'above')
    h.finish_voice(); h.clear()

    # ── 6. Mark as Shipped ──────────────────────────────────────────────
    h.click(page.locator('button[name=action_view_delivery]'), after=2500)
    page.wait_for_selector('.o_form_view'); resub(page)
    h.sub("The warehouse ships it. I enter the tracking number and validate.")
    h.click(page.locator('a[name=extra]'), after=900)
    h.click(page.locator('div[name=carrier_tracking_ref] input'), after=150); h.type('TRK-1001')
    h.box('div[name=carrier_id]', 'Standard Delivery', 'right')
    h.box('div[name=carrier_tracking_ref]', 'Tracking number', 'right')
    h.click(page.locator('button[name=button_validate]').first, after=3500)
    h.finish_voice(); h.clear()
    wait_until(lambda: wp_eval('echo wc_get_order(%s)->get_status();' % ref) == 'completed', timeout=120)
    wp_login(page, h)
    wp_admin(page, 'admin.php?page=wc-orders&action=edit&id=%s' % ref, '#order_status, .order_data_column')
    h.sub("On the shop the order is Completed by itself, and the customer got a note: shipped, carrier, tracking number.")
    h.box('#select2-order_status-container, #order_status', 'Completed', 'right')
    h.box('ul.order_notes li.customer-note', 'Note to the customer', 'left')
    h.finish_voice(); h.clear()

    # ── 7. Cancel from Odoo ─────────────────────────────────────────────
    cancel_so = sql("select id from sale_order where ecommerce_backend_id=1 and state='sale' and id<>%s "
                    "and coalesce(ecommerce_shop_status, 'processing')='processing' order by id desc limit 1" % so)
    cancel_ref = sql("select client_order_ref from sale_order where id=%s" % cancel_so)
    page.goto('%s/odoo/action-sale.action_orders/%s' % (ODOO, cancel_so)); page.wait_for_selector('.o_form_view')
    page.wait_for_timeout(1500); resub(page)
    h.sub("Another order is cancelled in Odoo: the customer called. I press Cancel.")
    h.click(page.locator('button[name=action_cancel]').first, after=2000)
    confirm = page.locator('.modal button[name=action_cancel], .modal-footer .btn-primary')
    if confirm.count():
        h.click(confirm.first, after=2500)
    h.box('.o_statusbar_status', 'Cancelled in Odoo', 'below')
    h.finish_voice(); h.clear()
    wait_until(lambda: wp_eval('echo wc_get_order(%s)->get_status();' % cancel_ref) == 'cancelled', timeout=120)
    wp_admin(page, 'admin.php?page=wc-orders', '.wp-list-table, .wc-orders-list-table')
    h.sub("On the shop that order is Cancelled too. The cancel works both ways, without looping.")
    h.box('tr:has-text("#%s")' % cancel_ref, 'Cancelled', 'below')
    h.finish_voice(); h.clear()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
