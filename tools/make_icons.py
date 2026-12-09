"""Draws Soma's icon and its quiet floating bubble (aurora style). Run once; results ship in soma/ui."""
import struct
import sys
import zlib
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

UI = Path(sys.argv[1] if len(sys.argv) > 1 else "soma/ui")


def blob(n, cx, cy, r, color, blur, alpha=255):
    layer = Image.new("RGBA", (n, n), color + (0,))
    m = Image.new("L", (n, n), 0)
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=alpha)
    layer.putalpha(m.filter(ImageFilter.GaussianBlur(blur)))
    return layer


def sparkle(d, cx, cy, r, fill):
    k = 0.22
    d.polygon([(cx, cy - r), (cx + r * k, cy - r * k), (cx + r, cy), (cx + r * k, cy + r * k),
               (cx, cy + r), (cx - r * k, cy + r * k), (cx - r, cy), (cx - r * k, cy - r * k)], fill=fill)


def orb(px, mode="idle", shadow=True, icon=False):
    """A dark smoked-glass orb with aurora light inside. mode: idle | hover | attention."""
    S = 4
    n = px * S
    m = int(n * (0.16 if shadow else 0.03))
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    if shadow:
        glow = (242, 131, 175) if mode == "hover" else (0, 0, 0)
        img = Image.alpha_composite(img, blob(n, n / 2, n / 2 + n * 0.04, (n - 2 * m) / 2, glow,
                                              n * 0.06, 120 if mode == "hover" else 140))
    d = n - 2 * m
    inner = Image.new("RGBA", (n, n), (18, 12, 24, 255) if not icon else (28, 16, 48, 255))
    strength = 1.0 if (mode == "hover" or icon) else 0.75
    for (fx, fy, fr, col, a) in ((0.18, 0.10, 0.55, (139, 61, 158), 230), (0.88, 0.95, 0.55, (242, 131, 175), 210),
                                 (0.60, 0.50, 0.30, (90, 58, 192), 200)):
        inner = Image.alpha_composite(inner, blob(n, m + d * fx, m + d * fy, d * fr, col, d * 0.18, int(a * strength)))
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).ellipse([m, m, n - m, n - m], fill=255)
    disc = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    disc.paste(inner, (0, 0), mask)
    # glass sheen on the top half, and a faint lit edge
    sheen = Image.new("RGBA", (n, n), (255, 255, 255, 0))
    sm = Image.new("L", (n, n), 0)
    ImageDraw.Draw(sm).ellipse([m + d * 0.16, m + d * 0.05, n - m - d * 0.16, m + d * 0.5], fill=46)
    sheen.putalpha(ImageChops.multiply(sm.filter(ImageFilter.GaussianBlur(d * 0.06)), mask))
    disc = Image.alpha_composite(disc, sheen)
    dr = ImageDraw.Draw(disc)
    dr.ellipse([m, m, n - m, n - m], outline=(255, 255, 255, 60 if mode != "hover" else 110), width=max(2, n // 70))
    star = (255, 255, 255, 235) if (icon or mode == "hover") else (246, 238, 242, 190)
    sparkle(dr, n / 2, n / 2, d * (0.24 if icon else 0.2), star)
    sparkle(dr, n / 2 + d * 0.2, n / 2 - d * 0.19, d * 0.07, star[:3] + (int(star[3] * 0.8),))
    img = Image.alpha_composite(img, disc)
    if mode == "attention":
        r = d * 0.1
        cx, cy = n - m - d * 0.12, m + d * 0.12
        img = Image.alpha_composite(img, blob(n, cx, cy, r * 1.6, (242, 131, 175), r * 0.8, 160))
        ImageDraw.Draw(img).ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 141, 191, 255))
    return img.resize((px, px), Image.LANCZOS)


def premul_bgra(img):
    out = bytearray()
    for r, g, b, a in img.getdata():
        out += bytes((b * a // 255, g * a // 255, r * a // 255, a))
    return bytes(out)


SIZE = 52
frames = [orb(SIZE, "idle"), orb(SIZE, "hover"), orb(SIZE, "attention")]
UI.joinpath("bubble.bin").write_bytes(zlib.compress(struct.pack("<HH", SIZE, 3) + b"".join(premul_bgra(f) for f in frames), 9))
for name, f in (("bubble.png", frames[0]), ("bubble_hover.png", frames[1])):
    bg = Image.new("RGBA", f.size, (1, 2, 3, 255))
    bg.paste(f.convert("RGB"), (0, 0), f.split()[3].point(lambda v: 255 if v > 128 else 0))
    bg.convert("RGB").save(UI / name)
icon = orb(256, shadow=False, icon=True)
icon.save(UI / "soma.png")
for ico in ("soma.ico", "soma-aurora.ico"):   # new file name so Windows doesn't keep showing a cached old icon
    icon.save(UI / ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("ok")
