"""Convert an avatar image into ASCII art for the profile card.

Only needed when the avatar changes (requires Pillow >= 12.1):
    python3 scripts/generate_ascii.py avatar.jpg
Writes assets/ascii_dark.txt and assets/ascii_light.txt.
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

COLS, ROWS = 84, 48
# Head-and-shoulders region as fractions of the image: left, top, right, bottom.
CROP = (0.16, 0.02, 0.86, 0.82)
RAMP = " .`:,;-~=+*coxjkmO#%@"  # sparse -> dense
ASSETS = Path(__file__).resolve().parent.parent / "assets"


def load(path):
    """Return (grayscale image, subject mask), cropped to CROP."""
    rgb = Image.open(path).convert("RGB")
    # Flood-fill the flat background from the corners to find the subject.
    marker = (255, 0, 255)
    filled = rgb.copy()
    w, h = rgb.size
    for corner in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        ImageDraw.floodfill(filled, corner, marker, thresh=40)
    mask = Image.new("L", rgb.size)
    mask.putdata([0 if p == marker else 255 for p in filled.get_flattened_data()])
    mask = mask.filter(ImageFilter.MedianFilter(3))
    box = tuple(round(f * side) for f, side in zip(CROP, (w, h, w, h)))
    gray = ImageOps.autocontrast(rgb.convert("L").crop(box), cutoff=1)
    gray = gray.filter(ImageFilter.UnsharpMask(radius=6, percent=220, threshold=2))
    return gray, mask.crop(box)


def render(gray, mask, invert):
    """invert=False: bright pixels get dense glyphs (for dark backgrounds)."""
    size = (COLS, ROWS)
    tones = gray.resize(size, Image.Resampling.LANCZOS).load()
    cover = mask.resize(size, Image.Resampling.BOX).load()
    lines = []
    for y in range(ROWS):
        line = ""
        for x in range(COLS):
            if cover[x, y] < 110:
                line += " "
                continue
            tone = tones[x, y] / 255
            if invert:
                tone = 1 - tone
            # Keep a faint glyph so the silhouette stays visible.
            line += RAMP[max(1, round(tone * (len(RAMP) - 1)))]
        lines.append(line.rstrip())
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    gray, mask = load(sys.argv[1])
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "ascii_dark.txt").write_text(render(gray, mask, False))
    (ASSETS / "ascii_light.txt").write_text(render(gray, mask, True))
