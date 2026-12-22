"""Procedural ingredient pickup items (what the player carries after harvesting), v2: pixel-textured cut-out cards (0.5.0 look).
Run from the repo root: blender -b --python tools/blender/make_ingredients.py     (IP_RENDER=CYCLES without a display)

Tier I   Huldra's Hair tuft   a lock of pale beard lichen tied with twine
Tier II  Baldr's Tear         one white-blue bell blossom on a short stem with a leaf and two white berries
Tier III Hel's Ember spore    a sprig of charred fern fronds holding three glowing ember capsules
All items lie on the ground as dropped. Pivot at the base (lowest point at z = 0, centred in x/y); `attach` empty at
the item's bounding-box centre. Cards are single quads; AssetSetup switches culling off for cut-out textures.
"""
import math, os, random, sys
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import OUT, HERE, Builder, bezier, empty, export_fbx, tri_count, write_log, reset, \
    ground, ruler, light, camera, world, render, texture
from textures import paint, beard, leaf, frond as frond_card

PREVIEW = os.path.join(HERE, "preview-ingredients-v2.png")

# ==== KNOBS (metres) ====
SEED = 21
SMOOTH = 50
DENSITY = 550            # texels per metre: the game shows ingredients at x8 (about 14 mm per texel)
MATS = {                 # colours are preview tints; the look comes from the textures
    "ingr_lichen":  ((0.45, 0.50, 0.38, 1), 0.95, 0.0, 0.0),
    "ingr_twine":   ((0.50, 0.40, 0.25, 1), 0.95, 0.0, 0.0),
    "ingr_petal":   ((0.82, 0.88, 0.96, 1), 0.8, 0.0, 0.0),
    "ingr_glow":    ((0.25, 0.55, 1.00, 1), 0.6, 0.0, 0.9),
    "ingr_stem":    ((0.33, 0.45, 0.38, 1), 0.9, 0.0, 0.0),
    "ingr_stem_char": ((0.10, 0.08, 0.075, 1), 0.95, 0.0, 0.0),
    "ingr_blade":   ((0.50, 0.62, 0.64, 1), 0.9, 0.0, 0.0),
    "ingr_berry":   ((0.92, 0.92, 0.86, 1), 0.6, 0.0, 0.0),
    "ingr_fern":    ((0.10, 0.08, 0.075, 1), 0.95, 0.0, 0.0),
    "ingr_spore":   ((0.95, 0.30, 0.04, 1), 0.6, 0.0, 1.3),
}
# Colour ramps, dark to light, sRGB: the same as the plants in make_plants.py
LICHEN = [(0.25, 0.30, 0.24), (0.38, 0.43, 0.34), (0.51, 0.56, 0.45), (0.64, 0.68, 0.56), (0.77, 0.79, 0.67)]
TWINE = [(0.26, 0.19, 0.11), (0.45, 0.35, 0.21), (0.62, 0.52, 0.35)]
PETAL = [(0.47, 0.58, 0.72), (0.64, 0.74, 0.84), (0.80, 0.87, 0.92), (0.94, 0.96, 0.96)]
TEAR = [(0.13, 0.35, 0.62), (0.26, 0.56, 0.82), (0.50, 0.78, 0.93), (0.82, 0.95, 0.98)]
STEM = [(0.17, 0.24, 0.20), (0.26, 0.35, 0.28), (0.38, 0.48, 0.38)]
FROSTLEAF = [(0.16, 0.27, 0.26), (0.26, 0.40, 0.37), (0.40, 0.54, 0.50), (0.58, 0.70, 0.67), (0.78, 0.86, 0.85)]
BERRY = [(0.58, 0.60, 0.53), (0.76, 0.77, 0.68), (0.90, 0.90, 0.82)]
FROND = [(0.13, 0.095, 0.09), (0.21, 0.155, 0.14), (0.31, 0.22, 0.185), (0.43, 0.29, 0.22), (0.57, 0.36, 0.23)]
EMBER = [(0.62, 0.17, 0.03), (0.86, 0.36, 0.07), (0.98, 0.68, 0.24)]


