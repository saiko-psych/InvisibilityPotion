"""Procedural pixel textures in the manner of Valheim's: few, large, hard-edged texels with a painted light-to-dark ramp.

Pure numpy (no bpy), deterministic: the seed is the CRC32 of the texture name, so a texture only changes when its recipe does.
Arrays are (height, width, 3) floats 0..1 in sRGB, with a fourth channel (0 or 1) for cut-out foliage, row 0 = bottom (v = 0), as Blender and Unity address them.
Every texture tiles horizontally; everything except `glass`, `disc` and decorated bands also tiles vertically.

Texel size: a vanilla item stand shows about 20 texels across its face (docs/screenshots/bottles-on-serving-tray.jpg), so
props use about 10-14 mm per texel at in-game size; the goggles, worn next to the eyes, about 4 mm.
"""
import struct
import zlib

import numpy as np


def rng_for(name):
    return np.random.default_rng(zlib.crc32(name.encode()))


def noise(rng, h, w, cells):
    """Sum of value-noise octaves, tileable in both directions, 0..1. cells: (rows, columns) of each octave's grid."""
    out, amp, total = np.zeros((h, w)), 1.0, 0.0
    for cy, cx in cells:
        cy, cx = max(1, int(cy)), max(1, int(cx))
        g = rng.random((cy, cx))
        y, x = np.linspace(0, cy, h, endpoint=False), np.linspace(0, cx, w, endpoint=False)
        yi, xi = y.astype(int), x.astype(int)
        fy, fx = (y - yi)[:, None], (x - xi)[None, :]
        a, b = g[yi][:, xi], g[yi][:, (xi + 1) % cx]
        c, d = g[(yi + 1) % cy][:, xi], g[(yi + 1) % cy][:, (xi + 1) % cx]
        out += amp*((a*(1 - fx) + b*fx)*(1 - fy) + (c*(1 - fx) + d*fx)*fy)
        total += amp
        amp *= 0.6
    return out/total


def ramp(t, colours, steps=9):
    """Posterise t (0..1) to `steps` levels and map it onto the colour ramp (dark to light)."""
    t = np.clip(np.floor(np.clip(t, 0, 0.999)*steps)/(steps - 1), 0, 1)*(len(colours) - 1)
    i = np.minimum(t.astype(int), len(colours) - 2)
    f = (t - i)[..., None]
    c = np.array(colours, float)
    return c[i]*(1 - f) + c[i + 1]*f


def grid(h, w):
    """(v, u): 0..1 texel-centre coordinates."""
    return ((np.arange(h) + 0.5)/h)[:, None]*np.ones((1, w)), np.ones((h, 1))*((np.arange(w) + 0.5)/w)[None]


def blotch(rng, h, w):
    return noise(rng, h, w, [(h/7, w/9), (h/3.4, w/4), (h/1.7, w/2)])


def paint(name, kind, h, w, colours, **opt):
    """One texture. Kinds: glass, wood (grain along u), leather, cork, metal, silver, twine, fur, stone, plain, disc (lens or brew)."""
    rng = rng_for(name)
    v, u = grid(h, w)
    n, g = blotch(rng, h, w), rng.random((h, w))
    if kind == "glass":                    # thick dark bottom, light shoulder, cloudy
        t = 0.20 + 0.42*v + 0.62*(n - 0.5) + 0.10*(g - 0.5) + 0.22*np.exp(-((v - 0.62)/0.07)**2)*(n > 0.45)
    elif kind == "wood":
        s = noise(rng, h, w, [(h/2.5, 3), (h/1.4, 6)])
        t = 0.48 + 0.95*(s - 0.5) + 0.35*(n - 0.5) + 0.10*(g - 0.5)
    elif kind == "metal":                  # hammered: broad dents, worn light edges at the top and bottom of the tile
        t = 0.42 + 0.75*(n - 0.5) + 0.22*(g - 0.5) + opt.get("edge", 0.22)*(np.abs(v - 0.5) > 0.5 - 1.2/h)
    elif kind == "silver":                 # polished high spots over dark tarnish, bright worn edges
        b = noise(rng, h, w, [(h/6, w/8), (h/3, w/4)])
        t = 0.50 + 1.25*(b - 0.5) + 0.08*(g - 0.5) + 0.30*(v > 1 - 1.3/h) - 0.35*(v < 1.3/h)
    elif kind == "twine":                  # diagonal strands
        x, y = np.meshgrid(np.arange(w), np.arange(h))
        t = 0.42 + 0.35*((x + y) % 3 == 0) - 0.25*((x + y) % 3 == 1) + 0.35*(n - 0.5)
    elif kind == "fur":                    # vertical strands, light tips
        s = noise(rng, h, w, [(2, w/1.5), (3, w/3)])
        t = 0.20 + 0.45*v + 0.75*(s - 0.5) + 0.15*(g - 0.5)
    elif kind == "leather":
        t = 0.45 + 0.75*(n - 0.5) + 0.22*(g - 0.5) - 0.25*(np.abs(v - 0.5) > 0.5 - 0.9/h)
    elif kind == "disc":                   # seen from the front, uv = 0.5 + 0.5*(cos, sin)
        r = np.hypot(u - 0.5, v - 0.5)*2
        a = np.arctan2(v - 0.5, u - 0.5)
        t = 0.50 + 0.55*(n - 0.5) - opt.get("rim", 0.45)*np.clip(r - 0.62, 0, 1)/0.38
        if opt.get("light"):               # light gathers low in the lens, a small glint high on the left
            t += 0.32*np.exp(-(((v - 0.30)/0.22)**2 + ((u - 0.52)/0.30)**2)) + 0.45*((np.abs(u - 0.31) + np.abs(v - 0.71)) < 0.075)
        if opt.get("swirl"):               # stirred brew: spiral arms of lighter foam
            arm = np.cos(opt["swirl"]*(a + 5.2*r))
            t += 0.30*(arm > 0.78)*(r < 0.86)*(r > 0.10) + 0.28*(r > 0.88)*(n > 0.42)
    else:                                  # cork, stone, plain
        t = 0.48 + 0.80*(n - 0.5) + 0.24*(g - 0.5)
    return np.clip(ramp(t, colours, opt.get("steps", 9)), 0, 1)


