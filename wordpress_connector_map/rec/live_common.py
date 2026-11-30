"""Shared bits for the live WooCommerce ⇄ Odoo test recordings (parts 1–3).

Same approach as the client-demo recordings (rec.py cursor/subtitles/boxes,
narrate.py voice, edge-tts voice via narrate_edge), plus small helpers that
check the REAL state of both systems while the camera is rolling: Odoo's
database through psql, WooCommerce through wp-cli. Nothing is faked: a
helper only waits for something to have happened, it never makes it happen.
"""
import os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault('GP_BASE', 'http://localhost:8080')
from rec import *  # noqa: F401,F403,E402
import narrate_edge  # noqa: F401,E402  (edge-tts voice, no key)
import narrate  # noqa: E402

SHOP = 'http://localhost:8090'
ODOO = 'http://localhost:8080'
OUT_DIR = os.path.expanduser('~/Downloads/WooCommerce_Odoo_Live_Test')
PSQL = ['/usr/lib/postgresql/18/bin/psql', '-h', '/tmp', '-p', '5433', '-U', 'odoo', '-d', os.environ.get('ODOO_DB', 'woo_live_test'), '-At', '-c']
WP_BASE = '/home/odoo-dbsl/Downloads/odoo'
WPCLI = ['php', '-d', 'error_reporting=0', WP_BASE + '/wp-data/bin/wp-cli.phar', '--path=' + WP_BASE + '/wordpress']
os.makedirs(OUT_DIR, exist_ok=True)


# ----------------------------------------------------------------- state --
def sql(query):
    return subprocess.run(PSQL + [query], capture_output=True, text=True).stdout.strip()


def wp_eval(php):
    out = subprocess.run(WPCLI + ['eval', php], capture_output=True, text=True).stdout
    return '\n'.join(l for l in out.splitlines() if 'Deprecated' not in l).strip()