def textures():
    texture("ingr_lichen", beard("ingr_lichen", 46, 22, 3, LICHEN), DENSITY)
    texture("ingr_twine", paint("ingr_twine", "twine", 6, 24, TWINE), DENSITY*1.5)
    texture("ingr_petal", paint("ingr_petal", "glass", 14, 36, PETAL), DENSITY)
    texture("ingr_glow", paint("ingr_glow", "disc", 10, 10, TEAR, rim=0.1), DENSITY)
    for n, c in (("ingr_stem", STEM), ("ingr_berry", BERRY), ("ingr_spore", EMBER), ("ingr_stem_char", FROND[:3])): texture(n, paint(n, "stone", 8, 12, c), DENSITY)
    texture("ingr_blade", leaf("ingr_blade", 34, 11, FROSTLEAF), DENSITY)
    texture("ingr_fern", frond_card("ingr_fern", 52, 26, FROND, 9), DENSITY)


T1 = dict(locks=9, length=(0.066, 0.090), width=0.034, knot_x=-0.035)
T2 = dict(bell_len=0.045, bell_r=0.022, petals=6, stem_len=0.055, berry_r=0.007)
T3 = dict(fronds=((-34, 0.082, 0.9), (30, 0.076, 1.1), (-2, 0.095, 1.35)), width=0.042, capsule_r=0.0085)   # (angle, length, curl)
# ======================

scene = reset()
textures()


def strip(B, m, pts, halves, side, cell=(0.0, 1.0), droop=0.0, v0=0.0, v1=1.0):
    """Two half cards along pts (a fold at the middle): side = one unit vector per point, v runs v0..v1 along the strip."""
    if not hasattr(B, "keep"): B.keep = []
    rows = []
    for p, h, sd in zip(pts, halves, side):
        dn = Vector((0, 0, -droop*h)); rows.append((B.v(p - sd*h + dn), B.v(p), B.v(p + sd*h + dn)))
    n = len(pts) - 1; u = (cell[0], (cell[0] + cell[1])/2, cell[1])
    for i in range(n):
        a, b = v0 + (v1 - v0)*i/n, v0 + (v1 - v0)*(i + 1)/n
        for k in (0, 1):
            f = B.face([rows[i][k], rows[i][k+1], rows[i+1][k+1], rows[i+1][k]], m, [(u[k], a), (u[k+1], a), (u[k+1], b), (u[k], b)])
            if f:
                f.normal_update()
                if f.normal.z < 0: f.normal_flip()
                B.keep.append(f)


def tuft(rng):
    t = T1; B = Builder(MATS)
    knot = Vector((t["knot_x"], 0, 0.0105)); up = Vector((0, 0, 1))
    for i in range(t["locks"]):
        a = math.radians(-30 + 60*(i + 0.5)/t["locks"] + rng.uniform(-5, 5)); L = rng.uniform(*t["length"])
        d = Vector((math.cos(a), math.sin(a), 0)); sd = Vector((-d.y, d.x, 0))
        lie = rng.uniform(0.0, 0.010); roll = rng.uniform(-0.7, 0.7)
        pts = [knot + d*L*f + up*(lie*math.sin(math.pi*f) - 0.0085*f) + sd*0.005*math.sin(3*f + i) for f in (0, 0.25, 0.5, 0.75, 1)]
        h = t["width"]/2
        c = rng.randrange(3)/3
        strip(B, "ingr_lichen", pts, [h*0.25, h*0.7, h, h, h], [(sd + up*roll*(1 - f)).normalized() for f in (0, 0.25, 0.5, 0.75, 1)], (c, c + 1/3), v0=1.0, v1=0.0)
    for k in range(3):                                         # cut ends behind the knot
        d = Vector((-1, (k - 1)*0.35, -0.15)).normalized(); sd = Vector((-d.y, d.x, 0)).normalized()
        strip(B, "ingr_lichen", [knot, knot + d*0.011, knot + d*0.021], [0.004, 0.007, 0.008], [sd]*3, (k/3, (k + 1)/3), v0=1.0, v1=0.55)
    for dx in (-0.0035, 0.0, 0.0035):
        B.torus(knot + Vector((dx, 0, 0)), (1, 0, 0), 0.0082, 0.0023, 9, 5, "ingr_twine")
    B.tube([knot + Vector((0.003, 0.008, 0.002)), knot + Vector((0.007, 0.018, -0.003)), knot + Vector((0.004, 0.028, -0.0085))],
           [0.002, 0.002, 0.0017], 5, "ingr_twine", cap=True)
    return B


