"""Plain red boxes, numbers and a title banner on a screenshot."""
from PIL import Image, ImageDraw, ImageFont

FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
RED = (220, 30, 30)


def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default()


def annotate(path, title, marks):
    """marks: list of (box, label); box = a playwright bounding box."""
    img = Image.open(path).convert('RGB')
    banner = 64
    canvas = Image.new('RGB', (img.width, img.height + banner), 'white')
    canvas.paste(img, (0, banner))
    d = ImageDraw.Draw(canvas)
    d.rectangle([0, 0, img.width, banner], fill=RED)
    size = 26
    while d.textlength(title, font=font(size)) > img.width - 36 and size > 16:
        size -= 1
    d.text((18, 16), title, fill='white', font=font(size))
    for n, (box, label) in enumerate(marks, 1):
        if not box:
            continue
        x, y, w, h = box['x'] - 6, box['y'] - 6 + banner, box['width'] + 12, box['height'] + 12
        d.rectangle([x, y, x + w, y + h], outline=RED, width=5)
        r = 19
        d.ellipse([x - r, y - r, x + r, y + r], fill=RED)
        d.text((x - 7, y - 13), str(n), fill='white', font=font(22))
        if label:
            f = font(20)
            tw = d.textlength(label, font=f)
            lx = min(max(x, 10), img.width - tw - 24)
            ly = y + h + 8 if y + h + 44 < canvas.height else y - 40
            d.rectangle([lx, ly, lx + tw + 16, ly + 32], fill=RED)
            d.text((lx + 8, ly + 4), label, fill='white', font=f)
    canvas.save(path)
