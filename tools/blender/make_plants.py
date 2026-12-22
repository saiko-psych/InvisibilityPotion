"""Procedural ingredient plants, one per biome, v7: foliage as pixel-textured cut-out cards, like vanilla bushes and ferns.
Run: blender -b --python make_plants.py     (IP_RENDER=CYCLES without a display)

Tier I   Black Forest  Huldra's Hair (Huldrelokk)   rare lichen on fir/pine bark: pale ragged rosettes and long
                                                     hanging beards; trunk and flat variants
Tier II  Mountains     Baldr's Tear (Baldrsgrat)    nodding white-blue snow flower with mistletoe berries
Tier III Ashlands      Hel's Ember Fern (Helfern)   black fern, two frond layers, fiddleheads, ember spore capsules,
                                                     glowing heart in a charred root crown on cracked basalt
Lore: docs/ideas/2026-10-01-norse-lore-research.md section 3.
"""
import math, os, random, shutil, sys
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import OUT, HERE, Builder as _Builder, bezier, empty, export_fbx, tri_count, write_log, reset, \
    ground, ruler, light, camera, world, render_panels, texture
from textures import paint, lichen, beard, leaf, frond as frond_card, cracks, noise, ramp, rng_for

PREVIEW = os.path.join(HERE, "preview-plants-v7.png")

# ==== KNOBS (lengths in metres; Blender Z-up, FBX exported Y-up, 1 unit = 1 m, pivot at ground) ====
SEED = 11                # deterministic; each plant uses SEED + tier index

# Material table: name -> (colour RGBA, roughness, metallic, emission strength)
MATS = {
    # The colours are preview tints; the look comes from the pixel textures below. Words like strand, leaf, petal and frond
    # select Custom/Vegetation (wind, cut-out) in AssetSetup.
    # Tier I: Huldra's Hair
    "huldra_strand":       ((0.34, 0.42, 0.30, 1), 0.95, 0.0, 0.0),   # rosettes on the bark
    "huldra_strand_beard": ((0.45, 0.50, 0.38, 1), 0.95, 0.0, 0.0),   # hanging beards
    # Tier II: Baldr's Tear
    "baldr_snow":    ((0.72, 0.75, 0.81, 1), 0.8, 0.0, 0.0),
    "baldr_stem":    ((0.33, 0.43, 0.38, 1), 0.9, 0.0, 0.0),
    "baldr_leaf":    ((0.50, 0.62, 0.64, 1), 0.9, 0.0, 0.0),
    "baldr_petal":   ((0.80, 0.86, 0.94, 1), 0.8, 0.0, 0.0),
    "baldr_glow":    ((0.22, 0.50, 0.95, 1), 0.6, 0.0, 0.9),    # the tear and the cup it hangs from
    "baldr_berry":   ((0.90, 0.90, 0.84, 1), 0.6, 0.0, 0.0),
    # Tier III: Hel's Ember Fern
    "helfern_basalt": ((0.12, 0.11, 0.11, 1), 0.9, 0.0, 0.0),
    "helfern_crack":  ((0.55, 0.12, 0.02, 1), 0.8, 0.0, 1.0),   # lava between the columns
    "helfern_root":   ((0.08, 0.06, 0.05, 1), 0.95, 0.0, 0.0),
    "helfern_heart":  ((1.00, 0.42, 0.06, 1), 0.7, 0.0, 1.8),
    "helfern_heart_dim": ((0.45, 0.14, 0.03, 1), 0.7, 0.0, 0.5),  # picked state
    "helfern_heart_cold": ((0.16, 0.07, 0.04, 1), 0.8, 0.0, 0.0),  # young fern (variant d)
    "helfern_heart_strong": ((1.00, 0.50, 0.10, 1), 0.7, 0.0, 2.6),  # old fern (variant e)
    "helfern_frond":  ((0.10, 0.08, 0.075, 1), 0.95, 0.0, 0.0),
    "helfern_frond_char": ((0.24, 0.20, 0.18, 1), 0.95, 0.0, 0.0),  # old fern: ash-grey burnt tips
    "helfern_crozier": ((0.22, 0.06, 0.03, 1), 0.9, 0.0, 0.0),
    "helfern_spore":  ((0.95, 0.30, 0.04, 1), 0.6, 0.0, 1.3),   # ember spore capsules under the fronds
}

SMOOTH = 50              # degrees: rounder edges are shaded smooth
# Texels per metre: the game shows lichen at x4.5 and the ground plants at x2.2 (Items/ModelScale.Core.cs), about 13-16 mm per texel
DENSITY = 160

# Colour ramps, dark to light, sRGB
LICHEN = [(0.25, 0.30, 0.24), (0.38, 0.43, 0.34), (0.51, 0.56, 0.45), (0.64, 0.68, 0.56), (0.77, 0.79, 0.67)]
SNOW = [(0.62, 0.68, 0.78), (0.74, 0.79, 0.86), (0.85, 0.88, 0.92), (0.94, 0.95, 0.96)]
STEM = [(0.17, 0.24, 0.20), (0.26, 0.35, 0.28), (0.38, 0.48, 0.38)]
FROSTLEAF = [(0.16, 0.27, 0.26), (0.26, 0.40, 0.37), (0.40, 0.54, 0.50), (0.58, 0.70, 0.67), (0.78, 0.86, 0.85)]
PETAL = [(0.47, 0.58, 0.72), (0.64, 0.74, 0.84), (0.80, 0.87, 0.92), (0.94, 0.96, 0.96)]
TEAR = [(0.13, 0.35, 0.62), (0.26, 0.56, 0.82), (0.50, 0.78, 0.93), (0.82, 0.95, 0.98)]
BERRY = [(0.58, 0.60, 0.53), (0.76, 0.77, 0.68), (0.90, 0.90, 0.82)]
BASALT = [(0.13, 0.12, 0.12), (0.21, 0.19, 0.19), (0.30, 0.28, 0.27), (0.42, 0.39, 0.37)]
ROOT = [(0.12, 0.09, 0.08), (0.21, 0.15, 0.12), (0.32, 0.23, 0.18)]
LAVA = [(0.22, 0.05, 0.02), (0.52, 0.13, 0.03), (0.84, 0.32, 0.06), (0.98, 0.66, 0.22)]
FROND = [(0.13, 0.095, 0.09), (0.21, 0.155, 0.14), (0.31, 0.22, 0.185), (0.43, 0.29, 0.22), (0.57, 0.36, 0.23)]     # charred, rust-brown edges
ASH = [(0.24, 0.22, 0.21), (0.36, 0.33, 0.31), (0.49, 0.45, 0.42), (0.62, 0.58, 0.54)]
FIDDLE = [(0.20, 0.08, 0.05), (0.34, 0.14, 0.08), (0.50, 0.23, 0.12)]


