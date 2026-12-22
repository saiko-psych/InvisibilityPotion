"""Procedural low-poly mead bases (unfermented veil mead), 3 tiers, v3: rounded shapes with pixel textures (0.5.0 look).
Run from the repo root: blender -b --python tools/blender/make_bowl.py

A shallow carved wooden bowl in the manner of Valheim's vanilla mead bases, about 70 % full of a murky, opaque brew in the
tier's hue (dull, no mist, no glow). The stirred swirl and the foam at the wall are painted into the brew texture.
Tier I   Faint Veil   rough pale bowl, uneven rim, twine binding under the rim, moss-green brew
Tier II  Deep Veil    rounder bowl with a stitched leather binding, steel-blue brew
Tier III Shadow Veil  dark bog-oak bowl with a tarnished silver rim, runes cut into it, dark violet brew
Each FBX: one mesh (pivot at the base centre) and an `attach` empty on the rim (grip point, +X side).
"""
import math, os, random, sys
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import OUT, HERE, Builder, empty, export_fbx, tri_count, write_log, reset, texture, \
    ground, ruler, light, camera, world, render
from textures import paint, rune, stitches

PREVIEW = os.path.join(HERE, "preview-bowls-v3.png")

# ==== KNOBS (lengths in metres; the game shows bowls at x3, see Items/ModelScale.Core.cs) ====
SEED = 3
FILL = 0.72              # brew level as a fraction of the inner depth
SMOOTH = 50              # degrees: rounder edges are shaded smooth
DENSITY = 240            # texels per metre (about 12 mm per texel in game)
SEGS = 14

# name -> (colour RGBA, preview only, roughness, metallic, emission). The look comes from the textures.
MATS = {
    "bowl_wood_t1":    ((0.36, 0.26, 0.16, 1), 0.9, 0.0, 0.0),
    "bowl_wood_t2":    ((0.30, 0.20, 0.12, 1), 0.85, 0.0, 0.0),
    "bowl_wood_t3":    ((0.12, 0.08, 0.055, 1), 0.8, 0.0, 0.0),
    "bowl_brew_t1":    ((0.15, 0.19, 0.075, 1), 0.6, 0.0, 0.0),
    "bowl_brew_t2":    ((0.085, 0.125, 0.20, 1), 0.6, 0.0, 0.0),
    "bowl_brew_t3":    ((0.10, 0.055, 0.14, 1), 0.6, 0.0, 0.0),
    "bowl_twine":      ((0.28, 0.20, 0.10, 1), 0.95, 0.0, 0.0),
    "bowl_leather":    ((0.13, 0.07, 0.03, 1), 0.9, 0.0, 0.0),
    "bowl_silver":     ((0.40, 0.40, 0.42, 1), 0.5, 0.0, 0.0),
}

# Colour ramps, dark to light, sRGB
WOOD = {"t1": [(0.31, 0.22, 0.14), (0.45, 0.34, 0.22), (0.58, 0.46, 0.31), (0.68, 0.56, 0.40)],
        "t2": [(0.24, 0.16, 0.10), (0.37, 0.25, 0.16), (0.50, 0.35, 0.23), (0.60, 0.45, 0.31)],
        "t3": [(0.12, 0.09, 0.08), (0.20, 0.15, 0.12), (0.29, 0.22, 0.17), (0.39, 0.30, 0.24)]}
BREW = {"t1": [(0.16, 0.19, 0.09), (0.26, 0.30, 0.14), (0.38, 0.42, 0.22), (0.55, 0.57, 0.36)],
        "t2": [(0.12, 0.16, 0.22), (0.19, 0.26, 0.34), (0.29, 0.38, 0.47), (0.46, 0.54, 0.60)],
        "t3": [(0.13, 0.08, 0.17), (0.22, 0.13, 0.27), (0.34, 0.22, 0.39), (0.52, 0.39, 0.55)]}
TWINE = [(0.26, 0.19, 0.11), (0.45, 0.35, 0.21), (0.62, 0.52, 0.35)]
LEATHER = [(0.13, 0.08, 0.05), (0.20, 0.13, 0.08), (0.29, 0.19, 0.12), (0.38, 0.26, 0.17)]
SILVER = [(0.13, 0.13, 0.15), (0.23, 0.23, 0.25), (0.34, 0.34, 0.36), (0.47, 0.47, 0.47), (0.64, 0.63, 0.60)]


def textures():
    for t in ("t1", "t2", "t3"):
        texture(f"bowl_wood_{t}", paint(f"bowl_wood_{t}", "wood", 26, 48, WOOD[t]), DENSITY)
        texture(f"bowl_brew_{t}", paint(f"bowl_brew_{t}", "disc", 30, 30, BREW[t], rim=0.15, swirl=2), DENSITY)
    texture("bowl_twine", paint("bowl_twine", "twine", 6, 24, TWINE), DENSITY*1.6)
    texture("bowl_leather", stitches(paint("bowl_leather", "leather", 8, 104, LEATHER), (1, -2), (0.62, 0.52, 0.35)), DENSITY)
    rim = paint("bowl_silver", "silver", 18, 112, SILVER)
    for k, r in enumerate(("ansuz", "laguz", "hagalaz", "algiz", "othala")*2):
        rune(rim, r, (k + 0.5)/10, 5.5/18, 3, (0.10, 0.08, 0.11))
    texture("bowl_silver", rim, DENSITY)


