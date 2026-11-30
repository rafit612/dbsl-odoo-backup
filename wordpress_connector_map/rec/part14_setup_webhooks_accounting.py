"""Part 14 — Run Automatic Setup, pausing a webhook, fiscal position and
profit by shop (analytic account), and Sales by Shop. Seed: odoo_seed_part13.py."""
import json
import secrets
from live_common import *  # noqa: F401,F403
from rpc_helpers import kw

RAW = os.path.join(HERE, 'raw_part14')
OUT = os.path.join(OUT_DIR, '14_Automatic_setup_webhooks_profit_by_shop.mp4')
SHOP1 = '/odoo/action-dotbd_wordpress_connector.action_ecommerce_backend/1'
SHOP2 = '/odoo/action-dotbd_wordpress_connector.action_ecommerce_backend/3'
CTX = {'allowed_company_ids': [1, 2]}


def to(page, selector):
    page.locator(selector).first.scroll_into_view_if_needed()
    page.wait_for_timeout(500)


def save(page, h):
    h.click(page.locator('.o_form_button_save').first, after=2000)


# Shop 2 as if just connected: nothing loaded yet.
for model in ('dotbd.ecommerce.tax.map', 'dotbd.ecommerce.payment.map', 'dotbd.ecommerce.shipping.map'):
    kw(model, 'unlink', [kw(model, 'search', [[('backend_id', '=', 3)]], context=CTX)], context=CTX)
kw('dotbd.ecommerce.backend', 'write', [[3], {'state': 'draft'}], context=CTX)

with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    ctx.add_cookies([{'name': 'cids', 'value': '1-2', 'url': ODOO}])
    h = Human(page, voice=True)

    # ── 1. Run Automatic Setup ─────────────────────────────────────────
    odoo(page, SHOP2, '.o_form_view')
    h.sub("Setting up a shop is one button. Green Leaf's shop is connected but nothing is loaded: no shipping methods, no payment gateways.")
    to(page, 'div[name=payment_map_ids]')
    h.box('div[name=payment_map_ids]', 'Empty', 'above')
    h.finish_voice(); h.clear()
    page.evaluate('window.scrollTo(0, 0)'); page.locator('.o_content').first.evaluate('e => e.scrollTo(0, 0)')
    h.sub("Run Automatic Setup: test the connection, load taxes, gateways and shipping methods, register the webhooks, turn on the automatic sync.")
    h.click(page.locator('button[name=action_auto_setup]'), after=500)
    page.wait_for_selector('.o_notification', timeout=120000); page.wait_for_timeout(1500)
    h.box('.o_notification', 'Every step ✔', 'left')
    h.finish_voice(); h.clear()
    page.wait_for_selector('.o_form_view'); page.wait_for_timeout(1500)
    to(page, 'div[name=payment_map_ids]')
    h.sub("Everything is filled in, ready to map: the shop's payment gateways and shipping methods.")
    h.box('div[name=payment_map_ids]', 'Gateways loaded', 'above')
    h.finish_voice(); h.clear()

    # ── 2. pause a webhook ─────────────────────────────────────────────
    odoo(page, '/odoo/action-dotbd_wordpress_connector.action_ecommerce_webhook', '.o_list_view')
    row = '.o_data_row:has-text("DBSL Demo Store"):has-text("product.updated")'
    h.sub("Each webhook can be paused on its own, say while the catalogue is being reworked on the shop. Pause product.updated.")
    h.click(page.locator(row + ' button[name=action_pause]').first, after=2000)
    h.box(row, 'Paused', 'below')
    h.finish_voice(); h.clear()
    wp_login(page, h)
    wp_admin(page, 'admin.php?page=wc-settings&tab=advanced&section=webhooks', '.wp-list-table')
    h.sub("WooCommerce shows it paused — its settings are kept, nothing to register again.")
    h.box('tr:has-text("product.updated")', 'Paused on the shop', 'below')
    h.finish_voice(); h.clear()
    odoo(page, '/odoo/action-dotbd_wordpress_connector.action_ecommerce_webhook', '.o_list_view')
    h.sub("Activate brings it back.")
    h.click(page.locator(row + ' button[name=action_activate]').first, after=2000)
    h.box(row, 'Active again', 'below')
    h.finish_voice(); h.clear()

    # ── 3. fiscal position, profit by shop ─────────────────────────────
    odoo(page, SHOP1, '.o_form_view')
    to(page, 'div[name=fiscal_position_mode]')
    h.sub("Accounting. The shop's taxes can go through a fiscal position. And every order line carries the shop's analytic account.")
    h.box('div[name=fiscal_position_mode]', 'Fiscal position', 'right')
    h.click(page.locator('div[name=analytic_account_id] input'), after=200); h.type('DBSL')
    page.wait_for_timeout(1200)
    h.click(page.locator('.o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option) a').first, after=800)
    h.box('div[name=analytic_account_id]', 'Profit by shop', 'right')
    save(page, h)
    h.finish_voice(); h.clear()
    billing = {'first_name': 'Paid', 'last_name': 'Online', 'email': 'paid.%s@example.com' % secrets.token_hex(2),
               'country': 'US', 'state': 'CA', 'city': 'Oakland', 'address_1': '1 Main St', 'postcode': '94601'}
    ref = wp_eval('''$o=wc_create_order(); $o->add_product(wc_get_product(wc_get_product_id_by_sku("BOT-001")),3);
$o->set_address(json_decode('%s', true),"billing"); $o->set_payment_method("dbsl_online"); $o->set_payment_method_title("Online payment");
$o->set_transaction_id("TX-%s"); $o->calculate_totals(); $o->save(); $o->payment_complete(); echo $o->get_id();''' % (json.dumps(billing), secrets.token_hex(3))).splitlines()[-1]
    wait_until(lambda: sql("select count(*) from account_move m join sale_order s on s.name=m.invoice_origin "
                           "where s.client_order_ref='%s' and m.state='posted'" % ref) == '1', timeout=240)
    h.sub("A paid online order comes in: invoiced and paid by itself. Profit by Shop shows its revenue under the shop's account.")
    to(page, 'button[name=action_view_shop_profit]')
    h.click(page.locator('button[name=action_view_shop_profit]'), after=2500)
    page.wait_for_selector('.o_pivot, .o_list_view', timeout=30000); page.wait_for_timeout(1500)
    h.box('.o_pivot, .o_list_view', 'Revenue by account, by month', 'above')
    h.finish_voice(); h.clear()

    # ── 4. sales by shop ───────────────────────────────────────────────
    odoo(page, '/odoo/action-dotbd_wordpress_connector.action_ecommerce_sale_report', '.o_pivot')
    h.sub("And Reporting, Sales by Shop: both shops side by side, month by month.")
    h.box('.o_pivot', 'Sales by shop', 'above')
    h.finish_voice(); h.clear()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