def textures():
    tx = lambda n, kind, h, w, c, d=DENSITY, **o: texture(n, paint(n, kind, h, w, c, **o), d)
    texture("huldra_strand", lichen("huldra_strand", 20, 3, LICHEN))
    texture("huldra_strand_beard", beard("huldra_strand_beard", 40, 16, 3, LICHEN))
    tx("baldr_snow", "stone", 24, 24, SNOW); tx("baldr_stem", "stone", 6, 16, STEM); tx("baldr_glow", "disc", 10, 10, TEAR, rim=0.1); tx("baldr_berry", "stone", 6, 8, BERRY)
    texture("baldr_leaf", leaf("baldr_leaf", 34, 11, FROSTLEAF)); tx("baldr_petal", "glass", 12, 24, PETAL)
    tx("helfern_basalt", "stone", 16, 24, BASALT); tx("helfern_root", "stone", 8, 16, ROOT); tx("helfern_crack", "metal", 24, 24, LAVA); tx("helfern_crozier", "stone", 6, 16, FIDDLE)
    for n, c in (("helfern_heart", LAVA[1:]), ("helfern_heart_dim", LAVA[:3]), ("helfern_heart_cold", ROOT), ("helfern_heart_strong", LAVA[2:]), ("helfern_spore", LAVA[2:])):
        tx(n, "stone", 8, 8, c)
    texture("helfern_frond", frond_card("helfern_frond", 74, 32, FROND, 13))
    texture("helfern_frond_char", frond_card("helfern_frond_char", 74, 32, FROND, 13, ASH))


T1 = dict(  # Huldra's Hair: dense creeping lichen on bark (like Ashvine on walls), 3 growth stages, pivot = patch centre
    trunk_r=0.25, surface_off=0.0025, pick_off=0.01,
    # skeleton: main runners radiate from the centre (headings in degrees, in growth order), then branch
    headings=(95, 265, 30, 150, 215, 325, 60, 120, 185, 355),
    reach_up=0.27, reach_side=0.19, reach_down=0.15, step=0.04, branches_per_runner=2,
    node_step=0.03, spacing=0.036, card=(0.060, 0.092), mature_dist=0.07,       # rosettes: distance apart, size (rim, centre)
    tuft_p=0.45, beard_p=0.62, beard_len=(0.075, 0.150), beard_w=0.050, beard_delay=0.02,
    # growth stages s1..s3: number of runners (in heading order) and fraction of each runner's length
    stage_runners=(2, 7, 10), stage_reach=(0.38, 0.68, 1.0),
)
T2 = dict(  # Baldr's Tear, ~0.45 m
    mound_r=0.11, mound_h=0.035,
    stem_h=0.43, stem_r=0.0068, nod=0.62,     # nod: how far the stem arches over (0 = straight)
    bell_droop=60,       # blossom angle: degrees the bell's mouth axis points below the horizontal (90 = straight down)
    blossoms=1,          # open blossoms on full-height stems (the second one turned round, shorter, bell_droop2)
    bell_droop2=30, blossom2_h=0.82,
    bud_only=False,      # True: the main stem carries a closed bud (with the hanging tear) instead of an open bell
    bell_len=0.065, bell_r=0.032, petals=6,
    bud_stem_h=0.25,
    leaves=8, leaf_len=(0.17, 0.27), leaf_w=0.026,
    berries=3, berry_r=0.013,
    bell_open=1.0, bud_stems=1, leaf_rise=1.0, cut_h=0.13,   # cut_h: stub height of the picked state
    scale=(1.0, 1.0),                                         # variant scale (horizontal, vertical) about the pivot
)
T3 = dict(  # Hel's Ember Fern, ~0.45 m
    columns=6, crack_r=0.125, crown_z=0.068, roots=5, root_len=(0.10, 0.15),
    heart_r=0.020, heart_z=0.074, ember_anchor_dz=0.10,
    stem_r=0.0055, frond_w=0.21, frond_droop=0.30,       # frond card: width / 0.5 m of length, droop of its two halves
    outer=dict(n=6, phase=0.0, len=(0.50, 0.55), angle=(80, 12), segs=6, start_r=0.026),
    inner=dict(n=4, phase=0.5, len=(0.30, 0.34), angle=(88, 50), segs=4, start_r=0.016),
    spores=3, spore_r=0.0085,    # ember capsules hanging under each outer frond
    crozier_h=(0.13, 0.10), crozier_az=(-60, 150), crozier_r=0.024, crozier_turns=1.35, crozier_w=0.006,
    heart_mat="helfern_heart",   # d: helfern_heart_cold (no glow), e: helfern_heart_strong
    frond_mat="helfern_frond",   # e: helfern_frond_char (burnt tips)
    young=dict(n=2, phase=0.25, len=(0.12, 0.15), angle=(85, 55), segs=3, start_r=0.016),
    scale=(1.0, 1.0),                                         # variant scale (horizontal, vertical) about the pivot
)
# Variants: per plant, variant -> (seed offset added to that plant's seed, overrides of its knob table).
# "a" is the reference model (identical to the single model of earlier versions). Lichen overrides are `scale` (size of
# the patch) and `density` (leaves and nodes); the others are knob overrides, nested dicts (fern layers) merge.
VARIANTS = {
    "t1": {"a": (0, dict(scale=1.0, density=1.0)),
           "b": (101, dict(scale=0.85, density=1.15)),          # small and dense
           "c": (202, dict(scale=1.15, density=0.85))},         # large and looser
    # Baldr's Tear: the blossom angle differs per variant (a nodding 60 deg, b half-open 30 deg, c nearly upright 10 deg),
    # d carries two open blossoms, e only a closed bud (still with its hanging tear)
    "t2": {"a": (0, {}),
           "b": (101, dict(scale=(1.15, 1.15), bell_open=1.7, berries=2, leaf_rise=0.85, mound_r=0.12, mound_h=0.030,
                           bell_droop=30, nod=0.40)),
           "c": (202, dict(scale=(0.85, 0.85), bud_stems=2, berries=4, leaf_rise=1.15, mound_r=0.10, mound_h=0.042,
                           bell_droop=10, nod=0.15)),
           "d": (303, dict(scale=(1.05, 1.05), blossoms=2, bud_stems=0, bell_droop=45, bell_droop2=20, nod=0.5,
                           bell_open=1.3, leaves=9)),
           "e": (404, dict(scale=(0.9, 0.9), bud_only=True, bud_stems=0, bell_droop=55, nod=0.55, berries=2,
                           leaf_rise=1.05, mound_h=0.040))},
    # Hel's Ember Fern: d young (3 fronds, cold heart, 0.6x), e old (8 drooping fronds with charred tips, strong heart)
    "t3": {"a": (0, {}),
           "b": (101, dict(scale=(1.2, 0.9), outer=dict(n=7), inner=dict(n=3), columns=7)),
           "c": (202, dict(scale=(1.15, 1.15), outer=dict(n=5), columns=5,
                           crozier_h=(0.21, 0.17), crozier_r=0.032, crozier_w=0.0085)),
           "d": (303, dict(scale=(0.6, 0.6), outer=dict(n=3, angle=(84, 30)), inner=dict(n=0),
                           spores=0, heart_mat="helfern_heart_cold", columns=5)),
           "e": (404, dict(scale=(1.1, 1.0), outer=dict(n=8, angle=(70, -8), len=(0.52, 0.60)), inner=dict(n=0),
                           spores=2, heart_mat="helfern_heart_strong", heart_r=0.026, frond_mat="helfern_frond_char",
                           crozier_h=(), crozier_az=(), columns=7))},
}
# =============================================================================