def blossom(rng):
    t = T2; B = Builder(MATS)
    base = Vector((-0.01, 0, 0.022)); ax = Vector((1, 0, -0.25)).normalized()
    up = Vector((0, 0, 1)); u = (up - ax*up.dot(ax)).normalized(); v = ax.cross(u)
    L, R = t["bell_len"], t["bell_r"]
    prof = [(0.25, 0.0), (0.85, 0.30), (1.0, 0.62), (0.95, 1.0)]
    half = math.pi/t["petals"]*0.62
    for p in range(t["petals"]):
        a0 = 2*math.pi*p/t["petals"]
        rows = []
        for rf, lf in prof:
            rows.append([base + ax*L*lf + R*rf*(math.cos(a0 + da)*u + math.sin(a0 + da)*v) for da in (-half, 0, half)])
        tip = rows[-1][1] + ax*L*0.12
        cu = lambda k: (p + k/2)/t["petals"]
        rows = [[B.v(q) for q in row] for row in rows[:-1]]; tip = B.v(tip)
        for i, (r0, r1) in enumerate(zip(rows, rows[1:])):
            v0, v1 = prof[i][1]*0.9, prof[i+1][1]*0.9
            for k in (0, 1): B.face([r0[k], r0[k+1], r1[k+1], r1[k]], "ingr_petal", [(cu(k), v0), (cu(k+1), v0), (cu(k+1), v1), (cu(k), v1)])
        r1 = rows[-1]; v1 = prof[-2][1]*0.9
        for k in (0, 1): B.face([r1[k], r1[k+1], tip], "ingr_petal", [(cu(k), v1), (cu(k+1), v1), (cu(1), 0.99)])
    # glowing cup and teardrop
    B.tube([base + ax*L*0.1, base + ax*L*0.4, base + ax*L*0.72], [R*0.25, R*0.55, R*0.5], 6, "ingr_glow", cap=True)
    tear = base + ax*L*1.25
    B.tube([tear - ax*0.009, tear - ax*0.003, tear + ax*0.004, tear + ax*0.008], [0.0, 0.004, 0.0045, 0.0], 5, "ingr_glow")
    # short stem with a green cap, two berries on a twig
    stem = bezier([base - ax*0.004, base - ax*0.02 + Vector((0, 0.004, -0.01)), base - ax*t["stem_len"] + Vector((0, 0.01, -0.018))], 4)
    B.tube(stem, [0.0042, 0.0040, 0.0038, 0.0036], 6, "ingr_stem", cap=True)
    q = stem[-1] + Vector((0.004, 0, 0.002)); d = Vector((0.55, 0.83, 0)); sd = Vector((-d.y, d.x, 0))   # one leaf at the cut end
    strip(B, "ingr_blade", [q + d*0.062*f + Vector((0, 0, 0.016*math.sin(math.pi*f*0.9))) for f in (0, 0.25, 0.5, 0.75, 1)], [0.0085]*5, [sd]*5, droop=-0.35)
    B.tube([base - ax*0.004, base + ax*0.008], [0.003, R*0.3], 6, "ingr_stem")
    tw = stem[2]
    for k, off in enumerate((Vector((0.004, -0.016, -0.004)), Vector((-0.006, -0.02, -0.005)))):
        B.tube([tw, tw + off*0.8], [0.0015, 0.0012], 3, "ingr_stem")
        B.ico(tw + off, (t["berry_r"],)*3, "ingr_berry", 1, 0.05, rng)
    return B


