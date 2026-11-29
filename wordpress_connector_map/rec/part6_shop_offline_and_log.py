"""Part 6 — the shop goes offline; Odoo's change waits and is delivered when
it is back. Then the odoo-sync log inside WooCommerce. Runs after part 5."""
import subprocess, time
from live_common import *  # noqa: F401,F403

RAW = os.path.join(HERE, 'raw_part6')
OUT = os.path.join(OUT_DIR, '6_Shop_offline_and_WooCommerce_log.mp4')
WP = '/home/odoo-dbsl/Downloads/odoo/'


def shop_up():
    return subprocess.run(['curl', '-s', '-o', '/dev/null', '-w', '%{http_code}', SHOP + '/'],
                          capture_output=True, text=True).stdout


with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)
    bowl = sql("select id from product_template where name->>'en_US'='Bamboo Bowl' order by id desc limit 1")

    # ── 1. shop offline ─────────────────────────────────────────────────
    page.goto('%s/odoo/action-stock.product_template_action_product/%s' % (ODOO, bowl))
    page.wait_for_selector('.o_form_view'); page.wait_for_timeout(1500)
    h.sub("What if the shop is offline? I stop the WordPress server now, for real.")
    subprocess.run([WP + 'wp-stop.sh'], capture_output=True)
    wait_until(lambda: shop_up() == '000', timeout=30, every=1)
    h.finish_voice()
    h.sub("In Odoo I change the bowl's price to seventeen dollars and save, while the shop is down.")
    box = page.locator('div[name=list_price] input')
    h.click(box, after=150); page.keyboard.press('Control+A'); h.type('17')
    h.click(page.locator('.o_form_button_save'), after=2500)
    h.finish_voice()
    wait_until(lambda: sql("select 1 from dotbd_ecommerce_queue_line where resource='product_export' "
                           "and resource_id='%s' and state='pending' and waits>0" % bowl), timeout=90)
    odoo(page, '/odoo/action-dotbd_ecommerce_connector.action_ecommerce_queue_line', '.o_list_view')
    if page.locator('.o_searchview_facet .o_facet_remove').count():
        h.click(page.locator('.o_searchview_facet .o_facet_remove').first, after=1500)
    row = '.o_data_row:has-text("product.export")'
    h.sub("The change is not lost. It waits in the sync queue: shop unreachable, it will try again by itself.")
    h.box(row, 'Waiting for the shop', 'below')
    h.box(row + ' td[name=next_attempt_at]', 'Next try', 'above')
    h.to(page.locator(row).first)
    h.finish_voice(); h.clear()

    # ── 2. shop back ────────────────────────────────────────────────────
    h.sub("I start WordPress again, and I don't touch Odoo.")
    subprocess.run([WP + 'wp-start.sh'], capture_output=True)
    wait_until(lambda: shop_up() == '200', timeout=60, every=1)
    t0 = time.time()
    h.finish_voice()
    wait_until(lambda: sql("select 1 from dotbd_ecommerce_queue_line where resource='product_export' "
                           "and resource_id='%s' and state='done' and waits>0" % bowl), timeout=360, every=3)
    page.reload(); page.wait_for_selector('.o_list_view'); page.wait_for_timeout(1500); resub(page)
    if page.locator('.o_searchview_facet .o_facet_remove').count():
        page.locator('.o_searchview_facet .o_facet_remove').first.click(); page.wait_for_timeout(1500)
    h.sub("About %d seconds later the queue retried, and the change went through." % max(1, round(time.time() - t0)))
    h.box(row, 'Done', 'below')
    h.finish_voice(); h.clear()
    shop(page, '/product/bamboo-bowl/', '.product')
    h.sub("The shop has the new price.")
    h.box('p.price', '$17 from Odoo', 'right')
    h.finish_voice(); h.clear()

    # ── 3. the log in WooCommerce ───────────────────────────────────────
    wp_login(page, h)
    wp_admin(page, 'admin.php?page=wc-status&tab=logs&source=odoo-sync', '#wpbody')
    link = page.locator('a:has-text("odoo-sync")').first
    if link.count():
        h.click(link, after=2500)
        resub(page)
    h.sub("And everything is written down in WooCommerce itself: the odoo-sync log.")
    h.box('.wc-logs-entry, .log-entry, pre, table.wc-logs-entries, #log-viewer', 'odoo-sync log', 'above')
    h.finish_voice(); h.clear()
    h.sub("Each change Odoo made on the shop, each update the shop sent to Odoo, with OK or failed, and when.")
    page.mouse.wheel(0, 400); page.wait_for_timeout(1500)
    h.finish_voice()
    h.sub("Offline on either side, nothing is lost: it waits, and it catches up by itself.")
    h.finish_voice()
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close()
    browser.close()

finish(RAW, events, OUT)