scene = reset()
textures()

def Builder():
    return _Builder(MATS)

def finish_plant(B, name, anchors, t):
    """Finish the mesh, apply the variant scale (horizontal, vertical) about the pivot, add the anchor empties."""
    ob = B.finish(name, smooth=SMOOTH)
    sh, sv = t.get("scale", (1.0, 1.0))
    if (sh, sv) != (1.0, 1.0):
        for v in ob.data.vertices: v.co = Vector((v.co.x*sh, v.co.y*sh, v.co.z*sv))
    return ob, [empty(n, (p[0]*sh, p[1]*sh, p[2]*sv), ob) for n, p in anchors]

# ---------------------------------------------------------------- Tier I
# Frame: the patch lies on a surface facing -Y (outward normal; Unity +Z after the FBX export), pivot = patch centre on
# the surface (origin). Curved variant: a vertical trunk of radius trunk_r whose axis is at (0, +trunk_r, 0).
# Flat variant: the plane y = 0 (plank, wall, cultivation).
# Growth: one skeleton of runners radiating from the centre is generated once; stage s keeps the first
# T1["stage_runners"][s] runners (with their branches) cut at T1["stage_reach"][s] of their length, so every stage
# contains the previous one and swapping the models in place reads as growth.
def surface_fn(trunk_r):
    def surf(u, z, off=0.0):
        """Point at arc length u (sideways) and height z, `off` metres out from the surface; plus the normal."""
        if not trunk_r:
            return Vector((u, -off, z)), Vector((0, -1, 0))
        th = u/trunk_r; n = Vector((math.sin(th), -math.cos(th), 0))
        return Vector((0, trunk_r, z)) + n*(trunk_r + off), n
    return surf

def face_to(B, vs, m, n, uv=None):
    """Face whose normal points along n and keeps doing so (finish() does not turn it round)."""
    co = [v.co if hasattr(v, "co") else Vector(v) for v in vs]
    if (co[1] - co[0]).cross(co[2] - co[0]).dot(n) < 0: vs = list(reversed(vs)); uv = uv and list(reversed(uv))
    f = B.face(vs, m, uv)
    if f:
        if not hasattr(B, "keep"): B.keep = []
        B.keep.append(f)

def card(B, m, bl, br, tr, tl, n, cell=(0.0, 1.0), flip=False):
    """Textured quad; cell: u range of the texture (atlas column)."""
    u0, u1 = cell if not flip else cell[::-1]
    face_to(B, [bl, br, tr, tl], m, n, [(u0, 0), (u1, 0), (u1, 1), (u0, 1)])