def ember_frond(rng):
    t = T3; B = Builder(MATS)
    foot = Vector((-0.045, 0, 0.006))
    for i, (deg, L, curl) in enumerate(t["fronds"]):
        a = math.radians(deg); d = Vector((math.cos(a), math.sin(a), 0)); sd = Vector((-d.y, d.x, 0))
        p, pts = foot.copy(), [foot.copy()]
        for k in range(6):                                     # the tip curls up off the ground
            e = 0.12 + curl*max(0.0, k/5 - 0.35)**1.5*1.6
            p = p + (d*math.cos(e) + Vector((0, 0, math.sin(e))))*L/6; pts.append(p.copy())
        for q in pts: q.z += 0.0025*i
        strip(B, "ingr_fern", pts, [t["width"]/2*(L/0.085)]*7, [sd]*7, droop=0.22)
        B.tube(pts[:4], [0.0028, 0.0022, 0.0014, 0.0], 5, "ingr_stem_char")
    for k, (x, y) in enumerate(((-0.016, -0.011), (-0.008, 0.010), (0.006, -0.002))):   # capsules lying on the fronds
        q = t["capsule_r"]*rng.uniform(0.9, 1.1)
        B.ico((x, y, 0.0125 + 0.002*k), (q, q, q*1.05), "ingr_spore", 1, 0.08, rng)
    return B


items = {}
for i, (k, fn) in enumerate((("t1", tuft), ("t2", blossom), ("t3", ember_frond))):
    B = fn(random.Random(SEED + i))
    ob = B.finish(f"ingredient_{k}", smooth=SMOOTH)
    vs = [v.co for v in ob.data.vertices]
    lo = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    hi = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    shift = Vector(((lo.x + hi.x)/2, (lo.y + hi.y)/2, lo.z))           # pivot: base centre
    for v in ob.data.vertices: v.co -= shift
    ob.data.update()
    empty("attach", (0, 0, (hi.z - lo.z)/2), ob, 0.01)
    items[k] = (ob, hi - lo)

log = []
for k, (ob, size) in items.items():
    log.append(f"TRIS ingredient_{k}: {tri_count(ob)}  size {size.x:.3f} x {size.y:.3f} x {size.z:.3f} m")
    export_fbx(os.path.join(OUT, f"ingredient_{k}.fbx"), ob)
write_log("ingredients", log)

# ---- preview scene ----
for i, (ob, _) in enumerate(items.values()):
    ob.location = ((i - 1)*0.115, 0, 0); ob.rotation_euler.z = (-0.3, 0.4, 0.0)[i]
ground(2.0, (0.20, 0.16, 0.11, 1), 0.9)
ruler((0.175, 0.07, 0), height=0.1, band=0.02, r=0.004)          # 0.1 m in 0.02 m bands
tgt = (0, 0, 0.01)
light("key", 'AREA', (0.5, -0.6, 0.7), 14, (1.0, 0.85, 0.7), 0.6, tgt)
light("fill", 'AREA', (-0.7, -0.4, 0.4), 4, (0.7, 0.8, 1.0), 0.8, tgt)
light("rim", 'AREA', (0.0, 0.7, 0.5), 8, (1.0, 0.9, 0.8), 0.5, tgt)
camera((0.01, -0.34, 0.30), (0.01, 0.015, 0.0), 45)
world((0.10, 0.10, 0.11, 1))
render("preview-ingredients.png", PREVIEW, "ingredients.blend")
