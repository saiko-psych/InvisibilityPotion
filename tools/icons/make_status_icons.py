#!/usr/bin/env python3
"""Procedural status-effect icons for InvisibilityPotion.

Shapes are drawn at 256x256, painted at 128x128 with the ramp and noise helpers of the models
(tools/blender/textures.py). Output:
  InvisibilityPotion/Icons/se_veil_t1.png ... se_veil_cooldown.png (embedded in the DLL)
  tools/icons/preview-status-icons.png (contact sheet on dark and light backgrounds, at 128 and 44 px)

Style (0.5.0): painted like the item art - a few hard shades lit from the upper left, a dark outline, muted wool and
stone colours, no glow. The figure dissolves into drifting mist, more with every tier. Veil Cooldown is a grey flask,
like the vanilla mead cooldowns (the HUD itself draws the red cross over it).

Requires Python 3 with Pillow and numpy. Run from anywhere:
  python3 tools/icons/make_status_icons.py
"""
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blender"))
from textures import noise, ramp, rng_for

S = 256          # drawing size
OUT = 128        # shipped size
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ICON_DIR = os.path.join(ROOT, "InvisibilityPotion", "Icons")
PREVIEW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview-status-icons.png")


# ---------------------------------------------------------------- helpers

def blank():
    return Image.new("L", (S, S), 0)


def arr(img):
    return np.asarray(img, dtype=np.float32) / 255.0


def to_l(a):
    return Image.fromarray(np.clip(a * 255.0, 0, 255).astype(np.uint8), "L")


def blur(a, r):
    return arr(to_l(a).filter(ImageFilter.GaussianBlur(r)))


def bezier(p0, p1, p2, p3, n=24):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        x = u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0]
        y = u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]
        pts.append((x, y))
    return pts


# ---------------------------------------------------------------- shapes

def hood_mask():
    """Hooded head and shoulders, filled. Face opening returned separately."""
    img = blank()
    d = ImageDraw.Draw(img)
    pts = []
    # left side: pointed hood tip -> cheek -> neck pinch -> shoulder -> down
    pts += bezier((128, 14), (102, 24), (78, 58), (78, 104))
    pts += bezier((78, 104), (78, 130), (86, 146), (92, 154))
    pts += bezier((92, 154), (50, 160), (22, 188), (16, 240))
    pts += [(240, 240)]
    pts += bezier((240, 240), (234, 188), (206, 160), (164, 154))
    pts += bezier((164, 154), (170, 146), (178, 130), (178, 104))
    pts += bezier((178, 104), (178, 58), (154, 24), (128, 14))
    d.polygon(pts, fill=255)
    return arr(img)


def face_mask():
    img = blank()
    d = ImageDraw.Draw(img)
    pts = bezier((128, 62), (110, 64), (102, 88), (104, 108))
    pts += bezier((104, 108), (106, 128), (116, 140), (128, 144))
    pts += bezier((128, 144), (140, 140), (150, 128), (152, 108))
    pts += bezier((152, 108), (154, 88), (146, 64), (128, 62))
    d.polygon(pts, fill=255)
    return blur(arr(img), 1.2)


# ---------------------------------------------------------------- painting

G = 128          # painting grid = shipped size


