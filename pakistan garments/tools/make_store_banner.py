"""Builds static/description/banner.png, the Apps Store banner for the module.

1600x800 like the other Dot BD store pages. The look follows the module's own screens
(monochromatic indigo, glass panels) so the banner and the product match.
"""
from PIL import Image, ImageDraw, ImageFont

W, H = 1600, 800
INK = (20, 23, 59)            # deep indigo ground
INK_2 = (49, 46, 129)         # indigo 900
ACCENT = (129, 140, 248)      # indigo 400, the module's dark-mode accent
WHITE = (245, 246, 255)
MUTED = (183, 187, 238)
GLASS = (255, 255, 255, 20)
GLASS_EDGE = (255, 255, 255, 46)

F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
f_eyebrow = ImageFont.truetype(FB, 26)
f_title = ImageFont.truetype(FB, 86)
f_sub = ImageFont.truetype(F, 34)
f_stage = ImageFont.truetype(FB, 25)
f_foot = ImageFont.truetype(F, 26)

img = Image.new("RGB", (W, H), INK)
draw = ImageDraw.Draw(img)

# diagonal gradient ground
for y in range(H):
    t = y / H
    draw.line([(0, y), (W, y)],
              fill=(int(INK[0] * (1 - t) + INK_2[0] * t),
                    int(INK[1] * (1 - t) + INK_2[1] * t),
                    int(INK[2] * (1 - t) + INK_2[2] * t)))

# soft glow, top right — the same radial the dashboard canvas uses
glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
gd = ImageDraw.Draw(glow)
for r in range(620, 0, -8):
    a = int(26 * (1 - r / 620))
    gd.ellipse([1320 - r, 60 - r, 1320 + r, 60 + r], fill=(129, 140, 248, a))
img = Image.alpha_composite(img.convert("RGBA"), glow)

# knit-stitch motif, bottom right
motif = Image.new("RGBA", (W, H), (0, 0, 0, 0))
md = ImageDraw.Draw(motif)
for i in range(-6, 16):
    x = W - 120 + i * 78
    md.line([(x, 0), (x - 300, H)], fill=(255, 255, 255, 12), width=2)
img = Image.alpha_composite(img, motif)
draw = ImageDraw.Draw(img)

# left accent rule
draw.rectangle([0, 0, 12, H], fill=ACCENT)

x = 92
draw.text((x, 96), "GARMENTS PLANNING & PRODUCTION", font=f_eyebrow, fill=ACCENT)
draw.text((x, 150), "From buyer order", font=f_title, fill=WHITE)
draw.text((x, 248), "to shipped carton", font=f_title, fill=WHITE)
draw.text((x, 372), "Yarn, knitting, dyeing, cutting and packing planned on", font=f_sub, fill=MUTED)
draw.text((x, 416), "standard Odoo purchases, subcontracting and production.", font=f_sub, fill=MUTED)

# the eight stages as glass chips
stages = ["Yarn", "Knitting", "Dyeing", "Cutting", "Embroidery", "Production", "Packing", "Delivery"]
chips = Image.new("RGBA", (W, H), (0, 0, 0, 0))
cd = ImageDraw.Draw(chips)
cx, cy = x, 512
for name in stages:
    w = int(cd.textlength(name, font=f_stage)) + 46
    if cx + w > W - 110:
        cx, cy = x, cy + 70
    cd.rounded_rectangle([cx, cy, cx + w, cy + 56], radius=28, fill=GLASS, outline=GLASS_EDGE, width=2)
    cd.text((cx + 23, cy + 15), name, font=f_stage, fill=WHITE)
    cx += w + 14
img = Image.alpha_composite(img, chips)
draw = ImageDraw.Draw(img)

draw.line([(x, 676), (W - 92, 676)], fill=(255, 255, 255, 40))
draw.text((x, 706), "Odoo 19 Enterprise  ·  one module  ·  no duplicated stock or costing",
          font=f_foot, fill=MUTED)

img.convert("RGB").save("addons/dotbd_garment_planning/static/description/banner.png")
print("wrote static/description/banner.png", img.size)