# Profile: (radius, height) from the bottom centre over the outside to the rim, then down the inside.
PROFILE = [(0.000, 0.000), (0.034, 0.000), (0.040, 0.003), (0.055, 0.017), (0.066, 0.036), (0.0705, 0.054), (0.0695, 0.0615),
           (0.0645, 0.0635), (0.0605, 0.0600), (0.0580, 0.050), (0.0490, 0.030), (0.0300, 0.016), (0.000, 0.014)]
RIM, INNER = 7, 8
TIERS = {"t1": dict(wobble=0.022, z_jitter=0.0022), "t2": dict(wobble=0.009, z_jitter=0.0008), "t3": dict(wobble=0.004, z_jitter=0.0)}
# =============================================================================

scene = reset()
textures()


def brew_level(t):
    top, bottom = PROFILE[INNER][1], PROFILE[-1][1]
    z = bottom + FILL*(top - bottom)
    for (r0, z0), (r1, z1) in zip(PROFILE[INNER:], PROFILE[INNER + 1:]):
        if z1 <= z <= z0: return z, r1 + (r0 - r1)*(z - z1)/(z0 - z1)
    raise ValueError("fill level outside the bowl")


def make(tier, idx, t):
    rng = random.Random(SEED + idx)
    B = Builder(MATS)
    wood = f"bowl_wood_{tier}"
    B.lathe(PROFILE, wood, SEGS, rng=rng, wobble=t["wobble"], z_jitter=t["z_jitter"])
    if tier == "t1":                                             # twine wound three times under the rim
        for z in (0.0395, 0.0440, 0.0485):
            r = 0.0672 + (z - 0.0395)*0.27
            B.lathe([(r - 0.003, z - 0.0027), (r + 0.0021, z), (r - 0.003, z + 0.0027)], "bowl_twine", SEGS, rng=rng, wobble=0.012)
    if tier == "t2":                                             # leather binding
        B.lathe([(0.0640, 0.0375), (0.0688, 0.0385), (0.0722, 0.0465), (0.0732, 0.0560), (0.0690, 0.0575)], "bowl_leather", SEGS, rng=rng, wobble=0.005)
    if tier == "t3":                                             # silver rim folded over the edge
        B.lathe([(0.0660, 0.0425), (0.0700, 0.0430), (0.0730, 0.0545), (0.0722, 0.0630), (0.0650, 0.0660), (0.0592, 0.0625), (0.0590, 0.0570)],
                "bowl_silver", SEGS)
    z, r = brew_level(t)
    r += 0.0015                                                  # reaches into the wall
    rings = [[B.v((r*f*math.cos(2*math.pi*k/SEGS), r*f*math.sin(2*math.pi*k/SEGS), z - 0.0012*(1 - f))) for k in range(SEGS)] for f in (1.0, 0.5)]
    mid = B.v((0, 0, z - 0.0012)); m = f"bowl_brew_{tier}"
    uv = lambda v: (0.5 + 0.5*v.co.x/r, 0.5 + 0.5*v.co.y/r)
    for k in range(SEGS):
        j = (k + 1) % SEGS
        for q in ([rings[0][k], rings[0][j], rings[1][j], rings[1][k]], [rings[1][k], rings[1][j], mid]): B.face(q, m, [uv(v) for v in q])
    ob = B.finish("bowl_" + tier, smooth=SMOOTH)
    empty("attach", (PROFILE[RIM][0] + 0.005, 0, PROFILE[RIM][1]), ob, 0.01)
    return ob


bowls = {}
for i, (k, t) in enumerate(TIERS.items()):
    bowls[k] = make(k, i, t)

log = []
for k, ob in bowls.items():
    vs = [v.co for v in ob.data.vertices]
    log.append(f"TRIS bowl_{k}: {tri_count(ob)}  {max(v.x for v in vs) - min(v.x for v in vs):.3f} m across  "
               f"height {max(v.z for v in vs):.3f} m  brew at {brew_level(TIERS[k])[0]:.3f} m")
    export_fbx(os.path.join(OUT, f"bowl_{k}.fbx"), ob)
write_log("bowls", log)

# ---- preview scene ----
for i, ob in enumerate(bowls.values()):
    ob.location = ((i-1)*0.18, 0, 0); ob.rotation_euler.z = 0.0
ground(2.0, (0.10, 0.065, 0.04, 1), 0.85)
ruler((0.09, 0.115, 0), height=0.1, band=0.02, r=0.005)         # 0.1 m in 0.02 m bands
tgt = (0, 0, 0.03)
light("key", 'AREA', (0.6, -0.7, 0.9), 22, (1.0, 0.86, 0.68), 0.7, tgt)
light("fill", 'AREA', (-0.9, -0.6, 0.5), 8, (0.65, 0.75, 1.0), 1.0, tgt)
light("rim", 'AREA', (0.0, 0.9, 0.6), 10, (1.0, 0.8, 0.6), 0.6, tgt)
camera((0.0, -0.70, 0.42), (0.0, 0, 0.035), 52)
world((0.13, 0.14, 0.16, 1))
render("preview-bowls.png", PREVIEW, "bowls.blend")