def small(a):
    """256 mask -> painting grid."""
    return a.reshape(G, S//G, G, S//G).mean(axis=(1, 3))


def painted(mask, colours, name, relief=1.0, texture=0.45, steps=9):
    """Shade a 256 mask like a rounded form lit from the upper left; returns (rgb, mask) on the painting grid."""
    height = blur(mask, 7) + blur(mask, 18)
    gy, gx = np.gradient(height)
    light = small(np.clip(0.5 + relief*26*(gx*0.75 + gy*0.9), 0, 1))
    n = noise(rng_for(name), G, G, [(8, 8), (18, 13), (44, 30)])
    return ramp(0.10 + 0.72*light + texture*(n - 0.5), colours, steps), small(mask) > 0.5


def over(canvas, rgb, mask):
    canvas[0][mask] = rgb[mask] if isinstance(rgb, np.ndarray) else np.array(rgb)
    canvas[1][mask] = 1.0


def outlined(canvas, colour):
    """Dark outline, two pixels wide, round everything painted so far."""
    a = canvas[1] > 0
    grown = a.copy()
    for _ in range(2):
        b = grown.copy()
        grown[1:] |= b[:-1]; grown[:-1] |= b[1:]; grown[:, 1:] |= b[:, :-1]; grown[:, :-1] |= b[:, 1:]
    edge = grown & ~a
    canvas[0][edge] = np.array(colour); canvas[1][edge] = 0.92


def dab(canvas, x, y, colour, size=2):
    """A square brush dab at (x, y) of the painting grid."""
    canvas[0][y:y + size, x:x + size] = colour; canvas[1][y:y + size, x:x + size] = 1


def new_canvas():
    return np.zeros((G, G, 3)), np.zeros((G, G))


def image(canvas):
    px = np.dstack([canvas[0], canvas[1]])
    return Image.fromarray((np.clip(px, 0, 1)*255 + 0.5).astype(np.uint8), "RGBA")


def folds():
    """Creases of the hood: along the opening and down over the shoulders."""
    img = blank()
    d = ImageDraw.Draw(img)
    for pts, w in ((bezier((126, 26), (92, 48), (84, 92), (96, 146)), 6), (bezier((132, 26), (164, 48), (172, 92), (160, 146)), 6),
                   (bezier((94, 160), (76, 186), (70, 208), (68, 240)), 7), (bezier((162, 160), (180, 186), (186, 208), (188, 240)), 7),
                   (bezier((128, 164), (122, 190), (126, 216), (120, 240)), 7)):
        d.line(pts, fill=255, width=w, joint="curve")
    return arr(img)


def clasp():
    img = blank()
    ImageDraw.Draw(img).ellipse([116, 150, 140, 174], fill=255)
    return arr(img)


def mist(canvas, colours, name, top, thick):
    """Mist drifting across the lower part from height `top` (0..1 from the upper edge), denser towards the ground; stepped
    opacity instead of an outline. It fades out at the left and right edge, so it never reads as a slab."""
    y, x = (np.arange(G)[:, None] + 0.5)/G*np.ones((1, G)), np.ones((G, 1))*((np.arange(G) + 0.5)/G)[None]
    n = noise(rng_for(name), G, G, [(7, 3), (13, 5), (26, 11)])           # wide, flat streaks
    side = np.clip(1.25 - np.abs(x - 0.5)*2.1, 0, 1)
    low = np.clip((1.0 - y)/0.10, 0, 1)                                    # frays out at the bottom too
    d = np.clip((y - top)/(1 - top), 0, 1)**0.6*thick + 2.6*(n - 0.5) - 0.32
    a = np.floor(np.clip(d*side*low*1.5, 0, 0.999)*5)/4*0.92
    a = a*(y > top)
    rgb = ramp(0.25 + 1.5*(n - 0.35) + 0.3*(1 - y), colours, 7)
    old = canvas[1][..., None]
    out = a[..., None] + old*(1 - a[..., None])
    canvas[0][:] = np.where(out > 1e-6, (rgb*a[..., None] + canvas[0]*old*(1 - a[..., None]))/np.maximum(out, 1e-6), 0)
    canvas[1][:] = out[..., 0]


WOOL = {1: [(0.13, 0.17, 0.12), (0.21, 0.28, 0.18), (0.31, 0.39, 0.25), (0.44, 0.52, 0.34), (0.60, 0.65, 0.47)],
        2: [(0.10, 0.14, 0.21), (0.16, 0.23, 0.33), (0.25, 0.34, 0.45), (0.37, 0.47, 0.57), (0.55, 0.63, 0.69)],
        3: [(0.10, 0.06, 0.15), (0.17, 0.10, 0.24), (0.27, 0.17, 0.36), (0.40, 0.27, 0.49), (0.58, 0.45, 0.64)]}
MIST = {1: [(0.50, 0.57, 0.46), (0.68, 0.73, 0.62), (0.84, 0.87, 0.78)],
        2: [(0.47, 0.56, 0.65), (0.65, 0.73, 0.79), (0.84, 0.89, 0.91)],
        3: [(0.40, 0.32, 0.50), (0.57, 0.48, 0.66), (0.76, 0.69, 0.82)]}
METAL = [(0.30, 0.24, 0.13), (0.55, 0.45, 0.25), (0.80, 0.70, 0.45)]


def figure(canvas, colours, name, keep=None):
    """Hooded figure with an empty face. keep: optional painting-grid mask of the cloth that is still there."""
    hood, face, crease = hood_mask(), face_mask(), folds()
    rgb, m = painted(np.clip(hood - 0.0*face, 0, 1), colours, name)
    dark = small(crease*hood) > 0.42
    rgb[dark] = rgb[dark]*0.70
    fm = small(face) > 0.5
    lip = (small(blur(face, 5)) > 0.22) & ~fm & m
    rgb[lip] = np.minimum(1, rgb[lip]*1.22 + 0.03)                       # lit rim of the opening
    if keep is not None: m = m & keep; fm = fm & keep
    over(canvas, rgb, m)
    over(canvas, (0.045, 0.04, 0.06), fm)
    crgb, cm = painted(clasp(), METAL, name + "clasp", 1.4, 0.2, 5)
    over(canvas, crgb, cm if keep is None else cm & keep)


def veil(tier):
    c = new_canvas()
    y = np.arange(G)[:, None]/G*np.ones((1, G))
    n = noise(rng_for(f"flakes{tier}"), G, G, [(16, 10), (34, 22)])
    # share of the figure that has dissolved at each height: from the ground up, further with every tier
    gone = {1: np.clip((y - 0.84)/0.22, 0, 1), 2: np.clip((y - 0.60)/0.40, 0, 1), 3: np.clip((y - 0.42)/0.42, 0, 1)}[tier]
    figure(c, WOOL[tier], f"veil{tier}", keep=n > 0.10 + 0.72*gone - 0.2*(gone == 0))
    outlined(c, (0.05, 0.05, 0.07))
    top, thick = {1: (0.76, 0.85), 2: (0.58, 0.95), 3: (0.44, 1.0)}[tier]
    mist(c, MIST[tier], f"mist{tier}", top, thick)
    if tier == 3:
        for ex in (55, 67):                                             # two pale eyes in the empty hood
            for dx in range(3): dab(c, ex + 2*dx - 1, 51, (0.93, 0.86, 0.98))
            dab(c, ex, 53, (0.62, 0.42, 0.78)); dab(c, ex + 2, 53, (0.62, 0.42, 0.78))
    return image(c)


def crack_path():
    return [(124, 0), (136, 30), (116, 52), (142, 78), (122, 100), (146, 122), (118, 146), (140, 170), (118, 196), (138, 222), (126, 256)]


def broken():
    """The bleached figure torn in two, embers along the tear."""
    base = new_canvas()
    figure(base, [(0.27, 0.23, 0.21), (0.42, 0.37, 0.33), (0.58, 0.52, 0.46), (0.73, 0.67, 0.59), (0.86, 0.81, 0.72)], "broken")
    pts = crack_path()
    left = blank()
    ImageDraw.Draw(left).polygon([(0, 0)] + pts + [(0, S)], fill=255)
    lm = small(arr(left)) > 0.5
    c = new_canvas()
    for part, shift, drop in ((lm, -8, 0), (~lm, 8, 4)):
        m = (base[1] > 0) & part
        rgb = np.roll(np.roll(base[0], shift, 1), drop, 0); mm = np.roll(np.roll(m, shift, 1), drop, 0)
        over(c, rgb, mm)
        inner = 1 if shift > 0 else -1
        edge = mm & ~(np.roll(mm, inner, 1) & np.roll(mm, 2*inner, 1)) & np.roll(np.roll(blur_grid(lm), shift, 1), drop, 0)
        c[0][edge] = (0.86, 0.36, 0.09)                                 # smouldering edge of the tear
    outlined(c, (0.06, 0.04, 0.04))
    for x, y, bright in ((62, 26, 1), (67, 43, 0), (60, 66, 1), (66, 77, 0), (62, 92, 1), (64, 110, 0), (68, 58, 0)):
        dab(c, x, y, (0.98, 0.72, 0.30) if bright else (0.80, 0.30, 0.07), 3 if bright else 2)
    return image(c)


def blur_grid(lm):
    """Pixels within six of the tear."""
    edge = lm != np.roll(lm, 1, 1)
    out = edge.copy()
    for k in range(1, 7): out |= np.roll(edge, k, 1) | np.roll(edge, -k, 1)
    return out


def cooldown():
    c = new_canvas()
    img = blank()
    d = ImageDraw.Draw(img)
    pts = [(108, 70)] + bezier((108, 70), (108, 104), (42, 120), (42, 180)) + bezier((42, 180), (42, 222), (66, 240), (92, 242))
    pts += [(S - x, y) for x, y in reversed(pts)]
    d.polygon(pts, fill=255)
    d.rounded_rectangle([94, 52, 162, 74], 8, fill=255)
    flask, mf = painted(arr(img), [(0.15, 0.16, 0.17), (0.25, 0.26, 0.28), (0.37, 0.39, 0.41), (0.51, 0.53, 0.54), (0.70, 0.71, 0.70)], "cool")
    over(c, flask, mf)
    img = blank()
    ImageDraw.Draw(img).rounded_rectangle([106, 18, 150, 54], 7, fill=255)
    over(c, *painted(arr(img), [(0.24, 0.20, 0.17), (0.38, 0.33, 0.28), (0.53, 0.47, 0.40)], "cork", 1.0, 0.4, 5))
    img = blank()
    ImageDraw.Draw(img).rectangle([0, 158, S, 204], fill=255)
    band, mb = painted(arr(img), [(0.16, 0.14, 0.13), (0.24, 0.21, 0.19), (0.33, 0.30, 0.27)], "band", 0.0, 0.7, 5)
    band = band*np.clip(0.6 + 0.8*small(blur(arr(img), 1)), 0, 1)[..., None]
    over(c, band*(0.75 + 0.5*(flask.mean(axis=2) > 0.38))[..., None], mb & mf)
    for k in range(13): dab(c, 59, 85 + k, (0.62, 0.58, 0.51)); dab(c, 68, 85 + k, (0.62, 0.58, 0.51))
    for k in range(8): dab(c, 60 + k, 89 + k//2, (0.62, 0.58, 0.51))    # Hagalaz on the strap
    outlined(c, (0.05, 0.05, 0.06))
    return image(c)


# ---------------------------------------------------------------- output

def finish(img):
    return img if img.size == (OUT, OUT) else img.resize((OUT, OUT), Image.LANCZOS)


def contact_sheet(icons):
    names = list(icons)
    pad = 16
    cell = OUT + pad
    w = pad + len(names) * cell
    rows = []
    for bg in ((34, 32, 30), (196, 190, 178)):
        row = Image.new("RGBA", (w, cell + 64 + pad), bg + (255,))
        for i, n in enumerate(names):
            x = pad + i * cell
            row.alpha_composite(icons[n], (x, pad))
            thumb = icons[n].resize((44, 44), Image.BILINEAR)     # about the HUD size
            row.alpha_composite(thumb, (x + (OUT - 44) // 2, pad + OUT + 8))
        rows.append(row)
    sheet = Image.new("RGBA", (w, sum(r.height for r in rows)))
    y = 0
    for r in rows:
        sheet.alpha_composite(r, (0, y))
        y += r.height
    return sheet


def main():
    os.makedirs(ICON_DIR, exist_ok=True)
    icons = {
        "se_veil_t1": finish(veil(1)),
        "se_veil_t2": finish(veil(2)),
        "se_veil_t3": finish(veil(3)),
        "se_veil_broken": finish(broken()),
        "se_veil_cooldown": finish(cooldown()),
    }
    for name, img in icons.items():
        path = os.path.join(ICON_DIR, name + ".png")
        img.save(path, optimize=True)
        print(f"{path}  {os.path.getsize(path)} bytes")
    contact_sheet(icons).save(PREVIEW, optimize=True)
    print(PREVIEW)


if __name__ == "__main__":
    main()
