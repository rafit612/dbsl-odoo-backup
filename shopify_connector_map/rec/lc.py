"""The WordPress recording toolkit (cursor, typing, red boxes, captions, voice),
pointed at the Shopify live-test Odoo on :8072."""
import os
import sys

os.environ['GP_BASE'] = 'http://localhost:8072'
os.environ['ODOO_DB'] = 'shopify_live_test'
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec')
import live_common as L  # noqa: E402

L.ODOO = 'http://localhost:8072'
L.OUT_DIR = os.path.expanduser('~/Downloads/Shopify_Odoo_Live_Test')
from live_common import *  # noqa: F401,F403,E402

HERE = os.path.dirname(os.path.abspath(__file__))
RAWDIR = os.path.join(HERE, 'raw')
os.makedirs(RAWDIR, exist_ok=True)


def _img_size(path):
    import subprocess
    w, h = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height',
                           '-of', 'csv=p=0', path], capture_output=True, text=True).stdout.strip().split(',')
    return int(w), int(h)


def still(page, img, spots=None):
    """Show a real Shopify admin screenshot (taken in the user's Edge) as the
    page, so the recording's cursor, clicks and red boxes play over it.
    ``spots`` {name: (x, y, w, h)} in image pixels become #spot-<name>."""
    vw, vh = SIZE['width'], SIZE['height']
    iw, ih = _img_size(img)
    scale = min(vw / iw, vh / ih)
    top, left = (vh - ih * scale) / 2, (vw - iw * scale) / 2
    divs = ''.join('<div id="spot-%s" style="position:fixed;left:%.0fpx;top:%.0fpx;width:%.0fpx;height:%.0fpx"></div>'
                   % (name, left + x * scale, top + y * scale, w * scale, h * scale)
                   for name, (x, y, w, h) in (spots or {}).items())
    html = os.path.join(RAWDIR, 'still_%s.html' % os.path.basename(img).rsplit('.', 1)[0])
    open(html, 'w').write('<html><body style="margin:0;background:#0b0d10;overflow:hidden">'
                          '<img src="file://%s" style="position:fixed;left:%.0fpx;top:%.0fpx;width:%.0fpx">%s</body></html>'
                          % (os.path.abspath(img), left, top, iw * scale, divs))
    page.goto('file://' + html)
    page.wait_for_timeout(700)
    resub(page)


SHOTS = os.path.join(HERE, 'shots', 'c')


def walk(page, h, img, text, actions=()):
    """One step on a real Shopify screenshot: caption + voice, then the
    cursor clicks / red boxes in ``actions``:
        ('click', (x, y, w, h))              rectangle in screenshot pixels
        ('box', (x, y, w, h), note, side)    side: below / above / left / right
        ('type', (x, y, w, h), text)         types over a field (cosmetic)"""
    spots = {'a%d' % n: a[1] for n, a in enumerate(actions)}
    still(page, os.path.join(SHOTS, img + '.jpg'), spots)
    h.sub(text)
    for n, a in enumerate(actions):
        sel = '#spot-a%d' % n
        if a[0] == 'click':
            h.click(page.locator(sel), after=700)
        elif a[0] == 'box':
            h.to(page.locator(sel))
            h.box(sel, a[2] if len(a) > 2 else '', a[3] if len(a) > 3 else 'below')
            page.wait_for_timeout(600)
    h.finish_voice()
    page.wait_for_timeout(400)
    h.clear()
