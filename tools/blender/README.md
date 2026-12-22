# Procedural assets (Blender)

All scripts run headless from the repo root with Blender 5.2 (or 4.0): `blender -b --python tools/blender/<script>.py`
(1-3 s each). Every script writes into `tools/blender/out/` (gitignored): one FBX per tier, the raw preview render,
a `.blend` and a `<name>.log` with tri counts. The preview is also copied next to the scripts as `preview-*-vN.png`
(committed, 1280x720, Eevee).

| Script | Outputs in `out/` | Committed preview | Pivot | Anchors |
|---|---|---|---|---|
| `make_bottle.py` (v6) | `bottle_t1..3.fbx`, `bottles.blend`, `bottles.log` | `preview-bottles-v6.png` | base | `MistAnchor`, `attach` (neck) |
| `make_bowl.py` (v3) | `bowl_t1..3.fbx`, `bowls.blend`, `bowls.log` | `preview-bowls-v3.png` | base | `attach` (rim, +X) |
| `make_plants.py` (v7) | `plant_t1_s1/s2`, `plant_t1_s3_a/b/c`, `plant_t1_flat_a/b/c`, `plant_t2_a..e`, `plant_t2_picked`, `plant_t3_a..e`, `plant_t3_picked` (+ compatibility `plant_t1_s3`, `plant_t1`, `plant_t1_flat`, `plant_t2`, `plant_t3`), `plants.blend`, `plants.log` | `preview-plants-v7.png` | ground (t1: patch centre on the bark) | `PickAnchor`, `EmberAnchor` (t3) |
| `make_ingredients.py` (v2) | `ingredient_t1..3.fbx`, `ingredients.blend`, `ingredients.log` | `preview-ingredients-v2.png` | base centre (lying as dropped) | `attach` (bounding-box centre) |
| `make_goggles.py` (v5, round L fit) | `goggles_t1..3.fbx`, `goggles.blend`, `goggles.log` | `preview-goggles-v5.png` | helmet joint `Helmet_attach` | `attach` (joint origin) |

## Shared conventions (`common.py`)

- FBX: Y-up, 1 unit = 1 m, flat shading, meshes + empties only; the root object's transform is zeroed during the
  export, so the pivot is the object origin. Blender front (-Y) ends up as Unity +Z (check once after import).
- Anchor empties are created with `common.empty(name, loc, parent)`. In the `.blend` they carry a unique temporary
  name (`MistAnchor__bottle_t1`); `common.export_fbx` renames each to its exact name only while its own FBX is
  written and fails loudly on a clash, so no `.001` suffix can reach Unity.
- Materials are named exactly as the Unity `.mat` files. Table entries are `(colour RGBA, roughness, metallic,
  emission[, alpha])`. Bottles and bowls prefix theirs (`bottle_*`, `bowl_*`); plants use `huldra_*`, `baldr_*`,
  `helfern_*`; goggles use plain names (`bronze`, `silver`, ...).
- `common.Builder(mats, rng)` holds one bmesh with named material slots and the primitives (lathe with optional
  half-step ring twist for cut-glass facets, tube, ico, prism, ring, disc, box, ribbon, bipyramid, torus, raised
  `strokes` for runes). Preview helpers: `ground`, `ruler`, `light`, `camera`, `world`, `render`, `render_panels`
  (several camera views side by side, optionally in rows, in one PNG); `tri_count` and
  `write_log` for the log.

## Tri counts

| Tier | Bottle (incl. 8-tri mist mesh) | Bowl | Plant | Goggles |
|---|---|---|---|---|
| 1 | 995 | 518 | 108 (stages 12 / 60 / 108) | 724 |
| 2 | 539 | 462 | 599 (variants 431-739) | 1318 |
| 3 | 1021 | 518 | 1022 (variants 642-1070) | 1022 |

# Pixel textures (0.5.0 look)

`textures.py` paints every texture procedurally (numpy, deterministic per name): posterised colour ramps, tileable noise, wood
grain, twine, stitches, runes, glowing cracks. A script registers one with `common.texture(<material>, paint(...), density)`;
it is written to `out/textures/<material>.png` (`<material>_e.png` = emission map), `make models` copies it to
`Assets/Textures/`, and `AssetSetup` assigns it to the material of the same name (point filter, uncompressed, white `_Color`).