def wait_until(check, timeout=180, every=2.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        value = check()
        if value:
            return value, time.time() - t0
        time.sleep(every)
    raise TimeoutError('gave up waiting after %ss' % timeout)


def odoo_order(ref):
    return sql("select id from sale_order where client_order_ref='%s'" % ref)


def woo_stock(sku):
    return wp_eval('$p=wc_get_product(wc_get_product_id_by_sku("%s")); echo $p->get_stock_quantity();' % sku)


# ---------------------------------------------------------------- browser --
# A caption is drawn into the page, so a navigation wipes it while the voice
# keeps talking. Remember the current one and draw it again after each load.
_CURRENT = {'text': ''}
_orig_sub = Human.sub


def _sub(self, text):
    _CURRENT['text'] = text or ''
    return _orig_sub(self, text)


Human.sub = _sub


def resub(page):
    if _CURRENT['text']:
        try:
            page.evaluate("t => window.rc && rc.sub(t)", _CURRENT['text'])
        except Exception:  # noqa: BLE001 - a caption must never break a take
            pass

def start(p, raw_dir):
    shutil.rmtree(raw_dir, ignore_errors=True)
    browser = p.chromium.launch(channel='chrome', headless=True)
    state = logged_in_state(browser, 'admin', 'admin')
    ctx = browser.new_context(viewport=SIZE, storage_state=state, record_video_dir=raw_dir,
                              record_video_size=SIZE)
    ctx.add_init_script(CURSOR_JS)
    page = ctx.new_page()
    return browser, ctx, page


def odoo(page, path, ready='.o_action_manager .o_view_controller'):
    page.goto(ODOO + path)
    page.wait_for_selector(ready, timeout=60000)
    page.wait_for_timeout(1200)
    resub(page)


def shop(page, path, ready='body'):
    page.goto(SHOP + path)
    page.wait_for_selector(ready, timeout=60000)
    page.wait_for_timeout(900)
    resub(page)


def add_to_cart(page, h, slug, qty=1, variant=None, note=None):
    shop(page, '/product/%s/' % slug, 'button.single_add_to_cart_button, .stock')
    if variant:
        for name, value in variant.items():
            sel = page.locator('select[name="attribute_pa_%s"]' % name)
            h.to(sel)
            sel.select_option(label=value)
            page.wait_for_timeout(500)
        page.wait_for_timeout(600)
    if note:
        h.box('.woocommerce-variation-availability .stock, p.stock', note, 'right')
    box = page.locator('input.qty')
    if qty != 1 and box.is_visible():
        h.click(box, after=200)
        page.keyboard.press('Control+A')
        h.type(str(qty))
    h.click(page.locator('button.single_add_to_cart_button'), after=1800)
    resub(page)
    h.clear()


def notice(page):
    loc = page.locator('.wc-block-components-notice-banner, .woocommerce-message, .woocommerce-error').first
    return loc.inner_text(timeout=5000).strip() if loc.count() else ''


def fill_slow(page, h, selector, text):
    """Click, clear (WooCommerce pre-fills a returning guest's details from
    the session), then type like a person."""
    h.click(page.locator(selector), after=150)
    page.keyboard.press('Control+A')
    page.keyboard.press('Delete')
    h.type(text)


def reload_until(page, check, ready, timeout=180):
    """Odoo/shop pages don't push changes to an open list; a person presses
    refresh. Wait for the real change first, then refresh once, on camera."""
    _value, secs = wait_until(check, timeout=timeout)
    page.reload()
    page.wait_for_selector(ready, timeout=60000)
    page.wait_for_timeout(1200)
    resub(page)
    return secs


# ------------------------------------------------------------------ edit --
def finish(raw_dir, events, out, trim=2.0, keep_gap=0.45):
    """Keep the speech at normal speed, shorten the quiet stretches — the
    'Edit' block of video_rejection.py, unchanged in substance."""
    raw = os.path.join(raw_dir, sorted(f for f in os.listdir(raw_dir) if f.endswith('.webm'))[0])
    speech = sorted((at - trim, at - trim + narrate.duration(path), path) for at, path in events)
    total = narrate.duration(raw) - trim
    segments, cursor, mapped, out_t = [], 0.0, [], 0.0
    for s, e, path in speech:
        if s > cursor:
            gap = s - cursor
            speed = max(gap / keep_gap, 1.0) if cursor else max(gap / 0.3, 1.0)
            segments.append((cursor, s, speed))
            out_t += gap / speed
        mapped.append((out_t, path))
        segments.append((s, e, 1.0))
        out_t += e - s
        cursor = e
    if total > cursor:
        segments.append((cursor, min(total, cursor + 0.8), 1.0))
    parts, labels = [], ''
    for i, (a, b, speed) in enumerate(segments):
        parts.append(f'[0:v]trim=start={a + trim:.3f}:end={b + trim:.3f},setpts=(PTS-STARTPTS)/{speed:.4f}[v{i}]')
        labels += f'[v{i}]'
    parts.append(f'{labels}concat=n={len(segments)}:v=1:a=0,fps=30[out]')
    silent = os.path.join(raw_dir, 'silent.mp4')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', raw, '-filter_complex', ';'.join(parts), '-map', '[out]',
                    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '21', '-movflags', '+faststart', silent],
                   check=True)
    narrate.mix(silent, mapped, out, trim=0)
    print('saved', out, '%.0fs' % narrate.duration(out))


# ------------------------------------------------------------- WordPress --
def wp_admin(page, path, ready='#wpbody'):
    page.goto(SHOP + '/wp-admin/' + path.lstrip('/'))
    page.wait_for_selector(ready, timeout=60000)
    page.wait_for_timeout(900)
    resub(page)


def wp_login(page, h):
    page.goto(SHOP + '/wp-login.php')
    page.wait_for_selector('#user_login')
    resub(page)
    fill_slow(page, h, '#user_login', 'admin')
    h.click(page.locator('#user_pass'), after=100)
    h.type('admin')
    h.click(page.locator('#wp-submit'), after=2500)
    page.wait_for_selector('#wpadminbar', timeout=60000)
    resub(page)


def odoo_record(page, model, res_id):
    page.goto('%s/odoo/%s/%s' % (ODOO, model, res_id))
    page.wait_for_selector('.o_form_view', timeout=60000)
    page.wait_for_timeout(1200)
    resub(page)


def woo_product_id(sku):
    return wp_eval('echo wc_get_product_id_by_sku("%s");' % sku)


def sql_demo(query, db='woo_install_demo'):
    cmd = PSQL[:-3] + [db, '-At', '-c', query]
    return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()


WPCLI2 = ['php', '-d', 'error_reporting=0', WP_BASE + '/wp-data/bin/wp-cli.phar', '--path=' + WP_BASE + '/wordpress2']


def wp_eval2(php):
    out = subprocess.run(WPCLI2 + ['eval', php], capture_output=True, text=True).stdout
    return '\n'.join(l for l in out.splitlines() if 'Deprecated' not in l).strip()
