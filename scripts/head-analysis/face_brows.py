"""Eyebrow shape keys, material split and a tidier closed eyelid. Run with Blender in background.

    blender -b --factory-startup -P face_brows.py -- <out> <ab> <eyes> <blink> <step>...

<out>    new, existing folder outside this repository (results are written here)
<ab>     folder produced by compare_heads.py (only its lib/ is used)
<eyes>   folder produced by eye_rig.py (eyes.json, rig.json); read only
<blink>  folder produced by eye_blink.py (B_eyes_blink.blend, B_eyes_blink.glb); read only
steps    build, verify, lids, render, video        See docs/head-brows.md.

The eyeballs, the gaze calibration and the existing shape keys are kept.  Added to the head mesh:
a second material for the hair and eight eyebrow shape keys.  A strip of eyelid skin that slides over
the lash paint left behind when the eye closes was tried and is switched off (COVER_LIDS).
"""
import hashlib
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).parent))
split = sys.argv.index("--") + 5
steps, sys.argv = sys.argv[split:], sys.argv[:split]     # the modules below must not see the step names
import eye_blink as blink      # runs none of its own steps; its <cal> is our <blink> folder
import eye_calibrate as gaze
import eye_rig as rig
from eye_rig import CAMERA, EYES, Image, ImageDraw, label, sheet, shoot, unit

out, eyes_dir, base = rig.out, gaze.base, blink.cal
if out in (base, eyes_dir):
    raise ValueError("Write to a new folder")

NAME = "B_brows"
SIDES = {"L": "Left", "R": "Right"}                 # the character's own left and right
ROUGHNESS = dict(skin=0.60, hair=0.40, eye=0.25)    # metallic is 0 everywhere
# closed eyelid
COVER_LIDS = False       # tried and left off: the sliding skin hides part of the line but shows as loose flaps (docs/head-brows.md)
DARK = 0.45              # texture brightness below this is lash or shadow paint
COVER_MARGIN = 0.002     # the sliding skin reaches this far beyond the paint it covers
COVER_MIN = 0.0015       # less paint than this above the ring is left alone
COVER_MAX = 0.012        # only the thin line above the lid: the painted shadows at the corners of the eye stay
COVER_LIFT = 0.0006      # and lies this far above the face
# hair
HAIR_SHARE = 0.5         # a face is hair when more than this share of it is painted hair-brown
HAIR_PATCH = 0.3         # and it belongs to a connected patch of at least this area (the scalp, not a nostril)
# eyebrows
BROW_SHARE = 0.01        # faces with at least this share of eyebrow paint move as one piece
REACH = 0.16             # the skin around a brow follows up to this distance
HAIR_EASE = 0.035        # within this distance of the hair a brow moves less, so its tail does not run into the hairline
RAISE_OUTER = 0.35       # browRaise: the tail, which ends at the hairline, moves this fraction of what the head of the brow moves
LID_EASE = 0.5           # towards an eyelid a vertex moves at most this fraction of its distance to it
RAISE, LOWER, INNER_UP, OUTER_UP = 0.040, 0.026, 0.034, 0.030
LOWER_OUTER = 0.55       # browLower: the tail moves this fraction of what the head of the brow moves
LOWER_IN = 0.006         # and the head of the brow moves this far towards the nose
BROW_KEYS = [kind + side for kind in ("browRaise", "browLower", "browInnerUp", "browOuterUp") for side in SIDES.values()]
KEYS = blink.KEYS + BROW_KEYS