- Texel size: about 12 mm in game for bottles and bowls (a vanilla item stand shows about 20 texels across), 4 mm for the goggles.
- UVs: `lathe`, `tube`, `ribbon`, `ring` and `bridge` lay them along the shape; other faces are projected with the material's density.
- `Builder.finish(name, smooth=angle)` shades edges flatter than `angle` smooth. Without it a mesh stays flat shaded.
- Shine is painted: metallic stays 0, because metal turned flat white or black in the game's light.
- Without a display or GPU: `IP_RENDER=CYCLES IP_SAMPLES=24 blender -b --python ...` renders the preview on the CPU. The bottle,
  bowl and goggles files of 0.5.0 were built with Blender 4.0; the scripts also keep to the API of 5.2.

# Veil-mead flasks (v6): finished meads

| Tier | Height | Look |
|---|---|---|
| 1 Faint Veil | 0.156 m | dumpy hand-blown green flask in a twine sling, cork |
| 2 Deep Veil | 0.213 m | blue-glazed stoneware jug over raw clay, iron collar, stitched leather strap with a branded Hagalaz rune |
| 3 Shadow Veil | 0.246 m | dark violet flask in a cage of tarnished silver, rune belt (Ansuz in front), silver stopper |

`mist_tN` is an 8-triangle mesh whose material colour tints the cork wisp (`ModelPrefabs.AddMist`); its renderer is disabled.
Knobs: `TIERS` (glass profile, `segs`, `wobble`, `attach_z`), `tier1`/`tier2`/`tier3` (bindings), the colour ramps, `SMOOTH`, `DENSITY`.

# Mead bases (v3): unfermented

One profile for all tiers, `wobble` and `z_jitter` make it more or less rough. Tier 1 pale wood with twine, tier 2 with a stitched
leather binding, tier 3 bog oak with a silver rune rim. Brew, swirl and foam are one painted disc texture. `attach` on the rim at +X.

# Ingredient plants (v7)

Foliage is made of cut-out cards, like vanilla bushes and ferns: a few quads, the leaf shape sits in the alpha channel of the
texture (`textures.lichen`, `beard`, `leaf`, `frond`). `AssetSetup` keeps the alpha, preserves its coverage in the mip levels and
switches culling off, so one quad is visible from both sides. Material names with strand, leaf, petal or frond get
`Custom/Vegetation` (wind). Glowing parts stay solid meshes on `Custom/Creature`, because their emission is verified there. `Custom/Vegetation` also declares `_EmissiveTex`/`_EmissionColor` (Jötunn shader list, 2026-12-22), untested here.

| Tier | Name | Look |
|---|---|---|
| 1 | Huldra's Hair (Huldrelokk) | pale ragged lichen rosettes on the bark with long hanging beards; 3 growth stages, variants a-c, flat versions |
| 2 | Baldr's Tear (Baldrsgrat) | nodding white-blue bell with the glowing tear, a crown of frosted folded leaves, berries, snow mound |
| 3 | Hel's Ember Fern (Helfern) | charred rust-edged fronds (e: ash-grey burnt tips), ember capsules below them, fiddleheads, heart, basalt over lava |

Files, anchors, pivots and variants are the same as before: `plant_t1_s1/s2`, `plant_t1_s3_a/b/c`, `plant_t1_flat_a/b/c`,
`plant_t2_a..e`, `plant_t2_picked`, `plant_t3_a..e`, `plant_t3_picked`, and the compatibility copies of variant a (`plant_t1`,
`plant_t1_s3`, `plant_t1_flat`, `plant_t2`, `plant_t3`). Tier 1: pivot = patch centre on the bark, outward normal = Unity +Z, trunk
radius 0.25 m. The growth stages are cut from one skeleton, so each contains the previous one.

Knobs: `T1` (`spacing`, `card`, `tuft_p`, `beard_*`, `stage_*`), `T2`, `T3` (`frond_w`, `frond_droop`, `spores`, `frond_mat`), `VARIANTS`,
the colour ramps and `DENSITY`.

# Ingredient items (v2)

Same textures and ramps as the plants at a finer density (`DENSITY` 550, shown at x8): a lock of beard lichen tied with twine, one bell
blossom with a leaf and berries, a sprig of charred fern with three ember capsules.

# Ingredient items (v1): harvested pickups

