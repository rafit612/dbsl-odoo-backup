"""Part 10 — customers: matching rules, companies as company contacts, the
VAT / tax ID from a checkout field, a separate delivery address, and a
wholesale role that gets its own pricelist. Start from snapshot before10."""
import re
from live_common import *  # noqa: F401,F403

RAW = os.path.join(HERE, 'raw_part10')
OUT = os.path.join(OUT_DIR, '10_Customers_companies_VAT_roles.mp4')
SHOP_FORM = '/odoo/action-dotbd_wordpress_connector.action_ecommerce_backend/1'


def to(page, selector):
    page.locator(selector).first.scroll_into_view_if_needed()
    page.wait_for_timeout(500)


def pick(page, h, field, label):
    """A selection field: a <select> in forms, a select menu in lists."""
    sel = page.locator('div[name=%s] select' % field)
    if sel.count():
        h.click(sel.first, after=300)
        sel.first.select_option(label=label)
        page.wait_for_timeout(600)
    else:
        h.click(page.locator('div[name=%s] .o_select_menu, div[name=%s] input' % (field, field)).first, after=600)
        h.click(page.locator('.o_select_menu_item:has-text("%s"), .dropdown-item:has-text("%s")' % (label, label)).first, after=600)


with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)

    # ── 1. the shop's customer settings ────────────────────────────────
    odoo(page, SHOP_FORM, '.o_form_view')
    to(page, 'div[name=customer_match]')
    h.sub("Customers. First, how a shop customer is matched to a contact Odoo already has: by email, then phone, then name and city.")
    pick(page, h, 'customer_match', 'Email, then phone, then name and city')
    h.box('div[name=customer_match]', 'No duplicate contacts', 'right')
    h.finish_voice(); h.clear()
    h.sub("A buyer who gives a company name becomes a person under a company contact. And the VAT or tax ID comes from the checkout field's meta key.")
    h.box('div[name=customer_company_contacts]', 'Company + person', 'right')
    h.click(page.locator('div[name=vat_meta_key] input'), after=200); h.type('_billing_vat')
    h.box('div[name=vat_meta_key]', 'Tax ID from the shop', 'right')
    h.finish_voice(); h.clear()
    to(page, 'div[name=role_pricelist_ids]')
    h.sub("WordPress user roles get their own pricelist: wholesale customers buy at the Wholesale prices.")
    rp = 'div[name=role_pricelist_ids]'
    h.click(page.locator(rp + ' a:has-text("Add a line")').first, after=900)
    h.click(page.locator(rp + ' .o_selected_row td[name=role] input'), after=150); h.type('wholesale_customer')
    h.click(page.locator(rp + ' .o_selected_row td[name=pricelist_id] input'), after=200); h.type('Wholesale')
    page.wait_for_timeout(1200)
    h.click(page.locator('.o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option) a').first, after=800)
    h.box(rp, 'wholesale_customer → Wholesale', 'above')
    h.click(page.locator('.o_form_button_save').first, after=2000)
    h.finish_voice(); h.clear()

    # ── 2. a company buys on the shop ──────────────────────────────────
    add_to_cart(page, h, 'ceramic-coffee-mug', 3)
    shop(page, '/checkout/', '#billing_first_name')
    h.sub("A buyer from a company checks out: company name, tax ID, and a different delivery address.")
    fill_slow(page, h, '#billing_first_name', 'Maya')
    fill_slow(page, h, '#billing_last_name', 'Lee')
    fill_slow(page, h, '#billing_company', 'Bay Traders Inc')
    fill_slow(page, h, '#billing_vat', 'US-EIN 12-3456789')
    page.fill('#billing_address_1', '200 Market St'); page.fill('#billing_city', 'San Francisco')
    page.select_option('#billing_state', 'CA'); page.fill('#billing_postcode', '94105')
    fill_slow(page, h, '#billing_email', 'maya@baytraders.example')
    h.box('#billing_company_field, #billing_vat_field', 'Company + tax ID', 'right')
    h.click(page.locator('#ship-to-different-address-checkbox'), after=900)
    page.fill('#shipping_first_name', 'Maya'); page.fill('#shipping_last_name', 'Lee')
    fill_slow(page, h, '#shipping_address_1', '12 Dock Road')
    page.fill('#shipping_city', 'Oakland'); page.select_option('#shipping_state', 'CA'); page.fill('#shipping_postcode', '94607')
    h.finish_voice(); h.clear()
    page.locator('#payment').scroll_into_view_if_needed()
    h.click(page.locator('label[for=payment_method_cod]'), after=600)
    h.click(page.locator('#place_order'), after=500)
    page.wait_for_url('**/order-received/**', timeout=90000, wait_until='domcontentloaded')
    page.wait_for_timeout(1500); resub(page)
    ref = re.search(r'order-received/(\d+)', page.url).group(1)

    # ── 3. in Odoo ─────────────────────────────────────────────────────
    so, _s = wait_until(lambda: sql("select id from sale_order where client_order_ref='%s' and ecommerce_backend_id=1" % ref), timeout=180)
    page.goto('%s/odoo/action-sale.action_orders/%s' % (ODOO, so)); page.wait_for_selector('.o_form_view')
    page.wait_for_timeout(1500); resub(page)
    h.sub("In Odoo the customer is Maya Lee, under the company Bay Traders. Invoices go to the company, and the goods to the dock address.")
    h.box('div[name=partner_id]', 'Bay Traders Inc, Maya Lee', 'right')
    h.box('div[name=partner_shipping_id]', 'Delivery address', 'right')
    h.finish_voice(); h.clear()
    company = sql("select commercial_partner_id from res_partner where id=(select partner_id from sale_order where id=%s)" % so)
    page.goto('%s/odoo/action-contacts.action_contacts/%s' % (ODOO, company)); page.wait_for_selector('.o_form_view')
    page.wait_for_timeout(1500); resub(page)
    h.sub("The company contact got the tax ID from the checkout, with Maya and the delivery address under it.")
    h.box('div[name=vat]', 'Tax ID from the shop', 'right')
    to(page, '.o_notebook')
    h.box('div[name=child_ids]', 'Person + delivery address', 'above')
    h.finish_voice(); h.clear()

    # ── 4. a wholesale customer ────────────────────────────────────────
    uid = wp_eval('''$id=wc_create_new_customer("orders@freshcafe.example","freshcafe","Pass#12345");
update_user_meta($id,"first_name","Fresh"); update_user_meta($id,"last_name","Cafe"); update_user_meta($id,"billing_city","Fresno");
update_user_meta($id,"billing_state","CA"); update_user_meta($id,"billing_country","US"); echo $id;''').splitlines()[-1]
    wp_login(page, h)
    wp_admin(page, 'user-edit.php?user_id=%s' % uid, '#role')
    h.sub("A café opened an account on the shop. The shop owner makes it a wholesale customer.")
    page.locator('#role').scroll_into_view_if_needed(); page.wait_for_timeout(500)
    h.click(page.locator('#role'), after=300)
    page.select_option('#role', 'wholesale_customer'); page.wait_for_timeout(700)
    h.box('#role', 'Wholesale customer', 'right')
    h.click(page.locator('#submit'), after=2500)
    h.finish_voice(); h.clear()
    pid, _s = wait_until(lambda: sql("select p.id from res_partner p join dotbd_ecommerce_binding b on b.res_id=p.id and b.model_name='res.partner' "
                                     "where b.backend_id=1 and b.external_id='%s' and p.ecommerce_role='wholesale_customer'" % uid), timeout=180)
    page.goto('%s/odoo/action-contacts.action_contacts/%s' % (ODOO, pid)); page.wait_for_selector('.o_form_view')
    page.wait_for_timeout(1500); resub(page)
    h.sub("In Odoo the café has the wholesale role, and the Wholesale pricelist for its orders.")
    h.box('div[name=ecommerce_role]', 'wholesale_customer', 'right')
    tab = page.locator('a[name=sales_purchases]')
    if tab.count():
        h.click(tab.first, after=1200)
        h.box('div[name=property_product_pricelist]', 'Wholesale pricelist', 'right')
    h.finish_voice(); h.clear()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
