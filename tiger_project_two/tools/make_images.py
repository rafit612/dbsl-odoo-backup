"""Generate static/description/icon.png and banner.png (no external assets). Run with the Odoo venv python."""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / 'addons' / 'dotbd_metal_trade' / 'static' / 'description'
STEEL = (69, 90, 100)
LIGHT = (207, 216, 220)
ACCENT = (255, 160, 0)


def coil(draw, cx, cy, r, rings=5):
    for i in range(rings):
        rr = r - i * r / rings
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=LIGHT, width=max(2, int(r / 18)))
    draw.ellipse([cx - r / 5, cy - r / 5, cx + r / 5, cy + r / 5], fill=STEEL)


def icon():
    img = Image.new('RGB', (256, 256), STEEL)
    draw = ImageDraw.Draw(img)
    coil(draw, 100, 120, 70)
    for i in range(4):
        y = 70 + i * 26
        draw.rectangle([175, y, 235, y + 16], fill=LIGHT)
    draw.rectangle([30, 210, 226, 222], fill=ACCENT)
    img.save(OUT / 'icon.png')


def banner():
    img = Image.new('RGB', (1024, 500), STEEL)
    draw = ImageDraw.Draw(img)
    coil(draw, 250, 250, 170, rings=7)
    for i in range(6):
        y = 110 + i * 48
        draw.rectangle([520, y, 900, y + 30], fill=LIGHT)
    draw.rectangle([120, 450, 904, 466], fill=ACCENT)
    img.save(OUT / 'banner.png')


def lc_icon():
    img = Image.new('RGB', (256, 256), (38, 70, 83))
    draw = ImageDraw.Draw(img)
    draw.rectangle([48, 40, 208, 216], fill=LIGHT)
    for i in range(5):
        y = 70 + i * 26
        draw.rectangle([72, y, 184 - (i % 2) * 40, y + 10], fill=(38, 70, 83))
    draw.ellipse([150, 150, 222, 222], fill=ACCENT)
    draw.ellipse([168, 168, 204, 204], fill=LIGHT)
    img.save(OUT / 'lc_icon.png')


def factory_icon():
    """Cutting floor: a coil with an open blade over it."""
    img = Image.new('RGB', (256, 256), (55, 71, 79))
    draw = ImageDraw.Draw(img)
    coil(draw, 128, 150, 78, rings=5)
    draw.line([60, 40, 196, 128], fill=ACCENT, width=14)
    draw.line([196, 40, 60, 128], fill=ACCENT, width=14)
    draw.ellipse([44, 24, 76, 56], outline=ACCENT, width=10)
    draw.ellipse([180, 24, 212, 56], outline=ACCENT, width=10)
    img.save(OUT / 'factory_icon.png')


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    icon()
    banner()
    lc_icon()
    factory_icon()
    print('written', OUT)