def huldra_skeleton(rng, t=T1):
    """Full-grown layout in (u, z) surface coordinates with all random choices made up front."""
    step = t["step"]
    runners = []
    for k, h0 in enumerate(t["headings"]):
        h = math.radians(h0 + rng.uniform(-12, 12))
        s, c = math.sin(h), math.cos(h)
        rz = t["reach_up"] if s > 0 else t["reach_down"]
        reach = math.hypot(t["reach_side"]*c, rz*s)*rng.uniform(0.65, 1.0)     # irregular silhouette
        pts = [(math.cos(h)*0.008, math.sin(h)*0.008)]; dist = [0.008]
        while dist[-1] < reach:
            h += math.radians(rng.uniform(-22, 22))
            u, z = pts[-1]
            pts.append((u + math.cos(h)*step, z + math.sin(h)*step)); dist.append(dist[-1] + step)
        runners.append(dict(pts=pts, dist=dist, rank=k, main=True, L=dist[-1]))
        for b in range(t["branches_per_runner"]):              # side branches off this runner
            if len(pts) < 4: break
            i0 = rng.randint(2, len(pts) - 2)
            hb = math.atan2(pts[i0][1] - pts[i0-1][1], pts[i0][0] - pts[i0-1][0]) + math.radians(rng.choice((-1, 1))*rng.uniform(35, 65))
            bp, bd = [pts[i0]], [dist[i0]]
            n = max(2, int((dist[-1] - dist[i0])*rng.uniform(0.5, 0.8)/step))
            for _ in range(n):
                hb += math.radians(rng.uniform(-20, 20))
                bp.append((bp[-1][0] + math.cos(hb)*step*0.85, bp[-1][1] + math.sin(hb)*step*0.85)); bd.append(bd[-1] + step*0.85)
            runners.append(dict(pts=bp, dist=bd, rank=k, main=False, L=dist[-1]))
    # nodes along the runners, thinned to `spacing`, each with its random choices; the first one is the germination point
    R = max(t["reach_up"], t["reach_side"])
    nodes = []
    def add(ri, d, u, z, rank, L):
        if any(math.hypot(u - o["u"], z - o["z"]) < t["spacing"] for o in nodes): return
        near = 1 - min(1.0, math.hypot(u, z)/R)                     # 1 at the centre, 0 at the rim
        nodes.append(dict(r=ri, d=d, u=u, z=z, rank=rank, L=L, size=(t["card"][0] + (t["card"][1] - t["card"][0])*near)*rng.uniform(0.85, 1.15),
                          turn=rng.uniform(0, 2*math.pi), cell=rng.randrange(3), flip=rng.random() < 0.5, tuft=rng.random() < t["tuft_p"],
                          tilt=rng.uniform(35, 60), beard=rng.random() < t["beard_p"]*(0.6 + 0.8*near) and z < t["reach_up"]*0.72,
                          beard_len=rng.uniform(*t["beard_len"])*(0.75 + 0.5*near), beard_cell=rng.randrange(3)))
    add(0, 0.0, 0.0, 0.0, 0, runners[0]["L"])
    for ri, rn in enumerate(runners):
        d = rn["dist"][0] + (0.0 if rn["main"] else t["node_step"]*0.5)
        while d <= rn["dist"][-1]:
            add(ri, d, *path_at(rn, d), rn["rank"], rn["L"]); d += t["node_step"]
    nodes[0]["beard"] = True
    return runners, nodes

def path_at(r, d):
    """(u, z) at distance d along runner r (clamped)."""
    ds, ps = r["dist"], r["pts"]
    if d <= ds[0]: return ps[0]
    for i in range(len(ds) - 1):
        if ds[i] <= d <= ds[i+1]:
            f = (d - ds[i])/(ds[i+1] - ds[i])
            return (ps[i][0] + (ps[i+1][0] - ps[i][0])*f, ps[i][1] + (ps[i+1][1] - ps[i][1])*f)
    return ps[-1]