# Runes as strokes ((x0, y0), (x1, y1)) in a unit box -1..1.
RUNES = {
    "hagalaz": [((-0.5, -1), (-0.5, 1)), ((0.5, -1), (0.5, 1)), ((-0.5, 0.4), (0.5, -0.4))],
    "ansuz":   [((-0.45, -1), (-0.45, 1)), ((-0.45, 1), (0.6, 0.4)), ((-0.45, 0.35), (0.6, -0.25))],
    "laguz":   [((-0.3, -1), (-0.3, 1)), ((-0.3, 1), (0.5, 0.35))],
    "algiz":   [((0, -1), (0, 1)), ((0, 0.1), (-0.7, 0.9)), ((0, 0.1), (0.7, 0.9))],
    "othala":  [((-0.7, -1), (0.55, 0.3)), ((0.7, -1), (-0.55, 0.3)), ((-0.55, 0.3), (0, 0.95)), ((0.55, 0.3), (0, 0.95))],
}


def rune(img, which, cu, cv, size, colour, lit=None, thick=1):
    """Draw a rune centred at (cu, cv) (0..1), `size` texels from its centre to its top. lit: colour of the lower edge highlight."""
    h, w = img.shape[:2]
    dots = set()
    for (x0, y0), (x1, y1) in RUNES[which]:
        for k in range(8*size + 1):
            f = k/(8*size)
            x, y = int(np.floor(cu*w + (x0 + (x1 - x0)*f)*size)), int(np.floor(cv*h + (y0 + (y1 - y0)*f)*size))
            dots.update((x + d, y) for d in range(thick))
    if lit is not None:
        for x, y in dots:
            if 0 <= y - 1 < h: img[y - 1, x % w] = lit
    for x, y in dots:
        if 0 <= y < h: img[y, x % w] = colour
    return img


def stitches(img, rows, colour, step=4, length=2):
    for r in rows:
        for x in range(img.shape[1]):
            if x % step < length: img[r, x] = colour
    return img


def cracks(name, h, w, colours, width=0.035, cells=(4, 5), cover=0.55):
    """Emission map: thin glowing cracks along the contour of a noise field, black elsewhere, only where `cover` allows."""
    rng = rng_for(name)
    a, b = noise(rng, h, w, [cells, (cells[0]*2, cells[1]*2)]), noise(rng, h, w, [(2, 3)])
    d = np.abs(a - 0.5)/width
    heat = np.clip(1 - d, 0, 1)*(b > 1 - cover)
    return ramp(heat, [(0, 0, 0)] + list(colours), 6)*(heat > 0.02)[..., None]


# ---------------------------------------------------------------- foliage cards: the leaf shape is in the alpha channel
# The colour also fills the cut-away texels, so mip levels do not darken the edges.

def cut(rgb, mask):
    return np.dstack([rgb, mask.astype(float)])