What the player carries after harvesting a plant. Each item lies on the ground as dropped: pivot at the base centre
(lowest point at 0), `attach` empty at the bounding-box centre. Materials are prefixed `ingr_`. Strands, petals and
leaflets are double-sided (two opposite faces, kept out of the normal recalculation via `Builder.keep`); closed parts
are normal single-sided meshes. The preview has a 0.1 m ruler in 0.02 m bands.

| File | Name | Size | Look | Tris |
|---|---|---|---|---|
| `ingredient_t1.fbx` | Huldra's Hair tuft | 0.10 x 0.07 x 0.02 m | 14 grey-green lichen strands in two shades fanning out from two twine wraps, pale tips, cut tops behind the knot, a loose twine end | 345 |
| `ingredient_t2.fbx` | Baldr's Tear | 0.11 x 0.04 x 0.05 m | one white bell blossom lying on its side, faint blue glowing cup and teardrop, short stem, two white berries on a twig | 258 |
| `ingredient_t3.fbx` | Hel's Ember spore | 0.09 x 0.08 x 0.02 m | black frond fragment curled into a flat spiral with sawtooth leaflets around three glowing ember spore capsules | 173 |

Knobs at the top of `make_ingredients.py`: `SEED`, `MATS`, `T1` (`strands`, `length`, `width`, `knot_x`, `tail`),
`T2` (`bell_len`, `bell_r`, `petals`, `stem_len`, `berry_r`), `T3` (`curl_r`, `turns`, `leaflets`, `leaflet_len`,
`leaflet_base`, `capsule_r`). Preview placement, camera and lights at the end.

# Veil goggles (v4): fitted to the vanilla head

Outputs `goggles_t1/t2/t3.fbx`, `preview-goggles.png`, `goggles.blend`, `goggles.log`; the preview is copied to
`tools/blender/preview-goggles-v5.png`: the three goggles on the exported player head (grey), front row and 3/4 row.
Pivot = the vanilla helmet joint `Helmet_attach` (under the Head bone), so the vanilla attach places them on the head;
each FBX has an `attach` empty at that origin. Blender frame: the wearer faces -Y, right eye at -X, Z up.

## Head fit

1. In game, `ip_exportmesh head` writes `head_body.obj` (the local player body, baked) and `head_HelmetLeather.obj`
   (the vanilla leather helmet's `attach` mesh in joint space) to `BepInEx/export/`; copy them to `tools/blender/ref/`
   (gitignored: vanilla-derived, used only to measure and for the preview, never exported or committed).
2. Finding: the helmet OBJ is in joint space (metres), but the body OBJ came out in centimetres in the body's own
   space (y 0..1.79 m standing, not around the joint). `REF_ALIGN` maps it into joint space: scale 0.0095 (cm x the
   reported lossy scale 0.95) and offset (-0.129, -1.603, -0.115) m in OBJ axes, chosen so the eyes sit behind the
   helmet's eye holes and the face just behind its face plate (checked in front and side renders; about 1 cm
   uncertainty). The exporter should be fixed to bake into joint space; then set `REF_ALIGN` to scale 1, offset 0.
3. With `ref/` present the script measures the aligned head and rewrites `head_fit.json` (committed): a polar radius
   table around a vertical head axis (31 heights x 72 angles, 5 mm x 5 deg, fine enough for the ears), a face depth grid (front-most face y over x/z) and the
   helmet eye-hole centre. Without `ref/` it reads `head_fit.json`, so `make models` works anywhere (the preview then
   uses a coarse proxy head built from the table).
4. Placement (round L, after the in-game check of v4: T1/T2 sat slightly low, T3 a few mm off the cheeks):
   - T1/T2 sit `RAISE_12` (8 mm) above the measured eye centre (so at z +0.010, next to the helmet eye holes at
     +0.014). Each rim is tilted to follow the eye socket: its axis is the outward normal of a plane fitted to the
     face inside the rim disc, clamped to `TILT_MAX` (15 deg; the fit asks for about 30 deg outward, which looked
     insect-like). The rim centre stays on the eye's line of sight and moves back until the rim's back face is
     `RIM_GAP` (4 mm) in front of the face everywhere inside the tilted disc. Result: rims 4.6 mm closer than v4.
     Temple blocks, arms, shards and strap ends follow the tilted rim frame; the bridges rest on the nose bridge.
   - Straps run along the head surface `STRAP_OFF` (2.5 mm) off it (radius smoothed outwards over 8 deg / the strap's
     half width 1.2 cm, so they ride over the ears), from the temples (`STRAP_Z[0]` = 4 mm above the eyes) round the
     back above the ears (`STRAP_Z[1]` = 3 cm above the eyes).
   - T3: the half-mask's inner face is `MASK_CLEAR` (3 mm) off the head. Wide smoothing (15 deg / 1.8 cm, max of the
     neighbours) only across the eye sockets, none at the temples, cheeks and forehead; the brow bulge thickens the
     front only. The lens bezels, ember rims and lenses are laid out on the curved mask front by arc length round the
     head, so they bend with the mask at the temples instead of floating there.
   - Every run logs the clearance to the reference head per material (`CLEAR ...`: radial gap to an exact ray cast,
     negative = inside the head); `GOGGLES_FIT_DEBUG=1` adds the T3 mask clearance per row.

