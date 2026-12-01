"""Icons, banners and compressed screenshots for the Apps Store pages.

    python3 store_images.py SHOTS_SHOPIFY SHOTS_WP OUTDIR
OUTDIR/<family>/ gets icon.png, banner.png and screenshots/*.jpg.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

LATO = '/usr/share/fonts/truetype/lato/Lato-%s.ttf'
SHOP_EDGE = '/home/odoo-dbsl/Downloads/odoo/shopify_connector_map/rec/shots/c'

FAMILIES = {
    'shopify': {'color': '#2f6f3e', 'light': '#e6f2e9', 'letter': 'S', 'title': 'Shopify Connector',
                'tag': 'Shopify and Odoo, both ways, in real time',
                'points': ['Products, stock, orders, customers', 'Fulfilment, returns, refunds, payouts',
                           'Markets, translations, B2B, multi-store'],
                'hero': '08_orders'},
    'hub': {'color': '#5b4a8b', 'light': '#efecf7', 'letter': 'H', 'title': 'Online Shops Hub',
            'tag': 'WooCommerce and Shopify in one Odoo',
            'points': ['Change in Odoo: both shops updated', 'Change on one shop: the other follows',
                       'On or off per direction, per company'],
            'hero': '12_hub_settings'},
    'wordpress': {'color': '#1d5f8a', 'light': '#e5f0f7', 'letter': 'W', 'title': 'WooCommerce Connector',
                  'tag': 'WooCommerce and Odoo, both ways, in real time',
                  'points': ['Products, stock, prices, orders', 'Taxes, invoices, refunds, net profit',
                             'Coupons, shipping, kits, many shops'],
                  'hero': '02_shop_form'},
}


def font(weight, size):
    return ImageFont.truetype(LATO % weight, size)


LOGOS = '/tmp/claude-1000/-home-odoo-dbsl-Downloads-odoo/727bab6e-41bc-4e1b-8102-b1aab7597a63/scratchpad/logos'
LOGO_FILES = {'shopify': ['shopify'], 'wordpress': ['wordpress', 'woo'], 'hub': ['woo', 'shopify']}


def logo(name, height=None, width=None):
    img = Image.open(os.path.join(LOGOS, name + '.png')).convert('RGBA')
    bbox = img.getbbox()
    img = img.crop(bbox)
    if height:
        img = img.resize((int(img.width * height / img.height), height), Image.LANCZOS)
    if width and img.width > width:
        img = img.resize((width, int(img.height * width / img.width)), Image.LANCZOS)
    return img


def arrows(d, x, y, w, color, thick=10):
    """Two-way sync arrows, (x, y) top-left, w wide, about w*0.6 tall."""
    h = int(w * 0.6)
    head = int(w * 0.28)
    d.line((x, y + h * 0.28, x + w - head * 0.6, y + h * 0.28), fill=color, width=thick)
    d.polygon([(x + w, y + h * 0.28), (x + w - head, y + h * 0.28 - head * 0.6), (x + w - head, y + h * 0.28 + head * 0.6)],
              fill=color)
    d.line((x + head * 0.6, y + h * 0.78, x + w, y + h * 0.78), fill=color, width=thick)
    d.polygon([(x, y + h * 0.78), (x + head, y + h * 0.78 - head * 0.6), (x + head, y + h * 0.78 + head * 0.6)],
              fill=color)
    return h


def icon(fam, family, path):
    size = 512
    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=96, fill='#ffffff', outline=fam['color'], width=14)
    if family == 'shopify':
        top = logo('shopify', height=250)
        img.alpha_composite(top, ((size - top.width) // 2, 42))
    elif family == 'hub':
        woo = logo('woo', width=200)
        img.alpha_composite(woo, (40, 150 - woo.height // 2))
        sh = logo('shopify', height=230)
        img.alpha_composite(sh, (size - sh.width - 40, 46))
    else:
        wp = logo('wordpress', height=200)
        img.alpha_composite(wp, ((size - wp.width) // 2, 34))
        woo = logo('woo', width=170)
        img.alpha_composite(woo, ((size - woo.width) // 2, 246))
    odoo = logo('odoo', width=210)
    arrows(d, 44, 330, 110, '#64748b', thick=12)
    img.alpha_composite(odoo, (178, 350 + (60 - odoo.height) // 2))
    img.save(path)


def banner(fam, family, shot, path):
    W, H = 1280, 640
    img = Image.new('RGBA', (W, H), '#ffffff')
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 560, H), fill=fam['color'])
    # logo strip: platform logos  <->  odoo
    d.rounded_rectangle((40, 36, 520, 156), radius=16, fill='#ffffff')
    two = len(LOGO_FILES[family]) > 1
    x = 62
    for name in LOGO_FILES[family]:
        lg = logo(name, height=(70 if two else 84) if name != 'woo' else None,
                  width=(112 if family != 'hub' else 130) if name == 'woo' else None)
        img.alpha_composite(lg, (x, 96 - lg.height // 2))
        x += lg.width + 14
    arrows(d, x + 2, 76, 60 if two else 72, '#64748b', thick=8)
    od = logo('odoo', width=120 if two else 150)
    img.alpha_composite(od, (x + (78 if two else 96), 96 - od.height // 2))
    size = 50
    while d.textlength(fam['title'], font=font('Black', size)) > 470:
        size -= 2
    d.text((48, 186 + (50 - size) // 2), fam['title'], font=font('Black', size), fill='#ffffff')
    d.text((48, 252), fam['tag'], font=font('Medium', 22), fill='#ffffff')
    y = 310
    for point in fam['points']:
        d.ellipse((50, y + 8, 64, y + 22), fill='#ffffff')
        d.text((78, y), point, font=font('Medium', 23), fill='#ffffff')
        y += 46
    d.text((48, 486), 'Odoo 18 . 19 . 20  |  Community & Enterprise', font=font('Bold', 21), fill='#ffffff')
    d.text((48, 524), 'Free, needs both connectors' if family == 'hub' else 'One module, everything included',
           font=font('Medium', 20), fill='#ffffff')
    d.text((48, 580), 'DOT BD SOLUTIONS', font=font('Bold', 17), fill='#ffffff')
    s = Image.open(shot).convert('RGBA')
    s.thumbnail((660, 560))
    x, y0 = 560 + (W - 560 - s.width) // 2, (H - s.height) // 2
    d.rectangle((x - 2, y0 - 2, x + s.width + 1, y0 + s.height + 1), fill='#cbd5e1')
    img.alpha_composite(s, (x, y0))
    img.convert('RGB').save(path)


def main():
    shots = {'shopify': sys.argv[1], 'wordpress': sys.argv[2], 'hub': sys.argv[2]}
    out = sys.argv[3]
    for name, fam in FAMILIES.items():
        root = os.path.join(out, name)
        os.makedirs(os.path.join(root, 'screenshots'), exist_ok=True)
        icon(fam, name, os.path.join(root, 'icon.png'))
        banner(fam, name, os.path.join(shots[name], fam['hero'] + '.png'), os.path.join(root, 'banner.png'))
        for f in sorted(os.listdir(shots[name])):
            if f.endswith('.png') and (name != 'hub' or f.startswith('12_')):
                Image.open(os.path.join(shots[name], f)).convert('RGB').save(
                    os.path.join(root, 'screenshots', f[:-4] + '.jpg'), quality=82, optimize=True)
        if name == 'shopify':
            for f in ('s4_02_1004_fulfilled', 's2_03_oxygen_price', 's7_02_canada'):
                Image.open(os.path.join(SHOP_EDGE, f + '.jpg')).convert('RGB').save(
                    os.path.join(root, 'screenshots', 'shopify_admin_' + f.split('_', 2)[2] + '.jpg'),
                    quality=82, optimize=True)
        print('images', name)


if __name__ == '__main__':
    main()
