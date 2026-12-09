"""Draws Soma's icon and bubble artwork (run once; the results are shipped in soma/ui)."""
import struct
import sys
import zlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

UI = Path(sys.argv[1] if len(sys.argv) > 1 else "soma/ui")
TEAL, DEEP, WHITE, AMBER = (43, 179, 163), (17, 120, 110), (255, 255, 255), (245, 190, 70)


def badge(px: int, hover=False, dot=False, shadow=True) -> Image.Image:
    S = 4  # supersample
    n = px * S
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    m = int(n * 0.10) if shadow else int(n * 0.02)
    if shadow:
        sh = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse([m, m + n * 0.03, n - m, n - m + n * 0.03], fill=(0, 0, 0, 110))
        img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(n * 0.035)))
    d = ImageDraw.Draw(img)
    top = tuple(min(255, c + 25) for c in TEAL) if hover else TEAL
    # disc with a soft vertical shade
    disc = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    dd = ImageDraw.Draw(disc)
    for i in range(m, n - m):
        t = (i - m) / max(1, n - 2 * m)
        col = tuple(int(top[k] * (1 - t) + DEEP[k] * t) for k in range(3)) + (255,)
        dd.line([(0, i), (n, i)], fill=col)
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).ellipse([m, m, n - m, n - m], fill=255)
    img.paste(disc, (0, 0), mask)
    d = ImageDraw.Draw(img)
    if hover:
        d.ellipse([m, m, n - m, n - m], outline=(255, 255, 255, 120), width=max(2, n // 60))
    # open book
    c, w = n / 2, (n - 2 * m)
    y0, y1 = c - w * 0.16, c + w * 0.20
    sp = w * 0.035
    left = [(c - sp, y0 + w * 0.04), (c - w * 0.30, y0 - w * 0.02), (c - w * 0.30, y1 - w * 0.04), (c - sp, y1 + w * 0.02)]
    right = [(c + sp, y0 + w * 0.04), (c + w * 0.30, y0 - w * 0.02), (c + w * 0.30, y1 - w * 0.04), (c + sp, y1 + w * 0.02)]
    d.polygon(left, fill=WHITE)
    d.polygon(right, fill=WHITE)
    for k in range(3):   # lines of text on the pages
        yy = y0 + w * (0.07 + 0.075 * k)
        d.line([(c - w * 0.25, yy), (c - w * 0.09, yy + w * 0.01)], fill=TEAL + (200,), width=max(1, n // 70))
        d.line([(c + w * 0.09, yy + w * 0.01), (c + w * 0.25, yy)], fill=TEAL + (200,), width=max(1, n // 70))
    # spark above the book
    sx, sy, r = c, y0 - w * 0.13, w * 0.07
    d.polygon([(sx, sy - r), (sx + r * 0.28, sy - r * 0.28), (sx + r, sy), (sx + r * 0.28, sy + r * 0.28),
               (sx, sy + r), (sx - r * 0.28, sy + r * 0.28), (sx - r, sy), (sx - r * 0.28, sy - r * 0.28)], fill=AMBER + (255,))
    if dot:
        r2 = w * 0.13
        d.ellipse([n - m - r2 * 1.7, m - r2 * 0.1, n - m + r2 * 0.3, m + r2 * 1.9], fill=AMBER + (255,), outline=WHITE, width=max(2, n // 50))
    return img.resize((px, px), Image.LANCZOS)


def premul_bgra(img: Image.Image) -> bytes:
    out = bytearray()
    for r, g, b, a in img.getdata():
        out += bytes((b * a // 255, g * a // 255, r * a // 255, a))
    return bytes(out)


UI.mkdir(parents=True, exist_ok=True)
SIZE = 76
frames = [badge(SIZE), badge(SIZE, hover=True), badge(SIZE, dot=True)]
UI.joinpath("bubble.bin").write_bytes(zlib.compress(struct.pack("<HH", SIZE, len(frames)) + b"".join(premul_bgra(f) for f in frames), 9))
# fallback pictures for the plain bubble (hard edges on the see-through colour)
for name, f in (("bubble.png", frames[0]), ("bubble_hover.png", frames[1])):
    bg = Image.new("RGBA", f.size, (1, 2, 3, 255))
    a = f.split()[3].point(lambda v: 255 if v > 128 else 0)
    bg.paste(f.convert("RGB"), (0, 0), a)
    bg.convert("RGB").save(UI / name)
icon = badge(256, shadow=False)
icon.save(UI / "soma.png")
icon.save(UI / "soma.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("ok")
