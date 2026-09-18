"""Builds the title banner PNG shown at the top of client_delivery/index.html.
Plain, no jargon: what the system is, and what it is built on.
"""
from PIL import Image, ImageDraw, ImageFont

W, H = 1600, 380

BG_TOP = (16, 24, 32)
BG_BOTTOM = (13, 74, 71)
TEAL = (58, 179, 170)
WHITE = (245, 247, 248)
MUTED = (185, 199, 201)

F_TITLE = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 62)
F_SUB = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 26)
F_TAG = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)

img = Image.new("RGB", (W, H), BG_TOP)
draw = ImageDraw.Draw(img)

for y in range(H):
    t = y / H
    r = int(BG_TOP[0] * (1 - t) + BG_BOTTOM[0] * t)
    g = int(BG_TOP[1] * (1 - t) + BG_BOTTOM[1] * t)
    b = int(BG_TOP[2] * (1 - t) + BG_BOTTOM[2] * t)
    draw.line([(0, y), (W, y)], fill=(r, g, b))

# faint garment-stitch motif: dashed diagonal lines, top-right corner
for i in range(-4, 12):
    x0 = W - 60 + i * 70
    draw.line([(x0, 0), (x0 - 260, H)], fill=(255, 255, 255), width=1)
img = Image.blend(img, Image.new("RGB", (W, H), BG_TOP), 0.0)
overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
odraw = ImageDraw.Draw(overlay)
for i in range(-4, 14):
    x0 = W - 60 + i * 70
    odraw.line([(x0, 0), (x0 - 260, H)], fill=(255, 255, 255, 10), width=2)
img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
draw = ImageDraw.Draw(img)

# left accent bar
draw.rectangle([0, 0, 10, H], fill=TEAL)

# tag
tag_text = "GARMENTS PLANNING & PRODUCTION"
bbox = draw.textbbox((0, 0), tag_text, font=F_TAG)
tag_w = bbox[2] - bbox[0]
draw.rounded_rectangle([64, 56, 64 + tag_w + 40, 56 + 40], radius=18, outline=TEAL, width=2)
draw.text((84, 66), tag_text, font=F_TAG, fill=TEAL)

# title
draw.text((62, 118), "From Buyer Order to Shipped Carton", font=F_TITLE, fill=WHITE)

# subtitle
draw.text((64, 200), "Every screen the factory uses, in one place — real screens from a real order,",
           font=F_SUB, fill=MUTED)
draw.text((64, 236), "not drawings. Built on standard Odoo: nothing here is a black box.",
           font=F_SUB, fill=MUTED)

# footer strip
draw.line([(64, 300), (W - 64, 300)], fill=(255, 255, 255, 40))
draw.text((64, 316), "Yarn  ·  Knitting  ·  Dyeing  ·  Cutting  ·  Embroidery  ·  Production  ·  Packing  ·  Delivery",
          font=F_SUB, fill=TEAL)

img.save("client_delivery/banner.png")
print("wrote client_delivery/banner.png", img.size)