def lichen(name, size, count, colours):
    """`count` lobed rosettes side by side, seen from the front: ragged pale rim, darker middle, a few holes."""
    rng = rng_for(name)
    out = []
    for k in range(count):
        v, u = grid(size, size)
        r, a = np.hypot(u - 0.5, v - 0.5)*2, np.arctan2(v - 0.5, u - 0.5)
        n = noise(rng, size, size, [(4, 4), (9, 9)])
        lobes = 0.70 + 0.13*np.sin(a*(5 + k) + rng.uniform(0, 6)) + 0.08*np.sin(a*(9 + 2*k) + rng.uniform(0, 6)) + 0.50*(n - 0.5)
        mask = (r < lobes) & ~((n < 0.30) & (r > 0.22))
        rim = np.clip(1 - (lobes - r)/0.28, 0, 1)
        t = 0.26 + 0.42*rim + 0.55*(n - 0.5) + 0.14*(rng.random((size, size)) - 0.5) + 0.12*(v - 0.5)
        out.append(cut(ramp(t, colours), mask))
    return np.concatenate(out, axis=1)


def beard(name, h, w, count, colours):
    """`count` hanging tufts of beard lichen side by side: wandering threads from the top edge down, paler towards the ends."""
    rng = rng_for(name)
    img = np.zeros((h, w*count, 4)); y = np.arange(h)[::-1]/h                 # y: 0 at the top edge
    img[..., :3] = ramp(np.repeat((0.25 + 0.55*y)[:, None], w*count, 1), colours)
    for k in range(count):
        for s in range(int(w*0.75)):
            x = w*(0.5 + (rng.random() - 0.5)*0.75)
            length = h*rng.uniform(0.45, 1.0)*(1 - 0.75*abs(x/w - 0.5)); shade = rng.uniform(-0.16, 0.16); drift = (x/w - 0.5)*0.10
            for i in range(int(length)):
                x += drift + rng.uniform(-0.45, 0.45)
                xi = int(np.clip(x, 0, w - 1)); f = i/h
                img[h - 1 - i, k*w + xi] = [*ramp(np.array([[0.22 + 0.62*f + shade]]), colours)[0, 0], 1]
                if rng.random() < 0.35 and i < length*0.6 and xi + 1 < w: img[h - 1 - i, k*w + xi + 1] = [*ramp(np.array([[0.16 + 0.5*f + shade]]), colours)[0, 0], 1]
    return img


def leaf(name, h, w, colours, widest=0.35, point=0.9, vein=0.18):
    """One blade, base at the bottom: `widest` = height of its widest part, a lighter mid rib, darker edges."""
    rng = rng_for(name)
    v, u = grid(h, w)
    x = np.abs(u - 0.5)*2
    half = np.where(v < widest, 0.45 + 0.55*np.sin(v/widest*np.pi/2), np.clip((1 - v)/(1 - widest), 0, 1)**point)
    n = noise(rng, h, w, [(h/5, 2), (h/2.5, w/2)])
    t = 0.38 + 0.18*v + vein*(x < 1.6/w) - 0.18*(x > half - 2.0/w) + 0.55*(n - 0.5) + 0.12*(u - 0.5)
    return cut(ramp(t, colours), x <= half + 0.10*(n - 0.5))


def frond(name, h, w, colours, pairs, tip=None, fwd=0.55):
    """Fern frond, base at the bottom: `pairs` of leaflets sweeping forward from the rib. tip: optional ramp for the outer 40 %."""
    rng = rng_for(name)
    v, u = grid(h, w)
    x = np.abs(u - 0.5)*2
    env = np.clip(np.sin(np.clip(v*1.05 + 0.10, 0, 1)*np.pi)**0.75, 0, 1)*(1 - 0.35*v)      # outline: narrow foot, long point
    s = v*pairs - x*fwd*pairs*w/h + 0.35*(u > 0.5)                                    # leaflets alternate left and right
    phase, idx = s - np.floor(s), np.floor(s).astype(int)
    jitter = rng.uniform(0.82, 1.08, 4*pairs)[(idx + pairs + (u > 0.5)*2*pairs) % (4*pairs)]
    reach = x/np.maximum(env*jitter, 1e-3)
    blade = (reach < 1) & (phase < 0.80 - 0.45*reach**1.6)
    rib = (x < 1.3/w) & (v < 0.985)
    n = noise(rng, h, w, [(h/6, w/6), (h/2.5, w/2.5)])
    t = 0.26 + 0.40*phase + 0.22*reach + 0.45*(n - 0.5)
    rgb = ramp(np.where(rib, 0.62, t), colours)
    if tip is not None:
        burnt = v + 0.35*(n - 0.5) + 0.12*x > 0.60
        rgb = np.where(burnt[..., None], ramp(t + 0.12, tip), rgb)
    return cut(rgb, blade | rib)


def write_png(path, img):
    """8-bit RGB or RGBA PNG, no library needed; img row 0 is the bottom row."""
    px = (np.clip(img, 0, 1)*255 + 0.5).astype(np.uint8)[::-1]
    h, w = px.shape[:2]
    raw = b"".join(b"\0" + px[y].tobytes() for y in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6 if img.shape[2] == 4 else 2, 0, 0, 0)) +
                chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
