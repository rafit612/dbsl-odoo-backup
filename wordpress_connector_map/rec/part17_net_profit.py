"""Part 17 — Net profit by shop: costs per order (the online gateway's fee,
the courier) posted on the shop's analytic account when a paid order comes
in, a shop expense (advertising) as a vendor bill, and the Net Profit by
Shop report. Seed: odoo_seed_part17.py."""
import re
from live_common import *  # noqa: F401,F403
from rpc_helpers import kw

RAW = os.path.join(HERE, 'raw_part17')
OUT = os.path.join(OUT_DIR, '17_Net_profit_by_shop.mp4')
SHOP1 = '/odoo/action-dotbd_wordpress_connector.action_ecommerce_backend/1'


def to(page, selector):
    page.locator(selector).first.scroll_into_view_if_needed()
    page.wait_for_timeout(500)


def pick(page, h, locator, text):
    h.click(locator, after=200)
    h.type(text)
    page.wait_for_timeout(1200)
    h.click(page.locator('.o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option)').first, after=800)


with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)

    # ── 1. costs per order ─────────────────────────────────────────────
    odoo(page, SHOP1, '.o_form_view')
    to(page, 'div[name=cost_rule_ids]')
    h.sub("Net profit by shop. Sales minus cost of goods is not the whole story: each order also costs a gateway fee, a courier, packaging.")
    h.box('div[name=cost_rule_ids]', 'Shop Costs per Order', 'above')
    h.finish_voice(); h.clear()
    h.sub("The courier is already here, 5 dollars an order. Add the online gateway's fee: 2.9 percent plus 30 cents.")
    h.click(page.locator('div[name=cost_rule_ids] .o_field_x2many_list_row_add a').first, after=1200)
    page.wait_for_selector('.modal div[name=name] input')
    row = '.modal '
    h.click(page.locator(row + 'div[name=name] input'), after=150); h.type('Online payment fee')
    h.click(page.locator(row + 'div[name=woo_gateway_id] input'), after=150); h.type('dbsl_online')
    h.click(page.locator(row + 'div[name=percent] input'), after=150)
    page.locator(row + 'div[name=percent] input').fill(''); h.type('2.9')
    h.click(page.locator(row + 'div[name=fixed_amount] input'), after=150)
    page.locator(row + 'div[name=fixed_amount] input').fill(''); h.type('0.30')
    pick(page, h, page.locator(row + 'div[name=account_id] input'), 'Bank Fees')
    h.box('.modal .modal-body', 'Gateway fee', 'right')
    h.finish_voice(); h.clear()
    h.sub("Paid From is left empty: the gateway keeps its fee, so it comes out of the gateway's bank journal. Or the actual fee the shop stored on the order can be used instead.")
    h.box('.modal div[name=counterpart_account_id]', "Empty: the gateway's journal", 'below')
    h.finish_voice(); h.clear()
    h.click(page.locator('.modal .o_form_button_save').first, after=1500)
    h.sub("Saved: the gateway fee and the courier.")
    h.box('div[name=cost_rule_ids]', 'Gateway fee + courier', 'above')
    h.click(page.locator('.o_form_button_save').first, after=2500)
    h.finish_voice(); h.clear()

    # ── 2. a paid order ────────────────────────────────────────────────
    add_to_cart(page, h, 'bamboo-water-bottle', 2)
    shop(page, '/checkout/', '#billing_first_name')
    h.sub("A customer buys two bottles and pays online.")
    fill_slow(page, h, '#billing_first_name', 'Karim')
    fill_slow(page, h, '#billing_last_name', 'Ahmed')
    page.fill('#billing_address_1', '8 Hill Road'); page.fill('#billing_city', 'Oakland')
    page.select_option('#billing_state', 'CA'); page.fill('#billing_postcode', '94601')
    fill_slow(page, h, '#billing_email', 'karim.profit@example.com')
    page.locator('#payment').scroll_into_view_if_needed()
    h.click(page.locator('label[for=payment_method_dbsl_online]'), after=600)
    h.finish_voice(); h.clear()
    h.click(page.locator('#place_order'), after=500)
    page.wait_for_url('**/order-received/**', timeout=90000, wait_until='domcontentloaded')
    page.wait_for_timeout(1200); resub(page)
    ref = re.search(r'order-received/(\d+)', page.url).group(1)
    so, _s = wait_until(lambda: sql("select id from sale_order where client_order_ref='%s' and ecommerce_cost_move_id is not null" % ref), timeout=240)
    odoo(page, '/odoo/action-sale.action_orders/%s' % so, '.o_form_view')
    h.sub("In Odoo: confirmed, invoiced, paid, and its costs posted by themselves.")
    h.box('div[name=ecommerce_cost_move_id]', 'Shop costs entry', 'right')
    h.finish_voice(); h.clear()
    move = sql("select ecommerce_cost_move_id from sale_order where id=%s" % so)
    odoo(page, '/odoo/action-account.action_move_journal_line/%s' % move, '.o_form_view div[name=line_ids]')
    page.wait_for_timeout(1200)
    h.sub("The fee and the courier, each on the shop's analytic account.")
    h.box('div[name=line_ids]', 'On the shop account', 'above')
    h.finish_voice(); h.clear()

    # ── 3. a shop expense ──────────────────────────────────────────────
    odoo(page, SHOP1, '.o_form_view')
    to(page, 'button[name=action_add_shop_expense]')
    h.sub("Costs that are not per order, like advertising: Add Shop Expense.")
    h.click(page.locator('button[name=action_add_shop_expense]'), after=2500)
    page.wait_for_selector('.o_form_view div[name=invoice_line_ids]'); page.wait_for_timeout(1200)
    pick(page, h, page.locator('div[name=partner_id] input').first, 'Meta Ads')
    h.click(page.locator('div[name=invoice_line_ids] .o_data_row td[name=price_unit]').first, after=400)
    page.keyboard.press('Control+A'); h.type('60')
    h.click(page.locator('div[name=invoice_line_ids] .o_data_row td[name=account_id]').first, after=400)
    pick(page, h, page.locator('div[name=invoice_line_ids] .o_selected_row div[name=account_id] input'), 'Advertising')
    h.box('div[name=invoice_line_ids]', 'Already on the shop', 'above')
    h.finish_voice(); h.clear()
    h.sub("A vendor bill already on the shop's analytic account. Confirm it.")
    h.click(page.locator('button[name=action_post]').first, after=2500)
    h.finish_voice(); h.clear()

    # ── 4. the report ──────────────────────────────────────────────────
    odoo(page, SHOP1, '.o_form_view')
    to(page, 'button[name=action_view_net_profit]')
    h.click(page.locator('button[name=action_view_net_profit]'), after=2500)
    page.wait_for_selector('.o_pivot', timeout=30000); page.wait_for_timeout(1500)
    h.sub("Net Profit by Shop: revenue, cost of goods, and the shop costs and expenses, advertising included. The total is what the shop really earned.")
    h.box('.o_pivot', 'Net profit', 'above')
    h.finish_voice(); h.clear()
    odoo(page, '/odoo/action-dotbd_wordpress_account.action_ecommerce_profit_report', '.o_pivot')
    h.sub("And from Reporting, both shops side by side.")
    h.box('.o_pivot', 'Both shops', 'above')
    h.finish_voice(); h.clear()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
