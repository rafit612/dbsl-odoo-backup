"""
Blur personal information (email, IP, names) inside the App Store screenshots.

USAGE:
    1. Save your two screenshots to:
         static/description/screenshot_admin.png
         static/description/screenshot_player.png

    2. Run:
         python3 tools/blur_screenshots.py

The script:
  * For screenshot_player.png: blurs the watermark text (email + date + IP),
    plus the name strip under the webcam tile.
  * For screenshot_admin.png: blurs the External Video URL field value.

You can tweak the rectangles below if your screenshots are different sizes.
Coordinates are (left, top, right, bottom) in pixels, expressed as a
fraction of the image width / height so they scale to any resolution.
"""
import os
import sys

from PIL import Image, ImageFilter, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
DESC = os.path.normpath(os.path.join(HERE, "..", "static", "description"))


def blur_box(img, rel_box, blur_radius=22):
    """rel_box = (x0, y0, x1, y1) as fractions of image size (0-1)."""
    w, h = img.size
    box = (
        int(rel_box[0] * w), int(rel_box[1] * h),
        int(rel_box[2] * w), int(rel_box[3] * h),
    )
    region = img.crop(box).filter(ImageFilter.GaussianBlur(radius=blur_radius))
    img.paste(region, box)
    return img


def cover_box(img, rel_box, color=(60, 60, 60)):
    """Draw an opaque rectangle to fully cover a region."""
    w, h = img.size
    box = (
        int(rel_box[0] * w), int(rel_box[1] * h),
        int(rel_box[2] * w), int(rel_box[3] * h),
    )
    draw = ImageDraw.Draw(img)
    draw.rectangle(box, fill=color)
    return img


def process_player(path):
    """The player screenshot has:
       - a floating watermark (email • date • IP) somewhere over the video
       - a name label under the webcam tile (right side)
    The watermark moves randomly; we cover a wide horizontal band where
    it usually appears. Adjust the band if your watermark is in a
    different vertical region."""
    img = Image.open(path).convert("RGB")
    # Wide horizontal band across the middle-right where the watermark sat
    # in the example screenshot. Generous coverage so it catches the next
    # screenshot too.
    blur_box(img, (0.55, 0.20, 0.95, 0.45), blur_radius=28)
    # Webcam name strip (bottom of webcam tile, right column)
    blur_box(img, (0.78, 0.62, 0.98, 0.72), blur_radius=18)
    img.save(path, optimize=True)
    print(f"Blurred player screenshot: {path}")


def process_admin(path):
    """The admin screenshot has the External Video URL field showing the
    raw IP. Blur that field's value column.
    """
    img = Image.open(path).convert("RGB")
    # External Video URL value cell (middle horizontal strip in the form)
    blur_box(img, (0.30, 0.50, 0.62, 0.56), blur_radius=14)
    img.save(path, optimize=True)
    print(f"Blurred admin screenshot: {path}")


def main():
    player = os.path.join(DESC, "screenshot_player.png")
    admin = os.path.join(DESC, "screenshot_admin.png")

    found_any = False
    if os.path.isfile(player):
        process_player(player)
        found_any = True
    else:
        print(f"  (skip) {player} not found")

    if os.path.isfile(admin):
        process_admin(admin)
        found_any = True
    else:
        print(f"  (skip) {admin} not found")

    if not found_any:
        print("\nSave your screenshots first, then re-run.")
        sys.exit(1)


if __name__ == "__main__":
    main()
