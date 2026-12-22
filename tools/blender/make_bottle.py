"""Procedural veil-mead flasks (finished meads), 3 tiers, v6: rounded hand-made shapes with pixel textures (0.5.0 look).
Run from the repo root: blender -b --python tools/blender/make_bottle.py     (IP_RENDER=CYCLES without a display)
Icon mode: blender -b --python tools/blender/make_bottle.py -- --icon
  renders only the tier III flask on a dark radial gradient at 256x256 into InvisibilityPotion/Package/icon.png
  (the Thunderstore package icon); no FBX export, no preview.

Tier I   Faint Veil   dumpy hand-blown green flask in a twine sling, cork
Tier II  Deep Veil    blue-glazed stoneware jug over raw clay, iron collar, stitched leather strap with a branded Hagalaz rune
Tier III Shadow Veil  dark violet flask held by a cage of tarnished silver, runes cut into the belt (Ansuz in front), silver stopper
Each FBX: the flask mesh (pivot at the base), a `mist_tN` mesh whose material only carries the tier colour of the cork wisp
(its renderer is disabled), empties `MistAnchor` and `attach` (neck, the grip point VisEquipment looks for). Front = -Y.
"""
import math, os, random, sys
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from common import OUT, HERE, Builder, r_at, empty, export_fbx, tri_count, write_log, reset, texture, \
    ground, ruler, light, camera, world, render
from textures import paint, rune, stitches

