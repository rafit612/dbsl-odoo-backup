"""Video 8 runs against the WordPress live-test Odoo (:8080, woo_live_test), where the
Shopify connector and the hub are installed next to the WordPress connector."""
import os
import sys

os.environ['GP_BASE'] = 'http://localhost:8080'
os.environ['ODOO_DB'] = 'woo_live_test'
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec')
import live_common as L  # noqa: E402
L.OUT_DIR = os.path.expanduser('~/Downloads/Shopify_Odoo_Live_Test')
from live_common import *  # noqa: F401,F403,E402

HERE = os.path.dirname(os.path.abspath(__file__))
RAWDIR = os.path.join(HERE, 'raw')
TOTE = '/odoo/action-sale.product_template_action/5'


def bx(page, h, sel, note='', side='right'):
    loc = page.locator(sel).first
    if not loc.count():
        return
    loc.evaluate("e => e.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(300)
    h.box(sel, note, side)


def odoo_price(page, h, value, note):
    """Reload the tote in Odoo until its price shows ``value``."""
    wait_until(lambda: float(sql("select list_price from product_template where id=5") or 0) == float(value),
               timeout=180)
    odoo(page, TOTE, '.o_form_view')
    bx(page, h, 'div[name=list_price]', note)


def shop_price(page, h, value, note):
    for _ in range(30):
        shop(page, '/product/canvas-tote-bag/', 'body')
        price = page.locator('.wp-block-woocommerce-product-price').first
        try:
            price.wait_for(timeout=8000)
            page.wait_for_timeout(800)
            if value in price.inner_text():
                break
        except Exception:  # noqa: BLE001
            pass
        page.wait_for_timeout(3000)
    bx(page, h, '.wp-block-woocommerce-product-price', note, 'right')
