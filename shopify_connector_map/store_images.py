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
    'wordpress': {'color': '#1d5f8a', 'light': '#e5f0f7', 'letter': 'W', 'title': 'WordPress Connector',
                  'tag': 'WooCommerce and Odoo, both ways, in real time',
                  'points': ['Products, stock, prices, orders', 'Taxes, invoices, refunds, net profit',
                             'Coupons, shipping, kits, many shops'],
                  'hero': '02_shop_form'},
}


def font(weight, size):
    return ImageFont.truetype(LATO % weight, size)


def icon(fam, path):
    size = 512
    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=96, fill=fam['color'])
    # two sync arrows round the letter
    d.arc((86, 86, 426, 426), start=200, end=330, fill='white', width=26)
    d.arc((86, 86, 426, 426), start=20, end=150, fill='white', width=26)
    d.polygon([(392, 168), (440, 222), (372, 236)], fill='white')
    d.polygon([(120, 344), (72, 290), (140, 276)], fill='white')
    f = font('Black', 190)
    w = d.textlength(fam['letter'], font=f)
    d.text(((size - w) / 2, 140), fam['letter'], font=f, fill='white')
    img.save(path)


def banner(fam, shot, path):
    W, H = 1280, 640
    img = Image.new('RGB', (W, H), '#ffffff')
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 560, H), fill=fam['color'])
    d.text((56, 70), 'DOT BD SOLUTIONS  |  ODOO 18 . 19 . 20', font=font('Bold', 18), fill='#ffffff')
    d.text((56, 112), fam['title'], font=font('Black', 50), fill='#ffffff')
    d.text((56, 180), fam['tag'], font=font('Medium', 22), fill='#ffffff')
    y = 250
    for point in fam['points']:
        d.ellipse((58, y + 8, 72, y + 22), fill='#ffffff')
        d.text((86, y), point, font=font('Medium', 23), fill='#ffffff')
        y += 46
    d.rounded_rectangle((56, 440, 380, 500), radius=10, fill='#ffffff')
    d.text((76, 455), 'Community & Enterprise', font=font('Bold', 24), fill=fam['color'])
    d.text((56, 540), 'Webhooks  .  queue with retries  .  sync logs', font=font('Medium', 19), fill='#ffffff')
    s = Image.open(shot).convert('RGB')
    s.thumbnail((660, 560))
    x, y0 = 560 + (W - 560 - s.width) // 2, (H - s.height) // 2
    d.rectangle((x - 2, y0 - 2, x + s.width + 1, y0 + s.height + 1), fill='#cbd5e1')
    img.paste(s, (x, y0))
    img.save(path)


def main():
    shots = {'shopify': sys.argv[1], 'wordpress': sys.argv[2]}
    out = sys.argv[3]
    for name, fam in FAMILIES.items():
        root = os.path.join(out, name)
        os.makedirs(os.path.join(root, 'screenshots'), exist_ok=True)
        icon(fam, os.path.join(root, 'icon.png'))
        banner(fam, os.path.join(shots[name], fam['hero'] + '.png'), os.path.join(root, 'banner.png'))
        for f in sorted(os.listdir(shots[name])):
            if f.endswith('.png'):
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