PREVIEW = os.path.join(HERE, "preview-bottles-v6.png")
ICON_MODE = "--icon" in (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
ICON = os.path.join(HERE, "..", "..", "InvisibilityPotion", "Package", "icon.png")
ICON_SIZE = 256
ICON_INNER = (0.16, 0.12, 0.22)   # gradient centre colour (dim violet behind the flask)
ICON_OUTER = (0.02, 0.02, 0.03)   # gradient edge colour

# ==== KNOBS (lengths in metres; the game shows bottles at x2..x2.4, see Items/ModelScale.Core.cs) ====
SEED = 11
SMOOTH = 52              # degrees: rounder edges are shaded smooth
DENSITY = 170            # texels per metre for straps, twine and projected faces (about 12 mm per texel in game)

# name -> (colour RGBA: preview and wisp tint only, roughness, metallic, emission). The look comes from the textures below.
MATS = {
    "bottle_glass_t1":  ((0.10, 0.19, 0.07, 1), 0.45, 0.0, 0.0),
    "bottle_glass_t2":  ((0.07, 0.12, 0.20, 1), 0.55, 0.0, 0.0),
    "bottle_glass_t3":  ((0.12, 0.05, 0.16, 1), 0.35, 0.0, 0.0),
    "bottle_cork":      ((0.30, 0.18, 0.09, 1), 0.95, 0.0, 0.0),
    "bottle_twine":     ((0.28, 0.20, 0.10, 1), 0.95, 0.0, 0.0),
    "bottle_iron":      ((0.09, 0.09, 0.09, 1), 0.6, 0.0, 0.0),
    "bottle_leather":   ((0.13, 0.07, 0.03, 1), 0.9, 0.0, 0.0),
    "bottle_silver":    ((0.40, 0.40, 0.42, 1), 0.5, 0.0, 0.0),
    "bottle_silver_belt": ((0.40, 0.40, 0.42, 1), 0.5, 0.0, 0.0),
    "bottle_mist_t1":   ((0.337, 0.561, 0.262, 1), 0.9, 0.0, 0.0),     # wisp colours as before (v5: glass colour x 2.2)
    "bottle_mist_t2":   ((0.198, 0.330, 0.550, 1), 0.9, 0.0, 0.0),
    "bottle_mist_t3":   ((0.486, 0.262, 0.561, 1), 0.9, 0.0, 0.0),
}

# Colour ramps, dark to light, sRGB
GREEN = [(0.09, 0.13, 0.08), (0.15, 0.22, 0.11), (0.23, 0.33, 0.16), (0.36, 0.45, 0.24), (0.52, 0.59, 0.36)]
BLUE = [(0.09, 0.12, 0.17), (0.14, 0.20, 0.27), (0.21, 0.29, 0.38), (0.31, 0.40, 0.48), (0.47, 0.55, 0.59)]
CLAY = [(0.22, 0.15, 0.11), (0.34, 0.24, 0.17), (0.46, 0.34, 0.25), (0.57, 0.45, 0.34)]
VIOLET = [(0.11, 0.06, 0.14), (0.18, 0.09, 0.21), (0.27, 0.15, 0.31), (0.39, 0.24, 0.43), (0.56, 0.41, 0.58)]
CORK = [(0.30, 0.19, 0.11), (0.46, 0.31, 0.18), (0.60, 0.44, 0.27), (0.70, 0.56, 0.38)]
TWINE = [(0.26, 0.19, 0.11), (0.45, 0.35, 0.21), (0.62, 0.52, 0.35)]
IRON = [(0.12, 0.12, 0.13), (0.21, 0.21, 0.21), (0.32, 0.31, 0.30), (0.46, 0.44, 0.41)]
LEATHER = [(0.17, 0.10, 0.06), (0.27, 0.17, 0.10), (0.39, 0.26, 0.15), (0.50, 0.35, 0.22)]
SILVER = [(0.13, 0.13, 0.15), (0.23, 0.23, 0.25), (0.34, 0.34, 0.36), (0.47, 0.47, 0.47), (0.64, 0.63, 0.60)]


def textures():
    import numpy as np
    texture("bottle_glass_t1", paint("bottle_glass_t1", "glass", 24, 44, GREEN))
    # tier II: the glaze ran down over the raw clay and stopped in an uneven dark edge
    h, w = 30, 52
    jug, clay = paint("bottle_glass_t2", "glass", h, w, BLUE), paint("bottle_clay", "stone", h, w, CLAY)
    drip = [random.Random(4).randrange(3) for _ in range(w)]
    for x in range(w):
        e = int(h*0.27 + 1.4*math.sin(2*math.pi*x/w*3 + 2) + drip[x])
        jug[:e, x] = clay[:e, x]; jug[e, x] = np.array(BLUE[0])
    texture("bottle_glass_t2", jug)
    texture("bottle_glass_t3", paint("bottle_glass_t3", "glass", 32, 52, VIOLET))
    texture("bottle_cork", paint("bottle_cork", "cork", 8, 16, CORK), DENSITY)
    texture("bottle_twine", paint("bottle_twine", "twine", 6, 24, TWINE), DENSITY*2)
    texture("bottle_iron", paint("bottle_iron", "metal", 8, 28, IRON), DENSITY)
    strap = stitches(paint("bottle_leather", "leather", 14, 108, LEATHER), (1, -2), (0.62, 0.52, 0.35))
    texture("bottle_leather", rune(strap, "hagalaz", 0.75, 0.5, 4, (0.09, 0.05, 0.03), None, 2), DENSITY)
    texture("bottle_silver", paint("bottle_silver", "silver", 9, 32, SILVER), DENSITY*0.75)
    belt = paint("bottle_silver_belt", "silver", 14, 108, SILVER)
    for r, u in (("ansuz", 0.75), ("laguz", 0.62), ("algiz", 0.88), ("hagalaz", 0.49), ("othala", 0.36), ("laguz", 0.23), ("algiz", 0.10)):
        rune(belt, r, u, 0.5, 5, (0.10, 0.08, 0.11), None, 2 if r == "ansuz" else 1)
    texture("bottle_silver_belt", belt, DENSITY)


# Per tier: (radius, height) profiles, bottom -> top.
TIERS = {
 "t1": dict(segs=12, height=0.156, attach_z=0.114, wobble=0.012, glass=[
        (0.000, 0.000), (0.030, 0.000), (0.045, 0.006), (0.053, 0.030), (0.050, 0.058), (0.036, 0.082), (0.019, 0.098),
        (0.0145, 0.108), (0.0150, 0.124), (0.0195, 0.129), (0.0185, 0.136), (0.012, 0.136)]),
 "t2": dict(segs=14, height=0.213, attach_z=0.168, wobble=0.008, glass=[
        (0.000, 0.000), (0.042, 0.000), (0.052, 0.006), (0.060, 0.045), (0.061, 0.085), (0.050, 0.122), (0.030, 0.146),
        (0.0195, 0.158), (0.0185, 0.180), (0.0245, 0.188), (0.0235, 0.197), (0.016, 0.197)]),
 "t3": dict(segs=14, height=0.246, attach_z=0.160, wobble=0.004, glass=[
        (0.000, 0.004), (0.034, 0.004), (0.050, 0.018), (0.061, 0.052), (0.058, 0.092), (0.042, 0.124), (0.024, 0.143),
        (0.0170, 0.156), (0.0165, 0.196), (0.0225, 0.204), (0.0215, 0.212), (0.012, 0.212)]),
}
# =============================================================================

scene = reset()
textures()


def along(prof, angle, z0, z1, off, n):
    """n+1 points on the flask at `angle`, from height z0 to z1, `off` metres off the surface."""
    out = []
    for i in range(n + 1):
        z = z0 + (z1 - z0)*i/n; r = r_at(prof[1:], z) + off
        out.append(Vector((r*math.cos(angle), r*math.sin(angle), z)))
    return out


def hoop(B, m, z0, z1, r, bulge, segs, wobble=0.0, rng=None):
    """Closed band around the axis with a rounded face."""
    B.lathe([(r - 0.003, z0), (r + bulge, z0 + (z1 - z0)*0.12), (r + bulge*1.15, (z0 + z1)/2), (r + bulge, z1 - (z1 - z0)*0.12),
             (r - 0.003, z1)], m, segs, rng=rng, wobble=wobble)


def tier1(B, t, rng):
    g = t["glass"]
    B.lathe([(0.0135, 0.130), (0.0155, 0.143), (0.0170, 0.152), (0.0145, 0.156), (0, 0.156)], "bottle_cork", 9, rng=rng, wobble=0.04)
    for z in (0.1035, 0.1095, 0.1155):                                      # twine round the neck
        hoop(B, "bottle_twine", z - 0.0035, z + 0.0035, r_at(g[1:], z) - 0.0002, 0.0026, 9, 0.03, rng)
    hoop(B, "bottle_twine", 0.036, 0.0425, 0.0530, 0.0022, 12, 0.01, rng)   # sling: belt, six risers
    for k in range(6):
        B.tube(along(g, k*math.pi/3 + 0.30, 0.039, 0.103, 0.0012, 6), [0.0024]*7, 5, "bottle_twine")


def tier2(B, t, rng):
    B.lathe([(0.0175, 0.190), (0.0185, 0.208), (0.0160, 0.213), (0, 0.213)], "bottle_cork", 9, rng=rng, wobble=0.04)
    hoop(B, "bottle_iron", 0.158, 0.178, 0.0195, 0.0032, 10, 0.01, rng)
    B.lathe([(0.0590, 0.050), (0.0632, 0.052), (0.0642, 0.069), (0.0638, 0.086), (0.0590, 0.088)], "bottle_leather", 14, rng=rng, wobble=0.004)


def tier3(B, t, rng):
    g = t["glass"]
    B.lathe([(0, 0), (0.043, 0), (0.047, 0.003), (0.0525, 0.014), (0.0555, 0.024), (0.050, 0.026)], "bottle_silver", 14, rng=rng, wobble=0.006)
    B.lathe([(0.0590, 0.055), (0.0632, 0.057), (0.0638, 0.073), (0.0625, 0.089), (0.0570, 0.091)], "bottle_silver_belt", 14)
    hoop(B, "bottle_silver", 0.150, 0.170, 0.0178, 0.0036, 10, 0.008, rng)
    for k in range(4):                                                     # cage straps
        a = k*math.pi/2 + math.pi/4
        B.tube(along(g, a, 0.022, 0.058, 0.0018, 3), [0.0040]*4, 5, "bottle_silver")
        B.tube(along(g, a, 0.088, 0.152, 0.0014, 5), [0.0042, 0.0040, 0.0038, 0.0036, 0.0034, 0.0034], 5, "bottle_silver")
    B.lathe([(0.0165, 0.208), (0.0205, 0.214), (0.0215, 0.222), (0.0150, 0.234), (0.0060, 0.246), (0, 0.246)], "bottle_silver", 9, rng=rng, wobble=0.02)


PARTS = {"t1": tier1, "t2": tier2, "t3": tier3}


def make(tier, idx, t):
    rng = random.Random(SEED + idx)
    B = Builder(MATS)
    B.lathe(t["glass"], f"bottle_glass_{tier}", t["segs"], 0.012 if tier != "t3" else 0.0, rng, wobble=t["wobble"])
    PARTS[tier](B, t, rng)
    ob = B.finish("bottle_" + tier, smooth=SMOOTH)
    M = Builder(MATS)
    M.octa((0, 0, 0.05), 0.012, f"bottle_mist_{tier}")          # colour carrier for ModelPrefabs.AddMist, never rendered
    mist = M.finish("mist_" + tier); mist.hide_render = True
    mist.parent = ob
    empty("MistAnchor", (0, 0, 0.05), ob, 0.01)
    empty("attach", (0, 0, t["attach_z"]), ob, 0.01)
    return ob


def render_icon(ob):
    """Tier III flask alone, transparent film, then composited over a radial gradient with numpy (bundled with Blender)."""
    import numpy as np
    light("key", 'AREA', (0.6, -0.8, 0.7), 14, (1.0, 0.78, 0.55), 0.6, (0, 0, 0.13))
    light("fill", 'AREA', (-0.8, -0.6, 0.3), 4, (0.65, 0.75, 1.0), 1.0, (0, 0, 0.13))
    light("rim", 'AREA', (0.0, 0.9, 0.6), 16, (0.85, 0.7, 1.0), 0.6, (0, 0, 0.13))
    camera((0, -0.62, 0.17), (0, 0, 0.123), 70)
    world((0.05, 0.05, 0.06, 1))
    bpy.context.scene.render.film_transparent = True
    render("icon_raw.png", res=(ICON_SIZE, ICON_SIZE))
    img = bpy.data.images.load(os.path.join(OUT, "icon_raw.png"))
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.clip(np.hypot((xx - w/2)/(w/2), (yy - h*0.55)/(h/2)) / 1.1, 0, 1)[..., None]
    bg = np.array(ICON_INNER)*(1 - r) + np.array(ICON_OUTER)*r
    a = px[..., 3:4]
    out = np.concatenate([px[..., :3]*a + bg*(1 - a), np.ones_like(a)], axis=2)   # pixels are straight alpha
    icon = bpy.data.images.new("icon", w, h, alpha=True)
    icon.pixels[:] = out.ravel()
    icon.filepath_raw = os.path.abspath(ICON)
    icon.file_format = 'PNG'
    icon.save()
    print(f"ICON written: {os.path.abspath(ICON)} ({w}x{h})")


bottles = {}
for i, (k, t) in enumerate(TIERS.items()):
    if ICON_MODE and k != "t3": continue
    bottles[k] = make(k, i, t)

if ICON_MODE:
    render_icon(bottles["t3"])
    sys.exit(0)

log = []
for k, ob in bottles.items():
    hz = max(v.co.z for v in ob.data.vertices)
    log.append(f"TRIS bottle_{k}: {tri_count(ob)} (incl. 8-tri colour carrier)  height {hz:.3f} m")
    export_fbx(os.path.join(OUT, f"bottle_{k}.fbx"), ob)
write_log("bottles", log)

# ---- preview scene ----
for i, ob in enumerate(bottles.values()):
    ob.location = ((i-1)*0.17, 0, 0)
ground(2.0, (0.10, 0.065, 0.04, 1), 0.85)
ruler((0.275, 0.10, 0), height=0.3, band=0.05, r=0.006)        # 0.3 m in 0.05 m bands
tgt = (0, 0, 0.11)
light("key", 'AREA', (0.8, -0.8, 0.8), 26, (1.0, 0.86, 0.68), 0.5, tgt)
light("fill", 'AREA', (-1.0, -0.6, 0.4), 7, (0.65, 0.75, 1.0), 1.0, tgt)
light("rim", 'AREA', (0.0, 1.0, 0.7), 10, (1.0, 0.85, 0.7), 0.6, tgt)
camera((0, -1.35, 0.30), (0.02, 0, 0.105), 88)
world((0.13, 0.14, 0.16, 1))
render("preview-bottles.png", PREVIEW, "bottles.blend")
