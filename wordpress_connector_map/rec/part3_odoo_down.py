"""Part 3 — Odoo goes down, the shop keeps selling, nothing is lost.

Odoo is really stopped (its server process is killed). Two customers order
on the shop meanwhile — one cash on delivery, one paid online. WooCommerce's
webhook to Odoo fails (it does not retry). Odoo is started again; its
safety-net sync (every 2 minutes, `modified_after` since the last run)
fetches both orders, and the paid one is invoiced and paid as usual.
Runs after part 2 (snapshot after2).
"""
import re, subprocess, time
from live_common import *  # noqa: F401,F403

RAW = os.path.join(HERE, 'raw_part3')
OUT = os.path.join(OUT_DIR, '3_Odoo_down_no_order_lost.mp4')
ROW = '.o_data_row'


def odoo_down():
    subprocess.run([os.path.join(HERE, 'odoo-down.sh')], capture_output=True)
    wait_until(lambda: subprocess.run(['curl', '-s', '-o', '/dev/null', '-w', '%{http_code}', ODOO + '/web/login'],
                                      capture_output=True, text=True).stdout == '000', timeout=30, every=1)


def odoo_up():
    subprocess.Popen([os.path.join(HERE, 'odoo-up.sh')], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    wait_until(lambda: subprocess.run(['curl', '-s', '-o', '/dev/null', '-w', '%{http_code}', ODOO + '/web/login'],
                                      capture_output=True, text=True).stdout == '200', timeout=60, every=1)


def guest_checkout(page, h, first, last, email, method):
    shop(page, '/checkout/', '#billing_first_name')
    fill_slow(page, h, '#billing_first_name', first)
    fill_slow(page, h, '#billing_last_name', last)
    page.fill('#billing_address_1', '9 Hill Street')
    page.fill('#billing_city', 'Denver')
    page.select_option('#billing_state', 'CO')
    page.fill('#billing_postcode', '80202')
    fill_slow(page, h, '#billing_email', email)
    page.wait_for_timeout(1500)
    page.locator('#payment').scroll_into_view_if_needed()
    h.click(page.locator('label[for=payment_method_%s]' % method), after=600)
    h.click(page.locator('#place_order'), after=500)
    page.wait_for_url('**/order-received/**', timeout=90000, wait_until='domcontentloaded')
    page.wait_for_timeout(1500)
    resub(page)
    return re.search(r'order-received/(\d+)', page.url).group(1)


with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)

    odoo(page, '/odoo/action-sale.action_orders', '.o_list_view')
    h.sub("Last test: what happens when Odoo is down? I stop the Odoo server now, for real.")
    h.box('.o_list_view', 'Orders in Odoo before', 'above')
    h.finish_voice(); h.clear()
    odoo_down()
    try:
        page.reload(timeout=15000)
    except Exception:  # noqa: BLE001 - the browser's own error page is the point here
        pass
    page.wait_for_timeout(2500)

    # ── orders while Odoo is down ───────────────────────────────────────
    shop(page, '/shop/', 'body')
    h.sub("Odoo is unreachable. But the shop is separate: customers keep buying.")
    h.finish_voice()
    h.sub("Karim orders two mugs and a red T-shirt, size L, cash on delivery.")
    add_to_cart(page, h, 'ceramic-coffee-mug', 2)
    add_to_cart(page, h, 'cotton-t-shirt', 1, {'color': 'Red', 'size': 'L'})
    h.finish_voice()
    karim = guest_checkout(page, h, 'Karim', 'Hassan', 'karim@example.com', 'cod')
    h.sub("Order placed. The customer sees no error at all.")
    h.box('text=Order #:', 'Shop order %s' % karim, 'below')
    h.finish_voice(); h.clear()
    h.sub("Sara buys the bamboo bottle and pays online.")
    add_to_cart(page, h, 'bamboo-water-bottle', 1)
    h.finish_voice()
    sara = guest_checkout(page, h, 'Sara', 'Khan', 'sara@example.com', 'dbsl_online')
    h.sub("Paid. Two orders while Odoo was down. The shop tried to tell Odoo, and could not.")
    h.box('text=Order #:', 'Shop order %s, paid' % sara, 'below')
    h.finish_voice(); h.clear()
    wait_until(lambda: wp_eval('global $wpdb; echo $wpdb->get_var("select sum(failure_count) from {$wpdb->prefix}wc_webhooks");') not in ('', '0'),
               timeout=60)

    # ── Odoo comes back ─────────────────────────────────────────────────
    h.sub("Now I start Odoo again, and I don't press any button.")
    h.finish_voice()
    odoo_up()
    t_up = time.time()
    odoo(page, '/odoo/action-sale.action_orders', '.o_list_view')
    h.sub("Odoo is back. The two orders are not here yet.")
    h.finish_voice()
    secs = reload_until(page, lambda: odoo_order(karim) and odoo_order(sara), '.o_list_view', timeout=240)
    secs = time.time() - t_up
    h.sub("About %d seconds later, both orders are in Odoo. Nothing was lost." % round(secs))
    h.box(f'{ROW}:has-text("Karim Hassan")', 'Karim, cash on delivery', 'below')
    h.box(f'{ROW}:has-text("Sara Khan")', 'Sara, paid online', 'below')
    h.to(page.locator(f'{ROW}:has-text("Sara Khan")').first)
    h.finish_voice(); h.clear()

    odoo(page, '/odoo/action-dotbd_wordpress_connector.action_ecommerce_log', '.o_list_view')
    h.sub("Odoo's safety net did it: every two minutes it asks the shop for anything changed since the last time.")
    h.box(f'{ROW}:has(td[name=operation]:has-text("Order")):has(td[name=created_count]:text-is("2"))',
          'Catch-up sync: 2 orders created', 'below')
    h.finish_voice(); h.clear()

    wait_until(lambda: sql("select 1 from sale_order where client_order_ref='%s' and invoice_status='invoiced'" % sara))
    odoo(page, '/odoo/action-sale.action_orders', '.o_list_view')
    h.click(page.locator(f'{ROW}:has-text("Sara Khan") td[name=name]').first, after=2500)
    page.wait_for_selector('.o_form_view')
    h.sub("And the paid order went through the full flow: confirmed, invoiced, paid, delivery ready.")
    h.box('.o_statusbar_status', 'Confirmed', 'below')
    h.box('button[name=action_view_invoice]', 'Invoiced + paid', 'below')
    h.box('button[name=action_view_delivery]', 'Delivery', 'below')
    h.finish_voice(); h.clear()
    h.sub("Webhooks bring orders in seconds. If Odoo is ever down, the sync catches up when it is back. The shop never stops.")
    h.finish_voice()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

print('karim', karim, 'sara', sara)
finish(RAW, events, OUT)