Measured (joint space, Blender axes, metres; `goggles.log` prints them on every run):

| Value | Measured |
|---|---|
| eye centres | x = +-0.040, z = +0.002 (eyes 0.080 apart; helmet eye holes at x +-0.040, z +0.014) |
| eye surface | y = -0.077 |
| brow ridge front | y = -0.091 (z +0.012) |
| nose bridge | x 0, y = -0.098, z +0.012 |
| head half-width at the temples | 0.071 (head axis at y -0.005) |
| head radius at the back, strap height | 0.100; front at the brow 0.092 |
| rim centres (round L) | T1 (+-0.040, -0.1046, +0.010), T2 (+-0.040, -0.1028, +0.010), tilted 15 deg outward (v4: y -0.109 / -0.107, untilted, z +0.002) |
| clearance to the head | T1 min 2.5 mm, T2 min 0.7 mm, T3 min 2.3 mm (no vertex inside); T3 mask back 2.5 / 3.2 / 14.6 mm (min / median / max, the max is the bridge over the eye socket by the nose) |

| Tier | Name | Biome | Look | Tris |
|---|---|---|---|---|
| 1 | Watchman's Glass | Black Forest | thick jittered bronze rims, 0.057 m saturated resin-amber lenses (alpha 0.6) domed 3.5 mm proud of the rims, 3 riveted bronze clamps per rim, riveted bronze bridge bar with a twine wrap, wood temple blocks, rough leather strap with a bronze buckle and twine wraps | 684 |
| 2 | Mimir's Glass | Mountains | polished silver rims with raised bezels, 0.057 m saturated ice-blue crystal lenses (alpha 0.6) domed 3.5 mm proud, 3 silver clamps per rim with frost-crystal rivets, high silver bridge arch with a small frost crystal, silver temple arms with frost-crystal shards, dark strap with a silver buckle and wolf-pelt trim | 1346 |
| 3 | Allfather's Eye | Ashlands | black flametal half-mask with brow V and cheek guards, two obsidian lenses in flametal bezels with ember rims, small crest plate in the brow V with an ember Ansuz mark, black leather strap starting under the mask edges with 3 riveted flametal plates per side | 1216 |

Knobs at the top of `make_goggles.py`:
1. Fit: `REF_ALIGN`, `EYE`, `RAISE_12`, `RIM_GAP`, `TILT_MAX`, `STRAP_OFF`, `STRAP_Z`, `MASK_CLEAR` (and `head_fit.json`).
2. `MATS`: colour, roughness, metallic, emission, alpha (`bronze`, `amber_glass`, `silver`, `crystal_glass`, `flametal`, `obsidian_lens`, `ember_rim`, `rune_inlay` ...).
3. `T1`: rim segments/radii/depth/`jitter`, strap size, `lens_r`, `lens_dome`, `lens_back`, `clamps` (angles), `buckle_at` (strap point). `T2`: the same plus `bezel_r`, `fur_tufts`, `fur_len`.
   `T3`: `mask_span` (degrees round the head), `mask_z` (relative to the eyes), thickness, `lens_r`, strap, `plates` (degrees back from each
   mask edge), `plate_len`, `rivets`, `rune_z`, `rune_h`, `crest_w`, `crest_h`.
Preview-only: cameras and lights near the end (rows: front, 3/4, side).

# Known gaps

Flat colours only (no textures yet), emission does not bloom in Eevee 5.x, transparent glass and lens materials
need a transparent shader in Unity, the bottle mist is a preview-only volume.