def huldra(skel, stage, flat=False, name=None, t=T1):
    """Mesh for growth stage `stage` (0-based) of the skeleton."""
    B = Builder(); surf = surface_fn(None if flat else t["trunk_r"]); off = t["surface_off"]
    _, nodes = skel
    nr, g = t["stage_runners"][stage], t["stage_reach"][stage]
    for i, nd in enumerate(nodes):
        cut = g*nd["L"]
        if nd["rank"] >= nr or nd["d"] > cut: continue
        m = min(1.0, 0.45 + (cut - nd["d"])/t["mature_dist"])     # young rosettes at the growth front are small
        if nd["d"] == 0.0: m = min(1.0, 0.75 + 0.25*g)
        cell = (nd["cell"]/3, (nd["cell"] + 1)/3); h = nd["size"]*m/2
        p, nrm = surf(nd["u"], nd["z"], off)
        lift = off + 0.0025 + 0.0004*(i % 7)                      # overlapping rosettes lie at different heights
        c, sn = math.cos(nd["turn"]), math.sin(nd["turn"])
        q = [surf(nd["u"] + h*(x*c - y*sn), nd["z"] + h*(x*sn + y*c), lift)[0] for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        card(B, "huldra_strand", *q, nrm, cell, nd["flip"])
        side = Vector((0, 0, 1)).cross(nrm).normalized()
        if nd["tuft"] and m > 0.6:                                 # a second one standing off the bark gives the patch depth
            up = (Vector((0, 0, 1))*math.cos(math.radians(nd["tilt"])) + nrm*math.sin(math.radians(nd["tilt"]))).normalized()
            k = h*0.85; b0 = p + nrm*0.001 - Vector((0, 0, 1))*k*0.3
            card(B, "huldra_strand", b0 - side*k, b0 + side*k, b0 + side*k + up*k*1.7, b0 - side*k + up*k*1.7, nrm, (((nd["cell"] + 1) % 3)/3, ((nd["cell"] + 1) % 3 + 1)/3), nd["flip"])
        if nd["beard"] and nd["d"] <= max(0.0, cut - t["beard_delay"]):
            bm = min(1.0, 0.45 + (cut - nd["d"])/t["mature_dist"])*(0.55 + 0.45*g)
            L, wd = nd["beard_len"]*bm, t["beard_w"]*(0.7 + 0.3*bm)/2
            top = p + nrm*(0.007 + 0.0012*(i % 5)); low = top + nrm*0.010 - Vector((0, 0, L)); bc = nd["beard_cell"]
            card(B, "huldra_strand_beard", low - side*wd, low + side*wd, top + side*wd, top - side*wd, nrm, (bc/3, (bc + 1)/3), nd["flip"])
    ob = B.finish(name or f"plant_t1_s{stage + 1}")
    pick = empty("PickAnchor", surf(0, 0, t["pick_off"])[0], ob)
    return ob, [pick]

# ---------------------------------------------------------------- Tier II
def bell(B, base, axis, length, radius, petals, open_=1.0, rng=None, glow=True, tear=None):
    """Hanging teardrop bell: base at the stem tip, axis points out of the mouth. tear (default: glow) adds the glowing
    drop hanging out of the mouth; a closed bud (glow=False, tear=True) gets only the drop on a thread."""
    if tear is None: tear = glow
    ax = Vector(axis).normalized()
    ref = Vector((0, 0, 1)) if abs(ax.z) < 0.9 else Vector((1, 0, 0))
    u = (ref - ax*ref.dot(ax)).normalized(); v = ax.cross(u)
    prof = [(0.25, 0.0), (0.85, 0.30), (1.0, 0.62), (0.95*open_ + 0.35*(1-open_), 1.0)]   # (radius frac, length frac)
    half = math.pi/petals*(0.62 if glow else 0.95)   # open flowers leave gaps that show the glowing cup
    for p in range(petals):
        a0 = 2*math.pi*p/petals
        rows = []
        for rf, lf in prof:
            r = radius*rf; L = length*lf
            row = []
            for k, da in enumerate((-half*(0.5 if lf in (0.0, 1.0) else 1.0), 0.0, half*(0.5 if lf in (0.0, 1.0) else 1.0))):
                a = a0 + da; rr = r*(1.08 if k == 1 else 1.0)
                row.append(Vector(base) + ax*L + rr*(math.cos(a)*u + math.sin(a)*v))
            rows.append(row)
        rows[-1] = [rows[-1][1] + ax*length*0.12]*1   # pointed petal tip
        cu = lambda k: (p + k/2)/petals                                    # one petal = one strip of the texture, v base to tip
        for i, (r0, r1) in enumerate(zip(rows[:-2], rows[1:-1])):
            v0, v1 = prof[i][1]*0.9, prof[i+1][1]*0.9
            for k in (0, 1): B.face([r0[k], r0[k+1], r1[k+1], r1[k]], "baldr_petal", [(cu(k), v0), (cu(k+1), v0), (cu(k+1), v1), (cu(k), v1)])
        r1 = rows[-2]; tip = rows[-1][0]; v1 = prof[-2][1]*0.9
        for k in (0, 1): B.face([r1[k], r1[k+1], tip], "baldr_petal", [(cu(k), v1), (cu(k+1), v1), (cu(1), 0.99)])
    # green cap where the bell meets the stem
    B.tube([Vector(base) - ax*0.006, Vector(base) + ax*0.012], [0.004, radius*0.3], 6, "baldr_stem")
    if glow:
        # glowing pistil ending in a teardrop that hangs just out of the mouth ("Baldr's tear")
        B.tube([Vector(base) + ax*length*0.1, Vector(base) + ax*length*0.4, Vector(base) + ax*length*0.72],
               [radius*0.25, radius*0.55, radius*0.5], 6, "baldr_glow", cap=True)   # inner glowing cup
    if tear:
        B.tube([Vector(base) + ax*length*(0.3 if glow else 1.05), Vector(base) + ax*length*1.2], [0.0025, 0.0025], 3, "baldr_glow")
        drop = Vector(base) + ax*length*1.3
        B.tube([drop - ax*0.012, drop - ax*0.004, drop + ax*0.006, drop + ax*0.011],
               [0.0, 0.0055, 0.006, 0.0], 5, "baldr_glow")

def baldr(rng, t=T2, name="plant_t2", picked=False):
    """picked=True: what remains after harvesting (mound, leaves, a cut stem)."""
    B = Builder()
    # snow mound (lathe, jittered)
    segs = 9; prof = [(0.0, t["mound_h"]), (0.05, t["mound_h"]*0.85), (0.09, t["mound_h"]*0.45), (t["mound_r"], 0.0), (t["mound_r"]*0.9, -0.01)]
    rings = []
    for r, z in prof:
        if r == 0: rings.append([B.bm.verts.new((0, 0, z))]); continue
        rings.append([B.bm.verts.new((r*(1+rng.uniform(-0.12, 0.12))*math.cos(2*math.pi*k/segs),
                                      r*(1+rng.uniform(-0.12, 0.12))*math.sin(2*math.pi*k/segs), z + rng.uniform(-0.004, 0.004)))
                      for k in range(segs)])
    for a, c in zip(rings, rings[1:]):
        for k in range(segs):
            j = (k+1) % segs
            B.face([a[0], c[k], c[j]] if len(a) == 1 else [a[k], c[k], c[j], a[j]], "baldr_snow")
    H = t["stem_h"]; nod = t["nod"]
    # main stem: up, then arches over so the bell nods
    if picked:      # cut stem: a short straight stub with a slanted, capped end
        B.tube([Vector((0.0, 0.0, 0.02)), Vector((0.003, 0.0, t["cut_h"]*0.6)), Vector((0.005, 0.0, t["cut_h"]))],
               [t["stem_r"]]*3, 4, "baldr_stem", cap=True)
    else:
        # one full-height stem per blossom (the second turned round and shorter): up, then arching over by `nod`;
        # the bell's mouth axis points along the arch's heading, bell_droop degrees below the horizontal
        for k in range(max(1, t["blossoms"])):
            hk = H*(1.0 if k == 0 else t["blossom2_h"]); n = nod*(1.0 if k == 0 else 0.8)
            ctrl = [(0.0, 0.0, 0.02), (0.005, 0.0, hk*0.45), (0.0, 0.0, hk*0.85), (0.035*n/0.6, 0.0, hk*1.0),
                    (0.07*n/0.6, 0.0, hk*(1.0 - 0.03*n/0.6))]
            rot = Matrix.Rotation(0.0 if k == 0 else 2.6, 3, 'Z')
            stem = [rot @ p for p in bezier(ctrl, 9)]
            B.tube(stem, [t["stem_r"]]*8 + [t["stem_r"]*0.7], 4, "baldr_stem")
            head = rot @ Vector((1.0, 0.0, 0.0))
            if k == 0: head = (head + Vector((0, -0.6, 0))).normalized()   # face the first mouth a little to the viewer
            dr = math.radians(t["bell_droop"] if k == 0 else t["bell_droop2"])
            ax = head*math.cos(dr) - Vector((0, 0, 1))*math.sin(dr)
            if t["bud_only"] and k == 0:   # closed bud, a little larger than a side bud, with the hanging tear
                bell(B, stem[-1], ax, t["bell_len"]*0.8, t["bell_r"]*0.7, t["petals"], 0.0, rng, glow=False, tear=True)
            else:
                bell(B, stem[-1], ax, t["bell_len"], t["bell_r"], t["petals"], t["bell_open"], rng)
        # shorter stems with closed buds (the second one turned round the stem)
        h2 = t["bud_stem_h"]
        for b in range(t["bud_stems"]):
            rot = Matrix.Rotation(2.3*b, 3, 'Z'); hb = h2*(1 - 0.18*b)
            stem2 = [rot @ p for p in bezier([(0.012, 0.01, 0.02), (0.02, 0.02, hb*0.5), (0.0, 0.035, hb*0.95), (-0.025, 0.045, hb*0.92)], 7)]
            B.tube(stem2, [t["stem_r"]*0.8]*6 + [t["stem_r"]*0.6], 4, "baldr_stem")
            ax2 = ((stem2[-1] - stem2[-2]).normalized() + Vector((0, 0, -1.2))).normalized()
            bell(B, stem2[-1], ax2, t["bell_len"]*0.6, t["bell_r"]*0.55, t["petals"], 0.0, rng, glow=False)
    # narrow frosted leaves from the base, arching outwards
    for i in range(t["leaves"]):
        ang = 2*math.pi*i/t["leaves"] + rng.uniform(-0.3, 0.3)
        d = Vector((math.cos(ang), math.sin(ang), 0)); side = Vector((-d.y, d.x, 0))
        L = rng.uniform(*t["leaf_len"]); w = t["leaf_w"]
        rs = t["leaf_rise"]                # >1 steeper leaves, <1 flatter
        ctrl = [Vector((0, 0, 0.025)) + d*0.008, d*L*0.15/rs + Vector((0, 0, L*0.55*rs)), d*L*0.45/rs + Vector((0, 0, L*0.75*rs)), d*L*0.7/rs + Vector((0, 0, L*0.55*rs))]
        c = bezier(ctrl, 6); n = len(c) - 1
        rows = []
        for k, q in enumerate(c):                                    # a blade folded along its rib: edges higher than the middle
            tg = (c[min(k+1, n)] - c[max(k-1, 0)]).normalized(); up = side.cross(tg).normalized()
            if up.z < 0: up = -up
            rows.append((B.v(q - side*w + up*w*0.35), B.v(q), B.v(q + side*w + up*w*0.35), up))
        for k in range(n):
            (l0, m0, r0, u0), (l1, m1, r1, _) = rows[k], rows[k+1]; v0, v1 = k/n, (k+1)/n
            face_to(B, [l0, m0, m1, l1], "baldr_leaf", u0, [(0, v0), (0.5, v0), (0.5, v1), (0, v1)])
            face_to(B, [m0, r0, r1, m1], "baldr_leaf", u0, [(0.5, v0), (1, v0), (1, v1), (0.5, v1)])
    # mistletoe-like berry cluster at the stem base on short forked twigs
    if picked: return finish_plant(B, name, [("PickAnchor", (0.0, 0.0, t["cut_h"]*0.5))], t)
    bc = Vector((-0.02, -0.05, 0.04))
    B.tube([Vector((0, 0, 0.025)), bc + Vector((0.008, 0, 0.004))], [0.003, 0.002], 3, "baldr_stem")
    for i in range(t["berries"]):
        a = 2*math.pi*i/t["berries"] + 0.4
        p = bc + Vector((math.cos(a)*0.014, math.sin(a)*0.014, 0.006*(i % 2)))
        B.ico(p, (t["berry_r"],)*3, "baldr_berry", 1, 0.06, rng)
    return finish_plant(B, name, [("PickAnchor", (0.0, 0.0, H*0.35))], t)

# ---------------------------------------------------------------- Tier III
def frond(B, rng, L, d, start, a0, a1, segs, spores, t=T3):
    """Arching frond along azimuth d: two half cards drooping from the rib, the leaflets are in the texture."""
    p = start.copy(); pts = [p.copy()]
    for s in range(segs):
        a = a0 + (a1 - a0)*(s + 0.5)/segs
        p = p + (d*math.cos(a) + Vector((0, 0, math.sin(a))))*L/segs; pts.append(p.copy())
    side = Vector((-d.y, d.x, 0)); half = t["frond_w"]*(L/0.5)**0.7/2
    roll = rng.uniform(-0.25, 0.25); m = t["frond_mat"]
    rows = []
    for i, q in enumerate(pts):
        tan = (pts[min(i+1, segs)] - pts[max(i-1, 0)]).normalized(); nf = tan.cross(side).normalized()
        if nf.dot(-d*0.5 + Vector((0, 0, 1))) < 0: nf = -nf
        sd = (side + nf*roll).normalized(); dr = nf*half*t["frond_droop"]
        rows.append((B.v(q - sd*half - dr), B.v(q), B.v(q + sd*half - dr), nf))
    for i in range(segs):
        (l0, m0, r0, n0), (l1, m1, r1, _) = rows[i], rows[i+1]; v0, v1 = i/segs, (i+1)/segs
        face_to(B, [l0, m0, m1, l1], m, n0, [(0, v0), (0.5, v0), (0.5, v1), (0, v1)])
        face_to(B, [m0, r0, r1, m1], m, n0, [(0.5, v0), (1, v0), (1, v1), (0.5, v1)])
    # a real stalk at the foot, so the frond is not paper-thin where it leaves the crown
    B.tube([pts[0], pts[1], pts[2]], [t["stem_r"], t["stem_r"]*0.7, 0.0], 4, "helfern_root")
    for k in range(spores or 0):                                     # ember capsules hanging under the frond
        f = 0.30 + 0.42*(k + rng.random()*0.6)/max(1, spores); j = min(int(f*segs), segs - 1); g = f*segs - j
        q = pts[j].lerp(pts[j+1], g); sg = 1 if k % 2 else -1; nf = rows[j][3]
        B.octa(q + side*sg*half*0.42 - nf*(half*0.42*t["frond_droop"] + 0.007), t["spore_r"]*rng.uniform(0.8, 1.15), "helfern_spore")

def crozier(B, base, d, h, R0, turns, r):
    """Fiddlehead: stem rising to h, then curling forward (along d) into a tightening spiral."""
    up = Vector((0, 0, 1))
    top = base + up*h
    pts = [base, base + up*h*0.5 + d*0.004, top]
    n = 9; c = top + d*R0
    for i in range(1, n + 1):
        f = i/n; ph = f*turns*2*math.pi; rr = R0*(1 - 0.72*f)
        pts.append(c + rr*(-math.cos(ph)*d + math.sin(ph)*up))
    radii = [r, r*0.95, r*0.9] + [r*(0.85 - 0.5*i/n) for i in range(1, n)] + [0.0]
    B.tube(pts, radii, 5, "helfern_crozier")

def helfern(rng, t=T3, name="plant_t3", picked=False):
    """picked=True: root crown and basalt with a dim heart and two short young fronds."""
    B = Builder()
    # cracked basalt: hex columns over a lava-glow plate
    B.prism((0, 0, 0), t["crack_r"], 0.012, 6, "helfern_crack", rot=0.2)
    nc = t["columns"]
    centers = [(0.085*math.cos(2*math.pi*k/nc + 0.3), 0.085*math.sin(2*math.pi*k/nc + 0.3)) for k in range(nc)]
    for x, y in centers:
        B.prism((x, y, 0), rng.uniform(0.033, 0.041), rng.uniform(0.028, 0.048), 6, "helfern_basalt", rot=rng.uniform(0, 1))
    B.prism((0, 0, 0), 0.045, 0.040, 6, "helfern_basalt", rot=0.4)      # centre column under the crown
    # charred root crown: open cup holding the heart, roots crawling over the columns into the cracks
    cz = t["crown_z"]
    B.lathe([(0.016, cz + 0.006), (0.034, cz - 0.002), (0.042, cz - 0.018), (0.038, cz - 0.034)],
            "helfern_root", 7, 0.08, rng, 0.2)
    for k in range(t["roots"]):
        az = 2*math.pi*k/t["roots"] + rng.uniform(-0.25, 0.25)
        d = Vector((math.cos(az), math.sin(az), 0)); L = rng.uniform(*t["root_len"])
        bend = Vector((-d.y, d.x, 0))*rng.uniform(-0.02, 0.02)
        pts = [d*0.03 + Vector((0, 0, cz - 0.012)), d*L*0.45 + bend + Vector((0, 0, cz - 0.004 + rng.uniform(0, 0.006))),
               d*L*0.8 - bend + Vector((0, 0, 0.040)), d*L + Vector((0, 0, 0.006))]
        B.tube(pts, [0.013, 0.010, 0.007, 0.003], 5, "helfern_root")
    # glowing heart in the crown
    B.ico((0, 0, t["heart_z"]), (t["heart_r"],)*3, "helfern_heart_dim" if picked else t["heart_mat"], 1, 0.12, rng)
    # fronds: outer arching layer, inner steeper layer (offset half a step)
    layers = ((t["young"], 0),) if picked else ((t["outer"], t["spores"]), (t["inner"], 0))
    for layer, spores in layers:
        n = layer["n"]
        for f in range(n):
            az = 2*math.pi*(f + layer["phase"])/n + rng.uniform(-0.2, 0.2)
            d = Vector((math.cos(az), math.sin(az), 0))
            a0, a1 = (math.radians(x) for x in layer["angle"]); a0 -= math.radians(rng.uniform(0, 8))
            start = d*layer["start_r"] + Vector((0, 0, cz))
            frond(B, rng, rng.uniform(*layer["len"]), d, start, a0, a1, layer["segs"], spores, t)
    if picked: return finish_plant(B, name, [("PickAnchor", (0.0, 0.0, cz))], t)
    # two young fiddleheads in the centre
    for k, (h, az) in enumerate(zip(t["crozier_h"], t["crozier_az"])):
        d = Vector((math.cos(math.radians(az)), math.sin(math.radians(az)), 0))
        crozier(B, d*0.014 + Vector((0, 0, cz - 0.004)), d, h, t["crozier_r"]*(1 - 0.2*k), t["crozier_turns"], t["crozier_w"])
    return finish_plant(B, name, [("PickAnchor", (0.0, 0.0, cz)),
                                  ("EmberAnchor", (0.0, 0.0, t["heart_z"] + t["ember_anchor_dz"]))], t)

# ---------------------------------------------------------------- build + export
def merged(base, over):
    out = dict(base)
    for k, v in over.items():
        out[k] = merged(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out

def lichen_params(scale, density):
    t = dict(T1)
    for k in ("reach_up", "reach_side", "reach_down", "spacing", "beard_w"): t[k] = T1[k]*scale
    t["beard_len"] = tuple(x*scale for x in T1["beard_len"])
    t["card"] = tuple(x*scale for x in T1["card"])
    t["spacing"] = T1["spacing"]*scale/density
    return t

plants = {}
for v, (off, o) in VARIANTS["t1"].items():
    tv = lichen_params(o["scale"], o["density"])
    sk = huldra_skeleton(random.Random(SEED + off), tv)
    if v == "a":                                                  # growth stages: one variant
        for st in range(2):
            plants[f"t1_s{st + 1}"] = huldra(sk, st, t=tv)
        skel = sk
    plants[f"t1_s3_{v}"] = huldra(sk, 2, name=f"plant_t1_s3_{v}", t=tv)
    plants[f"t1_flat_{v}"] = huldra(sk, 2, flat=True, name=f"plant_t1_flat_{v}", t=tv)   # full stage on a flat surface
for k, fn, base, i in (("t2", baldr, T2, 1), ("t3", helfern, T3, 2)):
    for v, (off, o) in VARIANTS[k].items():
        plants[f"{k}_{v}"] = fn(random.Random(SEED + i + off), merged(base, o), f"plant_{k}_{v}")
    plants[f"{k}_picked"] = fn(random.Random(SEED + i), base, f"plant_{k}_picked", picked=True)

log = []
for k, (ob, kids) in plants.items():
    xs = [v.co.x for v in ob.data.vertices]; ys = [v.co.y for v in ob.data.vertices]
    zs = [v.co.z for v in ob.data.vertices]
    log.append(f"TRIS plant_{k}: {tri_count(ob)}  z {min(zs):.3f}..{max(zs):.3f} m  spread {max(xs)-min(xs):.2f} x {max(ys)-min(ys):.2f} m")
    export_fbx(os.path.join(OUT, f"plant_{k}.fbx"), ob)
# compatibility files: variant a exported again under the earlier file and object names (stable for Unity imports)
for fname, src, objname in (("plant_t1_s3", "t1_s3_a", "plant_t1_s3"), ("plant_t1", "t1_s3_a", "plant_t1_s3"),
                            ("plant_t1_flat", "t1_flat_a", "plant_t1_flat"), ("plant_t2", "t2_a", "plant_t2"),
                            ("plant_t3", "t3_a", "plant_t3")):
    ob = plants[src][0]; old = ob.name
    ob.name = objname; ob.data.name = objname
    export_fbx(os.path.join(OUT, f"{fname}.fbx"), ob)
    ob.name = old; ob.data.name = old
    log.append(f"{fname}.fbx = plant_{src} (object named {objname})")
write_log("plants", log)

# ---- preview (1280 x 1340), one row per plant:
# lichen s1 s2 s3a s3b s3c on five 0.5 m trunks | Baldr's Tear a b c d e picked | Helfern a b c d e picked ----
from common import mat
import bpy
PATCH_Z, TR = 1.30, T1["trunk_r"]
import numpy as np
texture("trunk_ref", np.transpose(paint("trunk_ref", "wood", 40, 60, [(0.17, 0.13, 0.11), (0.28, 0.22, 0.18), (0.39, 0.31, 0.25), (0.50, 0.41, 0.33)]), (1, 0, 2)), folder=OUT)
trunk_mat = mat("trunk_ref", (0.20, 0.19, 0.18, 1), rough=0.95)
def on_trunk(ob, x, z, turn=0.0):
    """Place a trunk-curved patch on the trunk whose axis is at (x, TR), turned `turn` radians around that axis."""
    ob.rotation_euler.z = turn
    ob.location = Vector((x, TR, z)) + Matrix.Rotation(turn, 3, 'Z') @ Vector((0, -TR, 0))
row1 = ["t1_s1", "t1_s2", "t1_s3_a", "t1_s3_b", "t1_s3_c"]
X1, DX1, Y2, DX2, Y3, DX3 = -10.0, 0.58, 4.0, 0.38, 8.0, 0.8
trunks = []
for k, key in enumerate(row1):
    x = X1 + (k - 2)*DX1
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=TR, depth=2.2, location=(x, TR, 1.1))
    o = bpy.context.active_object; o.name = f"trunk_ref_{k}"; o.data.materials.append(trunk_mat); trunks.append(o)
    for l in o.data.uv_layers[0].data: l.uv = (l.uv[0]*2.0, l.uv[1]*4.0)
    on_trunk(plants[key][0], x, PATCH_Z)
row2 = ["t2_a", "t2_b", "t2_c", "t2_d", "t2_e", "t2_picked"]
for k, key in enumerate(row2):
    plants[key][0].location = ((k - 2.5)*DX2, Y2, 0); plants[key][0].rotation_euler.z = -0.45   # blossoms 30 deg off the view axis
row3 = ["t3_a", "t3_b", "t3_c", "t3_d", "t3_e", "t3_picked"]
for k, key in enumerate(row3):
    plants[key][0].location = ((k - 2.5)*DX3, Y3, 0); plants[key][0].rotation_euler.z = 0.75
for key in ("t1_flat_a", "t1_flat_b", "t1_flat_c"):              # not in this preview (see v4 for the plank view)
    plants[key][0].location = (0, -30, 0)
g = ground(40.0)
g2 = ground(40.0, (0.16, 0.20, 0.27, 1)); g3 = ground(40.0, (0.085, 0.075, 0.07, 1))
r1 = ruler((X1 - 2.5*DX1, 0.0, 0), height=2.0, band=0.5, r=0.015)
r2 = ruler((-3.2*DX2, Y2 + 0.1, 0))
r3 = ruler((-3.1*DX3, Y3 - 0.3, 0))
def row_lights(c, tag, e=160):
    c = Vector(c)
    return [light("key_" + tag, 'AREA', tuple(c + Vector((1.5, -2.0, 2.0))), e, (1.0, 0.85, 0.7), 1.5, tuple(c)),
            light("fill_" + tag, 'AREA', tuple(c + Vector((-2.2, -1.5, 1.0))), e*0.25, (0.7, 0.8, 1.0), 2.0, tuple(c)),
            light("rim_" + tag, 'AREA', tuple(c + Vector((0.0, 2.0, 1.6))), e*0.5, (1.0, 0.9, 0.8), 1.5, tuple(c))]
L1 = row_lights((X1, 0, PATCH_Z), "lichen", 110)
L2 = row_lights((0, Y2, 0.2), "baldr", 110)
L3 = row_lights((0, Y3, 0.2), "fern", 230)
sky = light("sky", 'SUN', (0.0, 0.0, 5.0), 1.2, (0.9, 0.92, 1.0))
world((0.16, 0.155, 0.15, 1))
both = [g, sky]
render_panels([
    dict(height=420, panels=[dict(width=1280, cam=((X1 - 0.05, -3.55, PATCH_Z + 0.12), (X1 - 0.05, 0, PATCH_Z + 0.04), 42),
         show=both + trunks + [plants[k][0] for k in row1] + [r1] + L1)]),
    dict(height=460, panels=[dict(width=1280, cam=((-0.05, Y2 - 2.85, 0.47), (-0.05, Y2, 0.25), 40),
         show=[g2, sky] + [plants[k][0] for k in row2] + [r2] + L2)]),
    dict(height=460, panels=[dict(width=1280, cam=((-0.2, Y3 - 5.7, 1.35), (-0.2, Y3, 0.20), 40),
         show=[g3, sky] + [plants[k][0] for k in row3] + [r3] + L3)]),
], "preview-plants.png", PREVIEW, "plants.blend")
