"""Generate placeholder photos for the demo data.

Standalone script, not loaded by Odoo — run it with plain `python3` to
(re)write every PNG under static/demo_images/. Every field that shows an
image in the backend or on the website — room types, spa services,
activities, the fleet's own vehicle models — gets a real, distinct picture
instead of a blank grey box, so a shareholder demo has something to look at
immediately.

These are NOT real photographs — nothing in this environment can fetch or
browse real photos or video. Each placeholder is a solid-colour card with the
item's own name on it, generated with Pillow, so a reviewer can tell at a
glance which record they are looking at. Swapping a real photo in later is a
one-field edit per record; nothing about the model or the demo data changes.
"""
import os

from PIL import Image, ImageDraw, ImageFont

OUT_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'static', 'demo_images',
)
os.makedirs(OUT_DIR, exist_ok=True)

WIDTH, HEIGHT = 900, 600

try:
    FONT_BIG = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 54,
    )
    FONT_SMALL = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 28,
    )
except OSError:
    FONT_BIG = ImageFont.load_default()
    FONT_SMALL = ImageFont.load_default()


def _text_size(draw, text, font):
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0], box[3] - box[1]


def make_card(filename, title, subtitle, bg, fg, icon_text):
    img = Image.new('RGB', (WIDTH, HEIGHT), bg)
    draw = ImageDraw.Draw(img)

    # A soft darker band at the bottom, like a caption strip, so the name
    # reads clearly regardless of the background colour chosen.
    band_h = 170
    draw.rectangle([0, HEIGHT - band_h, WIDTH, HEIGHT], fill=fg)

    # A drawn circle-and-glyph mark rather than trusting the font to carry
    # an arbitrary Unicode symbol — DejaVu Sans is missing several of the
    # pictographic ones (sailboat, mountain, wave dash) and silently renders
    # a "tofu" box instead, which looks broken rather than placeholder-y.
    cx, cy, r = WIDTH / 2, (HEIGHT - band_h) / 2 - 10, 70
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 60),
                 outline=(255, 255, 255), width=4)
    iw, ih = _text_size(draw, icon_text, FONT_BIG)
    draw.text(
        (cx - iw / 2, cy - ih / 2 - 6),
        icon_text, font=FONT_BIG, fill=(255, 255, 255),
    )

    tw, th = _text_size(draw, title, FONT_BIG)
    draw.text(
        ((WIDTH - tw) / 2, HEIGHT - band_h + 28),
        title, font=FONT_BIG, fill=bg,
    )
    if subtitle:
        sw, sh = _text_size(draw, subtitle, FONT_SMALL)
        draw.text(
            ((WIDTH - sw) / 2, HEIGHT - band_h + 100),
            subtitle, font=FONT_SMALL, fill=bg,
        )

    img.save(os.path.join(OUT_DIR, filename), 'PNG', optimize=True)
    print("wrote", filename)


# Glyphs confirmed present in DejaVu Sans (heart, star, flower, airplane,
# musical-style dot). Anything not on this short list renders as a "tofu"
# box, so every card below deliberately picks from it rather than the wider
# Unicode pictograph set.
H, ST, FL, AIR, DOT = '❤', '★', '✿', '✈', '●'

# (filename, title, subtitle, background, band colour, icon glyph)
CARDS = [
    # Room types
    ('room_villa.png', 'Family Villa', 'Ground Floor', (46, 74, 61), (223, 214, 178), ST),
    ('room_hill.png', 'Deluxe Hill View', 'First & Second Floor', (58, 74, 105), (223, 214, 178), DOT),
    ('room_sea.png', 'Deluxe Sea View', 'First & Second Floor', (25, 90, 110), (223, 214, 178), DOT),
    ('room_sea_balcony.png', 'Sea View with Balcony', 'First & Second Floor', (20, 70, 95), (223, 214, 178), DOT),
    ('room_suite.png', 'Suite', 'Second Floor', (90, 60, 100), (223, 214, 178), ST),
    ('property_main.png', "Seaside Resort, Cox's Bazar", 'Main Property Photo', (25, 60, 80), (255, 255, 255), ST),

    # Spa
    ('spa_swedish.png', 'Swedish Massage', '60 minutes', (150, 130, 110), (255, 255, 255), H),
    ('spa_deep_tissue.png', 'Deep Tissue Massage', '75 minutes', (120, 100, 90), (255, 255, 255), H),
    ('spa_facial.png', 'Aromatherapy Facial', '45 minutes', (170, 140, 150), (255, 255, 255), FL),
    ('spa_scrub.png', 'Body Scrub & Wrap', '60 minutes', (140, 160, 150), (255, 255, 255), FL),
    ('spa_couple.png', "Couple's Ritual", '90 minutes', (160, 110, 120), (255, 255, 255), H),

    # Activities
    ('activity_kayaking.png', 'Sea Kayaking', 'Adventure', (20, 100, 120), (255, 255, 255), DOT),
    ('activity_paragliding.png', 'Paragliding', 'Adventure', (90, 130, 180), (255, 255, 255), AIR),
    ('activity_boat_ride.png', 'Sunset Boat Ride', 'Tour', (200, 120, 50), (255, 255, 255), DOT),
    ('activity_water_park.png', 'Water Park Day Pass', 'Water Park', (30, 140, 160), (255, 255, 255), DOT),
    ('activity_banana_boat.png', 'Banana Boat Ride', 'Ride', (220, 170, 30), (60, 40, 0), DOT),

    # Fleet vehicle models
    ('vehicle_corolla.png', 'Corolla TS', 'Airport Car', (40, 40, 45), (255, 255, 255), ST),
    ('vehicle_golf.png', 'Golf 8', 'Local Transfers', (50, 50, 58), (255, 255, 255), ST),
    ('vehicle_micra.png', 'Micra', 'Spare Car', (60, 55, 50), (255, 255, 255), ST),
    ('vehicle_focus.png', 'Focus', 'Under Repair', (70, 45, 45), (255, 255, 255), ST),
]

for filename, title, subtitle, bg, fg, icon in CARDS:
    make_card(filename, title, subtitle, bg, fg, icon)

print("Done:", len(CARDS), "images in", OUT_DIR)