def texels(me, grid=10):
    """Texture colour at points spread over every face: array (faces, points, 3)."""
    image = next(n.image for n in me.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
    w, h = image.size
    px = np.array(image.pixels[:]).reshape(h, w, 4)[:, :, :3]
    uv = np.array([d.uv[:] for d in me.uv_layers.active.data]).reshape(-1, 3, 2)
    bary = np.array([(a, b, grid + 2 - a - b) for a in range(1, grid + 1) for b in range(1, grid + 2 - a)]) / (grid + 2)
    s = np.einsum("kj,njd->nkd", bary, uv)
    return px[np.clip((s[..., 1] * h).astype(int), 0, h - 1), np.clip((s[..., 0] * w).astype(int), 0, w - 1)], bary


def classify(me, co, faces):
    """Share of hair-brown, eyebrow-grey and lip paint per face."""
    c, _ = texels(me)
    lum, r, g, b = c.mean(2), c[..., 0], c[..., 1], c[..., 2]
    hair = (lum < .32) & (r > b * 1.25)
    grey = (lum < .32) & ~hair
    lip = (r > g * 1.35) & (lum > .32) & (g < .62)
    return hair.mean(1), grey.mean(1), lip.mean(1)


def patches(faces, chosen):
    """Connected groups (shared edges) among the chosen faces: list of index arrays."""
    edge_faces = {}
    for f in np.flatnonzero(chosen):
        a, b, c = faces[f]
        for e in ((a, b), (b, c), (c, a)):
            edge_faces.setdefault((min(e), max(e)), []).append(f)
    parent = {f: f for f in np.flatnonzero(chosen)}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for fs in edge_faces.values():
        for f in fs[1:]:
            parent[find(f)] = find(fs[0])
    groups = {}
    for f in parent:
        groups.setdefault(find(f), []).append(f)
    return [np.array(v) for v in groups.values()]


def cover_lids(head, report):
    """Skin that slides over the lash paint left on the face when the eye closes.  No area while the eye is open."""
    me = head.data
    co = np.array([v.co[:] for v in me.vertices], float)
    faces = np.array([f.vertices[:] for f in me.polygons])
    colour, bary = texels(me, 30)
    shapes = {k.name: np.array([d.co[:] for d in k.data], float) for k in me.shape_keys.key_blocks}
    plan = {}
    for key, side in SIDES.items():
        c, r, (ring, lid, rim) = blink.loops_of(co, key)
        closed = shapes["blink" + side]
        moving = np.abs(closed - co).max(1) > 0
        area = np.linalg.norm(np.cross(co[faces[:, 1]] - co[faces[:, 0]], co[faces[:, 2]] - co[faces[:, 0]]), axis=1)
        still = (np.linalg.norm(co[faces].mean(1) - c, axis=1) < r * 1.8) & ~moving[faces].any(1) & (area > 1e-10)
        tree = BVHTree.FromPolygons([Vector(v) for v in co], [tuple(f) for f in faces[still]])
        points = np.einsum("kj,njd->nkd", bary, co[faces[still]]).reshape(-1, 3)
        paint = points[colour[still].reshape(-1, 3).mean(1) < DARK]

        def onto(p):
            where, normal, _, _ = tree.find_nearest(Vector(p))
            normal = np.array(normal) * (1 if np.array(normal) @ (np.array(where) - c) > 0 else -1)
            return np.array(where) + normal * COVER_LIFT

        goal, reach = {}, {}
        for i in range(1, 8):                    # above the ring: as far as the paint goes
            up = unit(co[ring[i]] - co[lid[i]])
            along = unit(co[ring[i + 1]] - co[ring[i - 1]])
            d = paint - co[ring[i]]
            near = (np.abs(d @ along) < .02) & (d @ up > 0) & (np.linalg.norm(d, axis=1) < COVER_MAX)
            reach[i] = float((d @ up)[near].max()) if near.any() else 0.0
            goal[i] = onto(co[ring[i]] + up * (reach[i] + COVER_MARGIN)) if reach[i] > COVER_MIN else None
        goal[0] = goal[8] = None                 # the corners stay as they are
        plan[key] = dict(c=c, ring=ring, lid=lid, goal=goal)
        report[key] = dict(paint_above_ring=[round(reach[i], 4) for i in range(1, 8)])
    skin_uv = {}
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    uv = bm.loops.layers.uv.active
    layers = bm.verts.layers.shape
    made = {}
    for key, side in SIDES.items():
        p = plan[key]
        ring, lid, goal = p["ring"], p["lid"], p["goal"]
        bm.verts.ensure_lookup_table()
        # the colour of the eyelid skin made by eye_blink.py: the UV of a folded face at the ring
        folded = next(f for f in bm.verts[ring[4]].link_faces if f.calc_area() < 1e-12)
        skin = next(l[uv].uv.copy() for l in folded.loops if l.vert.index == ring[4])
        bottom = [bm.verts[lid[0]]] + [bm.verts[ring[i]] for i in range(1, 8)] + [bm.verts[lid[8]]]
        top = []
        for i, v in enumerate(bottom):
            if goal[i] is None:
                top.append(v)
                continue
            new = bm.verts.new(v.co)
            for name in layers.keys():
                new[layers[name]] = Vector(goal[i]) if name == "blink" + side else v.co
            top.append(new)
        fresh = []
        for k in range(8):
            for tri in ((bottom[k], bottom[k + 1], top[k + 1]), (bottom[k], top[k + 1], top[k])):
                if len(set(tri)) == 3:
                    f = bm.faces.new(tri)
                    for l in f.loops:            # a hair's breadth apart in UV, see eye_blink.py
                        l[uv].uv = skin + Vector(((3 * blink.UV_STEP if l.vert in top and l.vert not in bottom else 0), 0))
                    fresh.append(f)
        made[key] = fresh
        report[key]["added_vertices"] = sum(g is not None for g in goal.values())
        report[key]["added_triangles"] = len(fresh)
    # faces look outwards once the eye is closed
    flip = []
    for key, side in SIDES.items():
        layer, c = layers["blink" + side], plan[key]["c"]
        for f in made[key]:
            a, b, d = (np.array(v[layer]) for v in f.verts)
            if np.cross(b - a, d - a) @ ((a + b + d) / 3 - c) < 0:
                flip.append(f)
    bmesh.ops.reverse_faces(bm, faces=flip)
    bm.to_mesh(me)
    bm.free()


def split_materials(head, report):
    me = head.data
    co = np.array([v.co[:] for v in me.vertices], float)
    faces = np.array([f.vertices[:] for f in me.polygons])
    area = np.linalg.norm(np.cross(co[faces[:, 1]] - co[faces[:, 0]], co[faces[:, 2]] - co[faces[:, 0]]), axis=1) / 2
    hair_share, grey_share, lip_share = classify(me, co, faces)
    hair = np.zeros(len(faces), bool)
    dropped = []
    for group in patches(faces, hair_share > HAIR_SHARE):
        if area[group].sum() >= HAIR_PATCH:
            hair[group] = True
        else:
            dropped.append(dict(faces=len(group), area=round(float(area[group].sum()), 4), centre=[round(float(x), 3) for x in co[faces[group]].mean((0, 1))]))
    skin = me.materials[0]
    skin.name = "skin"
    hair_mat = skin.copy()
    hair_mat.name = "hair"
    me.materials.append(hair_mat)
    me.polygons.foreach_set("material_index", hair.astype(int))
    for mat, kind in ((skin, "skin"), (hair_mat, "hair"), (bpy.data.materials["eye"], "eye")):
        shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        shader.inputs["Roughness"].default_value = ROUGHNESS[kind]
        shader.inputs["Metallic"].default_value = 0
    mixed = (hair_share > .1) & (hair_share < .9)
    report["materials"] = dict(
        hair_faces=int(hair.sum()), skin_faces=int((~hair).sum()), hair_area=round(float(area[hair].sum()), 3), skin_area=round(float(area[~hair].sum()), 3),
        dark_patches_kept_as_skin=sorted(dropped, key=lambda d: -d["area"])[:12], dark_patches_kept_as_skin_count=len(dropped),
        eyebrow_faces_in_hair=int((hair & (grey_share > .3)).sum()), lip_faces_in_hair=int((hair & (lip_share > .3)).sum()),
        faces_with_both_hair_and_skin=dict(in_hair=int((mixed & hair).sum()), in_skin=int((mixed & ~hair).sum()),
                                           misfiled_area=round(float((area * np.where(hair, 1 - hair_share, hair_share))[mixed].sum()), 4)))
    return hair


def brow_keys(head, hair, report):
    me = head.data
    co = np.array([v.co[:] for v in me.vertices], float)
    faces = np.array([f.vertices[:] for f in me.polygons])
    _, grey_share, _ = classify(me, co, faces)
    centre = co[faces].mean(1)
    area = np.linalg.norm(np.cross(co[faces[:, 1]] - co[faces[:, 0]], co[faces[:, 2]] - co[faces[:, 0]]), axis=1) / 2
    shapes = {k.name: np.array([d.co[:] for d in k.data], float) for k in me.shape_keys.key_blocks}
    lid_moves = np.zeros(len(co), bool)
    for name in blink.KEYS:
        lid_moves |= np.abs(shapes[name] - co).max(1) > 0
    pinned = np.zeros(len(co), bool)
    hair_vertices = np.zeros(len(co), bool)
    hair_vertices[np.unique(faces[hair])] = True             # the hair keeps its shape
    lid_vertices = lid_moves.copy()                          # and so do the eyelid loops
    for key in SIDES:
        for loop in blink.loops_of(co, key)[2]:
            for v in loop:
                lid_vertices |= np.linalg.norm(co - co[v], axis=1) < 1e-7      # with the folded vertices that share its place
    colour, _ = texels(me)
    painted = (colour.mean(2) < DARK).mean(1) > .02          # lash and shadow paint around the eyes must not be stretched
    for key in SIDES:
        c, r, _ = blink.loops_of(co, key)
        lid_vertices[np.unique(faces[painted & (np.linalg.norm(centre - c, axis=1) < r * 1.9) & (grey_share < BROW_SHARE)])] = True
    pinned = hair_vertices | lid_vertices
    neighbours = [set() for _ in co]
    for a, b, c in faces:
        neighbours[a] |= {b, c}
        neighbours[b] |= {a, c}
        neighbours[c] |= {a, b}
    targets = {}
    for key, side in SIDES.items():
        sign = 1 if key == "L" else -1
        mine = (grey_share >= .05) & (centre[:, 1] < -.3) & (centre[:, 2] > 0) & (centre[:, 2] < .35) & (centre[:, 0] * sign > 0)
        group = max(patches(faces, mine), key=lambda g: area[g].sum())
        solid = np.unique(faces[group[grey_share[group] >= BROW_SHARE]])
        touching = dict(hair=int(hair_vertices[solid].sum()), eyelid=int(lid_vertices[solid].sum()))
        solid = solid[~pinned[solid]]                        # a brow vertex shared with the hair or an eyelid stays where it is
        normal = unit(np.sum([np.cross(co[b] - co[a], co[d] - co[a]) for a, b, d in faces[group]], axis=0))
        normal *= 1 if normal[1] < 0 else -1
        up = unit(np.array([0, 0, 1]) - normal[2] * normal)             # up, along the forehead
        inward = unit(np.array([-sign, 0, 0]) - normal[0] * -sign * normal)
        # how much each vertex follows: 1 on the brow, fading to 0 at the hair, the eyelids and REACH away
        distance = np.linalg.norm(co[:, None] - co[solid][None], axis=2).min(1)
        free = (distance < REACH) & ~pinned
        free[solid] = False
        to_hair = np.linalg.norm(co[:, None] - co[hair_vertices][None], axis=2).min(1)
        to_lid = np.linalg.norm(co[:, None] - co[lid_vertices][None], axis=2).min(1)
        ease = np.clip(to_hair / HAIR_EASE, 0, 1)
        ease = ease * ease * (3 - 2 * ease)
        weight = np.zeros(len(co))
        weight[solid] = ease[solid]
        ids = np.flatnonzero(free)
        for _ in range(600):
            weight[ids] = [np.mean([weight[n] for n in neighbours[v]]) for v in ids]
        x = np.abs(co[:, 0])
        along = np.clip((x - x[solid].min()) / np.ptp(x[solid]), 0, 1)   # 0 at the head of the brow (nose side), 1 at its tail
        t = along[:, None]

        def moves(weight):
            w = weight[:, None]
            down = np.minimum(weight, LID_EASE * to_lid / LOWER)[:, None]       # lowering squeezes the skin above the eyelid
            return {"browRaise": up * RAISE * (1 - (1 - RAISE_OUTER) * t * t) * w,
                    "browLower": (-up * LOWER * (1 - (1 - LOWER_OUTER) * t) + inward * LOWER_IN * (1 - t)) * down,
                    "browInnerUp": up * INNER_UP * (1 - t) ** 1.5 * w, "browOuterUp": up * OUTER_UP * t ** 1.5 * w}

        # needle-thin faces turn over when their corners move by different amounts: let those corners move together
        rest = np.cross(co[faces[:, 1]] - co[faces[:, 0]], co[faces[:, 2]] - co[faces[:, 0]])
        evened = set()
        for attempt in range(20):
            bad = np.zeros(len(faces), bool)
            for delta in moves(weight).values():
                p = co + delta
                now = np.cross(p[faces[:, 1]] - p[faces[:, 0]], p[faces[:, 2]] - p[faces[:, 0]])
                bad |= (area > 1e-10) & ((now * rest).sum(1) < .3 * np.linalg.norm(now, axis=1) * np.linalg.norm(rest, axis=1))
            if not bad.any():
                break
            for f in np.flatnonzero(bad):
                corners = faces[f][~pinned[faces[f]]]
                weight[corners] = weight[corners].max() if attempt < 10 and not pinned[faces[f]].any() else weight[faces[f]].min()
                evened.add(int(f))
        for kind, delta in moves(weight).items():
            targets[kind + side] = delta
        report["brow_" + key] = dict(faces=int(len(group)), solid_vertices=int(len(solid)), brow_vertices_shared_with=touching, following_vertices=int((weight > 1e-3).sum() - len(solid)), brow_vertices_moving_fully=int((weight[solid] > .99).sum()),
                                     brow_to_eyelid=round(float(to_lid[solid].min()), 4), thin_faces_evened=len(evened), faces_still_turning=int(bad.sum()),
                                     up=[round(float(v), 3) for v in up], width=round(float(np.ptp(x[solid])), 3),
                                     height=round(float(np.ptp(co[solid] @ up)), 3))
    for name in BROW_KEYS:
        block = head.shape_key_add(name=name)
        block.slider_min, block.slider_max = 0, 1
        for v in np.flatnonzero(np.abs(targets[name]).max(1) > 1e-7):
            block.data[v].co = co[v] + targets[name][v]
        block.value = 0


def build():
    bpy.ops.wm.open_mainfile(filepath=str(base / "B_eyes_blink.blend"))
    head = bpy.data.objects["head"]
    report = {}
    if COVER_LIDS:
        cover_lids(head, report)
    hair = split_materials(head, report)
    brow_keys(head, hair, report)
    report["triangles"] = len(head.data.polygons)
    report["vertices"] = len(head.data.vertices)
    bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{NAME}.blend"))
    bpy.ops.export_scene.gltf(filepath=str(out / f"{NAME}.glb"), export_image_format="AUTO", export_vertex_color="MATERIAL",
                              export_extras=True, export_morph=True, export_morph_normal=True, export_animations=False)
    report["glb_bytes_as_exported"] = (out / f"{NAME}.glb").stat().st_size
    blink.sparse_normals(out / f"{NAME}.glb")
    report["glb_bytes"] = (out / f"{NAME}.glb").stat().st_size
    (out / "build.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


def set_keys(suffix="", **values):
    """Shape keys of every head part of one imported model (the GLB has one mesh part per material)."""
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith("head") and o.name.endswith(suffix) and o.data.shape_keys:
            for block in o.data.shape_keys.key_blocks[1:]:
                block.value = values.get(block.name, 0)
    bpy.context.view_layer.update()


def face(suffix="", blink_=(0, 0), follow=True, brows=None, **how):
    """Gaze, lids and brows together.  blink_ = (left, right); brows = {"browRaiseLeft": 1, ...}."""
    used = gaze.aim(suffix, **how)
    values = dict(brows or {})
    for key, side, b in (("L", "Left", blink_[0]), ("R", "Right", blink_[1])):
        pitch = used[key][1] if follow else 0
        values["blink" + side] = b
        values["lidUp" + side] = max(0, pitch) / rig.PITCH_LIMIT * (1 - b)
        values["lidDown" + side] = max(0, -pitch) / rig.PITCH_LIMIT * (1 - b)
    set_keys(suffix, **values)
    return values


def both(**kinds):
    return {kind + side: v for kind, v in kinds.items() for side in SIDES.values()}


EXPRESSIONS = [("neutral", {}), ("surprise: both brows raised", both(browRaise=1)), ("focus: both brows lowered", both(browLower=1)),
               ("question: left raised, right lowered a little", dict(browRaiseLeft=1, browLowerRight=.4)),
               ("question: right raised, left lowered a little", dict(browRaiseRight=1, browLowerLeft=.4)),
               ("worry: inner ends up", both(browInnerUp=1)), ("stern: lowered, tails up", both(browLower=1, browOuterUp=.6)), ("raised halfway", both(browRaise=.5))]


def tile(prefix, text, size=400, upper=False, **how):
    face(**how)
    eyes = bpy.data.objects["head_root"].matrix_world @ (EYES + Vector((0, 0, .06 if upper else 0)))
    shoot(out / f"cache/{prefix}_head.png", CAMERA, (0, 0, 0), (size, size), lens=95)
    shoot(out / f"cache/{prefix}_eyes.png", CAMERA, eyes, (960, 480 if upper else 360), lens=250 if not upper else 210)
    close = Image.open(out / f"cache/{prefix}_eyes.png")
    close = close.resize((size, size * close.size[1] // close.size[0]))
    im = Image.new("RGB", (size, size + close.size[1]))
    im.paste(Image.open(out / f"cache/{prefix}_head.png"))
    im.paste(close, (0, size))
    return label(im, text)


def load(path):
    scene = blink.load(path)
    return scene


def lids():
    """The closed eyelid before and after, both eyes together and each eye large."""
    views = dict(front=((0, -1, 0), .8), above=((0, -1, .9), .8), left45=((-.7071, -.7071, 0), .8), right45=((.7071, -.7071, 0), .8))
    side_by_side("lids_before_after.png", [(f"blink {b:g} / {v}", dict(blink_=(b, b), follow=False), views[v])
                                           for b, v in ((1, "front"), (1, "above"), (1, "left45"), (1, "right45"), (.5, "front"), (.75, "front"), (0, "front"))])
    info = json.loads((eyes_dir / "rig.json").read_text())
    tiles = {}
    for tag, path in (("before", base / "B_eyes_blink.glb"), ("after", out / f"{NAME}.glb")):
        load(path)
        for b in (1, .75, .5, .25, 0):
            face(blink_=(b, b), follow=False)
            for key in "RL":
                c = Vector(info[key]["center"])
                shoot(out / "cache/lid.png", c + Vector((0, -3, 0)), c, (720, 480), ortho=.42)
                tiles[b, key, tag] = label(Image.open(out / "cache/lid.png").convert("RGB"), f"{tag} / blink {b:g} / eye_{key}")
    sheet(out / "lids_closeup.png", [tiles[b, key, tag] for b in (1, .75, .5, .25, 0) for key in "RL" for tag in ("before", "after")], 4)


def side_by_side(name, shots):
    """Same views of B_eyes_blink (before) and the new model (after)."""
    rows = []
    for tag, path in (("before", base / "B_eyes_blink.glb"), ("after", out / f"{NAME}.glb")):
        load(path)
        row = []
        for text, how, view in shots:
            face(**how)
            offset, scale = view
            eyes = Vector((0, -.53, -.05))
            shoot(out / "cache/pair.png", eyes + Vector(offset).normalized() * 3, eyes, (960, 400), ortho=scale)
            row.append(label(Image.open(out / "cache/pair.png").convert("RGB").resize((720, 300)), f"{tag} / {text}"))
        rows.append(row)
    sheet(out / name, [t for pair in zip(*rows) for t in pair], 2)


def studio():
    """The lights of material_gloss.py, to judge the roughness."""
    scene = bpy.context.scene
    for o in [o for o in bpy.data.objects if o.type == "LIGHT"]:
        bpy.data.objects.remove(o)
    for rotation, energy, angle in (((.95, 0, -.6), 1.9, 12), ((1.2, 0, .9), .5, 40), ((-1.0, 0, 2.6), 1.8, 12)):
        bpy.ops.object.light_add(type="SUN", rotation=rotation)
        bpy.context.object.data.energy = energy
        bpy.context.object.data.angle = math.radians(angle)
    world = scene.world = bpy.data.worlds.new("Gloss")
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    coord, parts, ramp = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeSeparateXYZ"), nodes.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value, ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = -1, .15, .8
    links.new(coord.outputs["Generated"], parts.inputs["Vector"])
    links.new(parts.outputs["Z"], ramp.inputs["Value"])
    links.new(ramp.outputs["Result"], nodes["Background"].inputs["Strength"])
    nodes["Background"].inputs["Color"].default_value = (.8, .82, .86, 1)
    scene.cycles.samples, scene.cycles.max_bounces = 48, 4


def render():
    d = -CAMERA.y + EYES.y
    x, z = d * math.tan(math.radians(25)), d * math.tan(math.radians(15))
    look = dict(front=dict(target=CAMERA), left=dict(target=CAMERA + Vector((-x, 0, 0))), right=dict(target=CAMERA + Vector((x, 0, 0))),
                up=dict(target=CAMERA + Vector((0, 0, z))), down=dict(target=CAMERA + Vector((0, 0, -z))))
    # 1. the closed eyelid, before and after
    lids()
    # 2. materials: which faces are hair, and the look under the lights of the gloss comparison
    load(out / f"{NAME}.glb")
    tiles = []
    hair = next(m for m in bpy.data.materials if m.name.startswith("hair"))
    shader = next(n for n in hair.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    link = shader.inputs["Base Color"].links[0]
    source = link.from_socket
    hair.node_tree.links.remove(link)
    shader.inputs["Base Color"].default_value = (.1, .5, 1, 1)
    gaze.aim()
    for text, where in (("front", (0, -1, 0)), ("left45", (-.7071, -.7071, 0)), ("right45", (.7071, -.7071, 0)), ("left side", (-1, 0, 0)), ("back", (0, 1, 0)), ("top", (0, -.3, 1))):
        shoot(out / "cache/mask.png", Vector(where).normalized() * 3, (0, 0, 0), (480, 480), ortho=2.3)
        tiles.append(label(Image.open(out / "cache/mask.png").convert("RGB"), f"hair material in blue / {text}"))
    sheet(out / "materials_mask.png", tiles, 3)
    hair.node_tree.links.new(source, shader.inputs["Base Color"])
    tiles = []
    for tag, path in (("before: all 0.85", base / "B_eyes_blink.glb"), ("after: skin 0.60 / hair 0.40 / eyes 0.25", out / f"{NAME}.glb")):
        load(path)
        studio()
        for text, yaw in (("front", 0), ("turned 45", 45), ("turned -45", -45)):
            gaze.aim(head_yaw=yaw)
            shoot(out / "cache/gloss.png", (0, -8, 0), (0, 0, 0), (560, 600), ortho=2.25)
            tiles.append(label(Image.open(out / "cache/gloss.png").convert("RGB"), f"{tag} / {text}"))
    sheet(out / "materials_before_after.png", tiles, 3)
    # 3. expressions
    load(out / f"{NAME}.glb")
    sheet(out / "expressions.png", [tile(f"e{i}", text, size=480, upper=True, brows=brows, target=CAMERA) for i, (text, brows) in enumerate(EXPRESSIONS)], 4)
    singles = [tile(f"k{name}", f"{name} = 1", size=400, upper=True, brows={name: 1}, target=CAMERA) for name in BROW_KEYS]
    sheet(out / "brow_keys.png", singles, 4)
    tiles = []
    for text, brows in (("neutral", {}), ("both raised", both(browRaise=1)), ("both lowered", both(browLower=1))):
        face(brows=brows)
        for a in (-45, 45, -90):
            s, c = math.sin(math.radians(a)), math.cos(math.radians(a))
            shoot(out / "cache/turn.png", Vector((s, -c, 0)) * 3, (0, 0, 0), (480, 480), ortho=2.08)
            tiles.append(label(Image.open(out / "cache/turn.png").convert("RGB"), f"{text} / {a:+d}"))
    sheet(out / "expressions_turned.png", tiles, 3)
    # 4. brows with gaze and with blinks
    combos = [("raised + look up", both(browRaise=1), look["up"], 0), ("raised + look left", both(browRaise=1), look["left"], 0),
              ("lowered + look down", both(browLower=1), look["down"], 0), ("lowered + look right", both(browLower=1), look["right"], 0),
              ("lowered + look up", both(browLower=1), look["up"], 0), ("question + look left", dict(browRaiseLeft=1, browLowerRight=.4), look["left"], 0),
              ("raised + blink 0.5", both(browRaise=1), look["front"], .5), ("raised + blink 1", both(browRaise=1), look["front"], 1),
              ("lowered + blink 0.5", both(browLower=1), look["front"], .5), ("lowered + blink 1", both(browLower=1), look["front"], 1),
              ("inner up + blink 1", both(browInnerUp=1), look["front"], 1), ("lowered + head 30 + blink 0.5", both(browLower=1), dict(head_yaw=30, target=CAMERA), .5)]
    sheet(out / "brows_gaze_blink.png", [tile(f"c{i}", text, size=400, upper=True, brows=brows, blink_=(b, b), **how) for i, (text, brows, how, b) in enumerate(combos)], 4)


def verify():
    info = json.loads((eyes_dir / "rig.json").read_text())
    inputs = (base / "B_eyes_blink.blend", base / "B_eyes_blink.glb")
    report = {"inputs": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}}

    def read(name):
        me = bpy.data.objects[name].data
        co = np.array([v.co[:] for v in me.vertices], float)
        layer = me.uv_layers.active.data if me.uv_layers.active else None
        tris = set()
        for f in me.polygons:
            corners = [tuple(np.round(co[me.loops[l].vertex_index], 6)) + (tuple(np.round(layer[l].uv, 6)) if layer else ()) for l in f.loop_indices]
            k = corners.index(min(corners))
            tris.add(tuple(corners[k:] + corners[:k]))
        keys = {k.name: np.array([d.co[:] for d in k.data], float) for k in me.shape_keys.key_blocks} if me.shape_keys else {}
        return me, co, tris, keys

    bpy.ops.wm.open_mainfile(filepath=str(base / "B_eyes_blink.blend"))
    old = {n: read(n) for n in ("head", "eye_L", "eye_R")}
    old_place = {n: bpy.data.objects[n].matrix_world.copy() for n in ("eye_L", "eye_R")}
    old_count = len(old["head"][0].polygons)
    bpy.ops.wm.open_mainfile(filepath=str(out / f"{NAME}.blend"))
    me, co, tris, shape = read("head")
    n_old = len(old["head"][1])
    faces = np.array([f.vertices[:] for f in me.polygons])
    material = np.array([f.material_index for f in me.polygons])
    area = np.linalg.norm(np.cross(co[faces[:, 1]] - co[faces[:, 0]], co[faces[:, 2]] - co[faces[:, 0]]), axis=1) / 2
    report["open_shape"] = dict(
        old_triangles_kept=len(old["head"][2] & tris), old_triangles=len(old["head"][2]), triangles=len(me.polygons),
        new_triangles=len(me.polygons) - old_count, new_triangles_have_no_area=bool((area[old_count:] < 1e-10).all()),
        old_vertices_unmoved=bool(np.abs(co[:n_old] - old["head"][1]).max() == 0),
        eyes_identical=all(read(n)[2] == old[n][2] and bpy.data.objects[n].matrix_world == old_place[n] for n in ("eye_L", "eye_R")))
    report["old_keys_unchanged"] = {name: bool(np.abs(shape[name][:n_old] - old["head"][3][name]).max() == 0) for name in blink.KEYS}
    report["materials"] = {m.name: dict(faces=int((material == i).sum()),
                                        roughness=round(next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Roughness"].default_value, 3),
                                        metallic=next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Metallic"].default_value)
                           for i, m in enumerate(me.materials)}
    hair_vertices = np.unique(faces[material == 1])
    centres = {key: np.array(info[key]["center"]) for key in SIDES}
    radius = {key: info[key]["radius"] for key in SIDES}
    for key, side in SIDES.items():
        c, r, (ring, lid, rim) = blink.loops_of(co, key)
        sign = 1 if key == "L" else -1
        mine = np.flatnonzero(co[:, 0] * sign > 0)
        entry = {}
        for kind in ("browRaise", "browLower", "browInnerUp", "browOuterUp"):
            delta = shape[kind + side] - co
            moved = np.flatnonzero(np.abs(delta).max(1) > 1e-7)
            entry[kind] = dict(moved_vertices=len(moved), largest_move=round(float(np.linalg.norm(delta, axis=1).max()), 4),
                               stays_on_its_side_beyond_the_middle=round(float((co[moved, 0] * sign).min()), 3),
                               moves_hair=bool(np.isin(moved, hair_vertices).any()),
                               moves_eyelids=bool(np.isin(moved, np.concatenate([ring, lid, rim])).any() or (np.linalg.norm(co[moved] - c, axis=1) < r * 1.05).any()))
        report["brows_" + key] = entry
        closed = shape["blink" + side]
        report["lids_" + key] = dict(closed_gap_between_lid_edges=max(float(np.linalg.norm(closed[lid[i]] - closed[lid[16 - i]])) for i in range(1, 8)),
                                     cover_vertices=int((np.abs(closed - co).max(1) > 0)[n_old:][(co[n_old:, 0] * sign > 0)].sum()))
    # every combination a controller can make: no face turns over, nothing but the eyelid walls enters an eyeball
    def posed(values):
        return co + sum((shape[name] - co) * v for name, v in values.items())

    lid_states = [{}, both(blink=1), both(blink=.5), both(lidUp=1), both(lidDown=1)]
    extremes = [("raise + inner up", both(browRaise=1, browInnerUp=1)), ("lower + inner up", both(browLower=1, browInnerUp=1)), ("raise + outer up", both(browRaise=1, browOuterUp=1))]
    named = EXPRESSIONS + [(name, {name: 1}) for name in BROW_KEYS] + extremes
    brow_states = [b for _, b in named]
    turned_by_state = {}
    normal = lambda p: np.cross(p[faces[:, 1]] - p[faces[:, 0]], p[faces[:, 2]] - p[faces[:, 0]])
    rest = normal(co)
    solid = area > 1e-10
    walls = np.zeros(len(faces), bool)
    for key in SIDES:
        walls |= np.isin(faces, blink.loops_of(co, key)[2][2]).any(1)
    near_eye = {key: (np.linalg.norm(co[faces].mean(1) - centres[key], axis=1) < radius[key] * 1.6) & ~walls for key in SIDES}
    turned, worst_turn, low = 0, 1.0, {key: 1.0 for key in SIDES}
    turned_faces = {}
    squeeze = 1.0
    for (state, _), brows in zip(named, brow_states):
        only = posed(brows)
        ratio = np.linalg.norm(normal(only), axis=1)[solid] / np.linalg.norm(rest, axis=1)[solid]
        squeeze = min(squeeze, float(ratio.min()))
        cosine = (unit_rows(normal(only)[solid]) * unit_rows(rest[solid])).sum(1)
        turned += int((cosine < 0).sum())
        turned_by_state[state] = int((cosine < 0).sum())
        for f in np.flatnonzero(solid)[cosine < 0]:
            turned_faces[int(f)] = dict(centre=[round(float(v), 3) for v in co[faces[f]].mean(0)], area=float(area[f]), material=int(material[f]))
        worst_turn = min(worst_turn, float(cosine.min()))
        for lids in lid_states:
            p = posed({**brows, **lids})
            for key in SIDES:
                pts = blink.sampled(p[faces[near_eye[key]]])
                low[key] = min(low[key], float((np.linalg.norm(pts - centres[key], axis=1) - radius[key]).min()))
    report["combinations"] = dict(brow_states=len(brow_states), lid_states=len(lid_states), faces_turned_over_by_brows=turned, turned_by_state=turned_by_state,
                                  turned_faces=list(turned_faces.values())[:30], smallest_cosine_to_rest_normal=round(worst_turn, 3), smallest_face_area_ratio=round(squeeze, 3),
                                  clearance_over_ball={k: round(v, 5) for k, v in low.items()})
    # the GLB as a viewer reads it
    g, views = blink.read_glb(out / f"{NAME}.glb")
    mesh = next(m for m in g["meshes"] if m["name"] == "head")
    report["glb"] = dict(bytes=(out / f"{NAME}.glb").stat().st_size, target_names=mesh["extras"]["targetNames"], default_weights=mesh.get("weights"),
                         animations=len(g.get("animations", [])), parts=len(mesh["primitives"]),
                         materials=[dict(name=m["name"], roughness=round(m["pbrMetallicRoughness"].get("roughnessFactor", 1), 3),
                                         metallic=m["pbrMetallicRoughness"].get("metallicFactor", 1), double_sided=m.get("doubleSided", False),
                                         texture="baseColorTexture" in m["pbrMetallicRoughness"]) for m in g["materials"]],
                         images=len(g["images"]), node_extras={n["name"]: n.get("extras") for n in g["nodes"] if "extras" in n})

    def accessor(i):
        a = g["accessors"][i]
        kind = {5126: "<f4", 5121: "u1", 5123: "<u2", 5125: "<u4"}[a["componentType"]]
        width = {"VEC3": 3, "VEC2": 2, "SCALAR": 1}[a["type"]]
        data = np.zeros((a["count"], width), kind) if "bufferView" not in a else np.frombuffer(views[a["bufferView"]], kind).reshape(-1, width).copy()
        if "sparse" in a:
            sp = a["sparse"]
            rows = np.frombuffer(views[sp["indices"]["bufferView"]], {5121: "u1", 5123: "<u2", 5125: "<u4"}[sp["indices"]["componentType"]])[:sp["count"]]
            data[rows] = np.frombuffer(views[sp["values"]["bufferView"]], kind).reshape(-1, width)[:sp["count"]]
        return data

    worst, lengths = {}, []
    for prim in mesh["primitives"]:
        pos, nor, idx = accessor(prim["attributes"]["POSITION"]), accessor(prim["attributes"]["NORMAL"]), accessor(prim["indices"]).reshape(-1, 3)
        lengths += [float(np.linalg.norm(nor, axis=1).min()), float(np.linalg.norm(nor, axis=1).max())]
        for name, target in zip(mesh["extras"]["targetNames"], prim["targets"]):
            p1, n1 = pos + accessor(target["POSITION"]), nor + accessor(target["NORMAL"])
            tri = idx[(np.abs(p1 - pos)[idx].max((1, 2)) > 0)]
            geo = np.cross(p1[tri[:, 1]] - p1[tri[:, 0]], p1[tri[:, 2]] - p1[tri[:, 0]])
            ok = np.linalg.norm(geo, axis=1) > 1e-9
            if ok.any():
                stored = unit_rows(n1[tri[ok][:, 0]])
                worst[name] = max(worst.get(name, 0), float(np.degrees(np.arccos(np.clip((unit_rows(geo[ok]) * stored).sum(1), -1, 1))).max()))
    report["glb"]["morph_normal_error_deg"] = {k: round(v, 3) for k, v in worst.items()}
    report["glb"]["normal_lengths"] = [round(min(lengths), 5), round(max(lengths), 5)]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(out / f"{NAME}.glb"))
    objs = bpy.data.objects
    for o in objs:
        o.rotation_mode = "XYZ"
    bpy.context.view_layer.update()
    heads = [o for o in objs if o.type == "MESH" and o.name.startswith("head")]
    report["glb"]["nodes"] = {o.name: (o.parent.name if o.parent else None) for o in objs}
    report["glb"]["triangles"] = {o.name: len(o.data.polygons) for o in objs if o.type == "MESH"}
    report["glb"]["imported_materials"] = {o.name: {m.name: sum(f.material_index == i for f in o.data.polygons) for i, m in enumerate(o.data.materials)} for o in objs if o.type == "MESH"}
    report["glb"]["shape_keys"] = {o.name: [k.name for k in o.data.shape_keys.key_blocks] for o in heads}

    def evaluated():
        rows = []
        for o in heads:
            ob = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
            rows.append(np.array([v.co[:] for v in ob.data.vertices], float))
        return np.concatenate(rows)

    rest = evaluated()
    left = rest[:, 0] > 0
    sides = {}
    for name in ("blinkLeft", "blinkRight", "browRaiseLeft", "browRaiseRight", "browLowerLeft", "browLowerRight"):
        set_keys(**{name: 1})
        moved = np.abs(evaluated() - rest).max(1) > 1e-7
        sides[name] = dict(left=int(moved[left].sum()), right=int(moved[~left].sum()))
    report["glb"]["keys_move"] = sides
    for key in "LR":
        eye = objs["eye_" + key]
        ec = np.array([v.co[:] for v in eye.data.vertices])
        col = eye.data.color_attributes[0]
        dark = sorted({eye.data.loops[i].vertex_index for i, c in enumerate(col.data) if max(c.color[:3]) < .1})
        axis = unit(ec[dark].mean(0))
        report["glb"][key] = dict(rest_rotation=[round(math.degrees(a), 6) for a in eye.rotation_euler], extras_gaze_offset_deg=eye.get("gaze_offset_deg"),
                                  iris_axis_outward_deg=round(float(math.degrees(math.atan2(axis[0], -axis[1])) * (1 if key == "L" else -1)), 4),
                                  origin_error=float((eye.matrix_world.translation - Vector(info[key]["center"])).length))
    set_keys(blinkLeft=1, browRaiseLeft=1, browLowerRight=1)
    before = evaluated()
    still = objs["eye_R"].matrix_world.copy()
    objs["eye_L"].rotation_euler = (math.radians(-10), 0, math.radians(20))
    bpy.context.view_layer.update()
    sight = objs["eye_L"].matrix_world.to_3x3() @ Vector((0, -1, 0))
    report["glb"]["keys_with_gaze"] = dict(head_unchanged_by_eye_turn=bool(np.abs(evaluated() - before).max() == 0), eye_R_unmoved=bool(still == objs["eye_R"].matrix_world),
                                          eye_L_line_of_sight=[round(math.degrees(math.atan2(sight.x, -sight.y)), 4), round(math.degrees(math.asin(sight.z)), 4)])
    # open eyes, neutral brows: pixel difference against B_eyes_blink with the roughness set equal
    shots = [("front", CAMERA, (0, 0, 0), (640, 640), dict(lens=95)), ("eyes", CAMERA, EYES, (960, 360), dict(lens=250)),
             ("left45", Vector((-.7071, -.7071, 0)) * 3, (0, 0, 0), (640, 640), dict(ortho=2.08)), ("right45", Vector((.7071, -.7071, 0)) * 3, (0, 0, 0), (640, 640), dict(ortho=2.08)),
             ("eyes_left45", Vector((0, -.53, -.05)) + Vector((-.7071, -.7071, 0)) * 3, (0, -.53, -.05), (960, 360), dict(ortho=.8)),
             ("eyes_right45", Vector((0, -.53, -.05)) + Vector((.7071, -.7071, 0)) * 3, (0, -.53, -.05), (960, 360), dict(ortho=.8)),
             ("back", Vector((0, 1, 0)) * 3, (0, 0, 0), (640, 640), dict(ortho=2.08))]
    pictures = {}
    for tag, path in (("old", base / "B_eyes_blink.glb"), ("new", out / f"{NAME}.glb")):
        load(path)
        for m in bpy.data.materials:
            for n in m.node_tree.nodes if m.node_tree else []:
                if n.type == "BSDF_PRINCIPLED":
                    n.inputs["Roughness"].default_value = .85
        gaze.aim(target=CAMERA)
        for name, where, at, size, how in shots:
            shoot(out / f"cache/same_{tag}_{name}.png", where, at, size, **how)
            pictures[tag, name] = np.asarray(Image.open(out / f"cache/same_{tag}_{name}.png").convert("RGB")).astype(int)
    report["open_render_difference_at_equal_roughness"] = {
        name: dict(max=int(np.abs(pictures["old", name] - pictures["new", name]).max()),
                   pixels_over_2=int((np.abs(pictures["old", name] - pictures["new", name]).max(2) > 2).sum())) for name, *_ in shots}
    report["inputs_unchanged"] = report["inputs"] == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    (out / "verify.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


def unit_rows(a):
    return a / np.maximum(np.linalg.norm(a, axis=1), 1e-30)[:, None]


def video():
    """Brows with gaze shifts and blinks, 14 s."""
    scene = load(out / f"{NAME}.glb")
    fps = 30
    d = -CAMERA.y + EYES.y
    x, z = d * math.tan(math.radians(25)), d * math.tan(math.radians(15))
    ease = blink.ease

    def track(t, stops):
        """Linear-eased interpolation through (time, value...) stops."""
        i = max(k for k, s in enumerate(stops) if s[0] <= t)
        a, b = stops[i], stops[min(i + 1, len(stops) - 1)]
        w = ease((t - a[0]) / (b[0] - a[0])) if b[0] > a[0] else 0
        return [a[k] + (b[k] - a[k]) * w for k in range(1, len(a))]

    # seconds, target x, target z, head yaw
    look = [(0, 0, 0, 0), (1.5, 0, 0, 0), (1.8, 0, z, 0), (3.2, 0, z, 0), (3.5, 0, 0, 0), (5.0, 0, 0, 0), (5.3, 0, -z, 0), (6.6, 0, -z, 0), (6.9, 0, 0, 0),
            (8.0, 0, 0, 0), (8.3, -x, 0, 0), (9.6, -x, 0, 0), (9.9, x, 0, 0), (11.0, x, 0, 0), (11.3, 0, 0, 0), (12.0, 0, 0, 20), (13.0, 0, 0, 0), (14, 0, 0, 0)]
    # seconds, raise L, raise R, lower L, lower R, inner up (both)
    brow = [(0, 0, 0, 0, 0, 0), (.5, 0, 0, 0, 0, 0), (.9, 1, 1, 0, 0, 0), (3.2, 1, 1, 0, 0, 0), (3.7, 0, 0, 0, 0, 0), (4.6, 0, 0, 0, 0, 0), (5.1, 0, 0, 1, 1, 0),
            (7.0, 0, 0, 1, 1, 0), (7.5, 0, 0, 0, 0, 0), (8.2, 0, 0, 0, 0, 0), (8.6, 1, 0, 0, .4, 0), (9.7, 1, 0, 0, .4, 0), (10.1, 0, 1, .4, 0, 0), (11.1, 0, 1, .4, 0, 0),
            (11.6, 0, 0, 0, 0, 0), (12.0, 0, 0, 0, 0, 1), (13.0, 0, 0, 0, 0, 1), (13.5, 0, 0, 0, 0, 0), (14, 0, 0, 0, 0, 0)]
    blinks = (2.3, 3.55, 5.9, 6.95, 8.35, 9.95, 12.4)
    cam = scene.camera
    cam.data.type, cam.data.ortho_scale = "ORTHO", 1.5
    cam.location = (0, -6, -.05)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    seconds = 14
    for frame in range(seconds * fps):
        t = frame / fps
        tx, tz, yaw = track(t, look)
        rl, rr, ll, lr, inner = track(t, brow)
        b = max(blink.blink_curve(t, s, *blink.NATURAL) for s in blinks)
        face(blink_=(b, b), brows=dict(browRaiseLeft=rl, browRaiseRight=rr, browLowerLeft=ll, browLowerRight=lr, browInnerUpLeft=inner, browInnerUpRight=inner),
             head_yaw=yaw, target=CAMERA + Vector((tx, 0, tz)))
        for o in ("head_root", "eye_L", "eye_R"):
            bpy.data.objects[o].keyframe_insert("rotation_euler", frame=frame + 1)
        for o in bpy.data.objects:
            if o.type == "MESH" and o.name.startswith("head"):
                for block in o.data.shape_keys.key_blocks[1:]:
                    block.keyframe_insert("value", frame=frame + 1)
    scene.frame_start, scene.frame_end, scene.render.fps = 1, seconds * fps, fps
    scene.render.resolution_x = scene.render.resolution_y = 720
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.filepath = str(out / "brows_gaze_blink.mp4")
    bpy.ops.render.render(animation=True)


for step in steps:
    if step in ("build", "verify", "lids", "render", "video"):
        globals()[step]()
