"""Mouth, jaw and cheeks: local retopology of the lips, a mouth cavity and expression shape keys. Run with Blender in background.

    blender -b --factory-startup -P face_mouth.py -- <out> <ab> <eyes> <blink> <brows> <step>...

<out>    new, existing folder outside this repository (results are written here)
<ab>     folder produced by compare_heads.py (only its lib/ is used)
<eyes>   folder produced by eye_rig.py (eyes.json, rig.json); read only
<blink>  folder produced by eye_blink.py; read only
<brows>  folder produced by brow_range.py (B_brows_wide.blend / .glb, the model this one starts from); read only
steps    inspect, build, variant, verify, render, video, preview        See docs/head-mouth.md.

`variant` writes the model without teeth and must run before `build`: both write cache/build.npz, and `verify` reads the one of `build`.
The surface is cut along the crease between the lips; nothing else of the starting mesh changes, so the closed mouth looks as before.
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

sys.path.insert(0, str(Path(__file__).parent))
split = sys.argv.index("--") + 5
(source, *steps), sys.argv = sys.argv[split:], sys.argv[:split]     # the modules below see their own four folders, no steps
import eye_blink as blink
import eye_calibrate as gaze
import eye_rig as rig
import face_brows as fb
from eye_rig import CAMERA, EYES, Image, ImageDraw, label, sheet, shoot, unit

out, source = fb.out, Path(source).resolve()
if out == source:
    raise ValueError("Write to a new folder")
BASE, NAME = "B_brows_wide", "B_mouth"
MOUTH = Vector((0.03, -0.66, -0.50))      # rough centre of the mouth, head space


def arrays(me):
    co = np.array([v.co[:] for v in me.vertices], float)
    faces = np.array([f.vertices[:] for f in me.polygons])
    return co, faces


def wire(path, co, faces, chosen, centre, scale, size, colours=None):
    """Front view of the chosen faces drawn over the render at `path` (orthographic, `scale` units wide)."""
    im = Image.open(path).convert("RGB")
    draw = ImageDraw.Draw(im)
    px = lambda p: ((p[0] - centre[0]) / scale * size[0] + size[0] / 2, size[1] / 2 - (p[2] - centre[2]) / scale * size[0])
    for f in np.flatnonzero(chosen):
        pts = [px(co[v]) for v in faces[f]]
        draw.polygon(pts, outline=(colours[f] if colours is not None else (255, 255, 0)))
    return im


def inspect():
    """What the mouth of the starting model is made of."""
    bpy.ops.wm.open_mainfile(filepath=str(source / f"{BASE}.blend"))
    me = bpy.data.objects["head"].data
    co, faces = arrays(me)
    centre = co[faces].mean(1)
    hair_share, grey_share, lip_share = fb.classify(me, co, faces)
    colour, _ = fb.texels(me)
    material = np.array([f.material_index for f in me.polygons])
    near = (np.abs(centre[:, 0] - MOUTH.x) < .26) & (np.abs(centre[:, 2] - MOUTH.z) < .2) & (centre[:, 1] < -.35)
    lips = near & (lip_share > .3)
    dark = near & ((colour.mean(2) < .32).mean(1) > .2)
    area = np.linalg.norm(np.cross(co[faces[:, 1]] - co[faces[:, 0]], co[faces[:, 2]] - co[faces[:, 0]]), axis=1) / 2
    report = dict(faces_near=int(near.sum()), vertices_near=int(len(np.unique(faces[near]))), lip_faces=int(lips.sum()), dark_faces=int(dark.sum()),
                  lip_box=[[round(float(v), 3) for v in co[np.unique(faces[lips])].min(0)], [round(float(v), 3) for v in co[np.unique(faces[lips])].max(0)]],
                  dark_box=[[round(float(v), 3) for v in co[np.unique(faces[dark])].min(0)], [round(float(v), 3) for v in co[np.unique(faces[dark])].max(0)]],
                  hair_faces_near=int((near & (material == 1)).sum()), area_near=[round(float(area[near].min()), 6), round(float(np.median(area[near])), 6), round(float(area[near].max()), 6)],
                  keys_moving_near={k.name: int((np.abs(np.array([d.co[:] for d in k.data]) - co).max(1)[np.unique(faces[near])] > 0).sum()) for k in me.shape_keys.key_blocks[1:]})
    # open edges and edges with more than two faces around the mouth
    edges = {}
    for f in np.flatnonzero(near):
        a, b, c = faces[f]
        for e in ((a, b), (b, c), (c, a)):
            edges.setdefault((min(e), max(e)), []).append(f)
    report["edges_near_with_3_or_more_faces"] = sum(len(v) > 2 for v in edges.values())
    (out / "inspect.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    np.savez(out / "cache/inspect.npz", co=co, faces=faces, lip=lip_share, lum=colour.mean(2).mean(1), near=near, rgb=colour.mean(1))
    fb.load(source / f"{BASE}.glb")
    gaze.aim(target=CAMERA)
    tiles = []
    size, scale = (960, 720), .56
    for text, angle in (("front", 0), ("left 45", -45), ("right 45", 45), ("left side", -90), ("below", None), ("above", None)):
        if angle is None:
            where = MOUTH + Vector((0, -2, -2 if text == "below" else 2))
        else:
            s, c = math.sin(math.radians(angle)), math.cos(math.radians(angle))
            where = MOUTH + Vector((s, -c, 0)) * 3
        shoot(out / "cache/inspect.png", where, MOUTH, size, ortho=scale)
        im = Image.open(out / "cache/inspect.png").convert("RGB")
        tiles.append(label(im.copy(), f"{BASE} / {text}"))
        if angle == 0:
            colours = [(255, 60, 60) if lips[f] else (40, 40, 40) if dark[f] else (255, 255, 0) for f in range(len(faces))]
            tiles.append(label(wire(out / "cache/inspect.png", co, faces, near, MOUTH, scale, size, colours), "faces: lip paint red, dark paint black"))
    sheet(out / "inspect_mouth.png", tiles, 3)
    # cuts through the lips: the profile (y, z) at several x
    cuts = Image.new("RGB", (1500, 620), "white")
    draw = ImageDraw.Draw(cuts)
    for k, x0 in enumerate((-.12, -.05, .03, .11, .19)):
        for f in np.flatnonzero(near):
            p = co[faces[f]]
            hits = [p[i] + (p[j] - p[i]) * (x0 - p[i][0]) / (p[j][0] - p[i][0]) for i, j in ((0, 1), (1, 2), (2, 0)) if (p[i][0] - x0) * (p[j][0] - x0) < 0]
            if len(hits) == 2:
                line = [(k * 300 + 250 + (h[1] + .66) * 1400, 310 - (h[2] - MOUTH.z) * 1400) for h in hits]
                draw.line(line, fill=(200, 40, 40) if lips[f] else (0, 0, 0), width=2)
        draw.text((k * 300 + 10, 8), f"x = {x0:+.2f}  (front is left)", fill="black", font_size=16)
    cuts.save(out / "inspect_cuts.png")


# ---------------------------------------------------------------- build

KEYS = ["jawOpen", "smileLeft", "smileRight", "mouthFrownLeft", "mouthFrownRight", "mouthWide", "mouthPucker"]
THICK = 0.030            # the lips are this thick at the slit
INNER_RISE = 0.012       # the inner edge of a lip stands this far above (upper) or below (lower) the slit
CENTRE = np.array([0.03, -0.40, -0.52])     # middle of the back of the mouth cavity
JAW_PIVOT = np.array([0.0, 0.25, -0.55])    # the jaw turns about a left-right axis through this point: behind the mouth at its height, so the chin goes down more than back
JAW_ANGLE = 15.5         # degrees at jawOpen = 1
JAW_SLIDE = np.zeros(3)  # and the jaw moves this far as a whole at jawOpen = 1 (jaw_motion.py tries a jaw that slides forward as it turns)
JAW_BODY = (0.13, -0.30) # the skin this far below the mouth, and in front of this depth, is the jaw itself and turns as one piece
JAW_EASE_FOLDS = False   # jawOpen: also ease the faces on both sides of an edge that folds over (jaw_motion.py turns this on)
JAW_NARROW = 0.018       # and each corner of the mouth moves this far towards the middle
CORNER_SHARE = 0.35      # the corners of the mouth follow the jaw by this share
OPEN_TAPER = 0.14        # the slit reaches its full opening this far from a corner, along the crease
TINY = 2e-5              # a face smaller than this may turn over unseen
FOLD = -0.7              # two faces whose normals differ by more than this cosine are folded onto each other
SLIVER = (0.2, 0.015)    # a face this flat (height / base, and height) keeps its shape: its apex moves with its base
CORNER_ZONE = 0.035      # the skin this close to a corner of the mouth moves with it as one piece (the faces there are very small)
SMILE = dict(out=0.040, back=0.018, up=0.062, reach=0.70, power=1.5, bulge=0.018)
FROWN = dict(out=0.004, back=0.012, up=-0.072, reach=0.75, power=2.0, bulge=0.0)
WIDE = dict(out=0.045, back=0.022, up=0.004, reach=0.55, power=1.2, bulge=0.0)
PUCKER_IN, PUCKER_OUT = 0.30, 0.030         # share of the distance to the middle; forward move of the middle of the lips
FAR = 0.36               # skin further than this from a corner of the mouth does not follow it
EYE_LINE = -0.20         # nothing above this height moves with the mouth: the eyelids and eyes keep their shape
COLOURS = dict(lip=(.84, .48, .44), cavity=(.25, .12, .08), tooth=(.85, .85, .84), tongue=(.72, .36, .36))
SWATCH = 15              # a colour is taken from the middle of a uniform square of this many texels


def crease(co, faces, lip_share):
    """The valley between the lips: a chain of mesh edges from the right corner of the mouth to the left one."""
    import heapq
    centre = co[faces].mean(1)
    near = (np.abs(centre[:, 0] - MOUTH.x) < .26) & (np.abs(centre[:, 2] - MOUTH.z) < .2) & (centre[:, 1] < -.35)
    normal = fb.unit_rows(np.cross(co[faces[:, 1]] - co[faces[:, 0]], co[faces[:, 2]] - co[faces[:, 0]]))
    edges = {}
    for f in np.flatnonzero(near):
        a, b, c = faces[f]
        for e in ((a, b), (b, c), (c, a)):
            edges.setdefault((min(e), max(e)), []).append(f)
    links = {}
    for (a, b), fs in edges.items():
        weight = 10
        if len(fs) == 2:
            f1, f2 = fs
            angle = math.degrees(math.atan2(np.linalg.norm(np.cross(normal[f1], normal[f2])), normal[f1] @ normal[f2]))
            concave = (centre[f2] - centre[f1]) @ normal[f1] > 0
            weight = .15 if concave and angle > 60 else .5 if concave and angle > 30 else 3      # a sharp valley is cheap to follow
        weight *= np.linalg.norm(co[a] - co[b])
        links.setdefault(a, []).append((b, weight))
        links.setdefault(b, []).append((a, weight))
    lips = np.unique(faces[near & (lip_share > .3)])
    lips = lips[np.abs(co[lips, 2] - MOUTH.z) < .06]
    start, end = int(lips[co[lips, 0].argmin()]), int(lips[co[lips, 0].argmax()])
    best, back, heap = {start: 0}, {}, [(0, start)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > best.get(u, 1e9):
            continue
        for v, w in links[u]:
            if d + w < best.get(v, 1e9):
                best[v], back[v] = d + w, u
                heapq.heappush(heap, (d + w, v))
    path = [end]
    while path[-1] != start:
        path.append(back[path[-1]])
    return [int(v) for v in path[::-1]]


def swatches(me):
    """Where in the texture each colour of the inside of the mouth is found: name -> (uv, colour found)."""
    from scipy import ndimage
    image = next(n.image for n in me.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
    w, h = image.size
    px = np.empty(w * h * 4, np.float32)
    image.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)[:, :, :3].astype(float)
    mean = np.stack([ndimage.uniform_filter(px[..., c], SWATCH) for c in range(3)], -1)
    spread = np.sqrt(np.maximum(np.stack([ndimage.uniform_filter(px[..., c] ** 2, SWATCH) for c in range(3)], -1) - mean ** 2, 0)).max(-1)
    found = {}
    for name, target in COLOURS.items():
        score = np.where(spread < .012, -np.abs(mean - np.array(target)).sum(-1), -1e9)
        y, x = np.unravel_index(score.argmax(), score.shape)
        found[name] = (((x + .5) / w, (y + .5) / h), [round(float(v), 3) for v in mean[y, x]])
    return found


def harmonic(count, neighbours, fixed):
    """Values at every vertex that are the average of their neighbours, given the values at some of them."""
    from scipy.sparse import lil_matrix
    from scipy.sparse.linalg import spsolve
    free = [v for v in range(count) if v not in fixed and neighbours[v]]
    place = {v: k for k, v in enumerate(free)}
    a, b = lil_matrix((len(free), len(free))), np.zeros(len(free))
    for v, k in place.items():
        a[k, k] = len(neighbours[v])
        for n in neighbours[v]:
            if n in place:
                a[k, place[n]] = -1
            else:
                b[k] += fixed.get(n, 0)
    values = np.zeros(count)
    for v, x in fixed.items():
        values[v] = x
    values[free] = spsolve(a.tocsr(), b)
    return values


def turn_jaw(points, share):
    """Points turned about the jaw axis by `share` of the full angle each."""
    a = np.radians(JAW_ANGLE) * share
    y, z = points[:, 1] - JAW_PIVOT[1], points[:, 2] - JAW_PIVOT[2]
    return np.stack([points[:, 0], JAW_PIVOT[1] + y * np.cos(a) - z * np.sin(a), JAW_PIVOT[2] + y * np.sin(a) + z * np.cos(a)], 1) + np.asarray(share)[:, None] * JAW_SLIDE


def build(teeth=True):
    bpy.ops.wm.open_mainfile(filepath=str(source / f"{BASE}.blend"))
    head = bpy.data.objects["head"]
    me = head.data
    co, faces = arrays(me)
    old_vertices, old_faces = len(co), len(faces)
    report = dict(source={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (source / f"{BASE}.blend", source / f"{BASE}.glb")},
                  source_triangles=old_faces, source_vertices=old_vertices)
    path = crease(co, faces, fb.classify(me, co, faces)[2])
    n = len(path) - 1                        # path[0] is the right corner of the mouth, path[n] the left one
    P = co[path]
    colour = swatches(me)
    report["crease"] = dict(vertices=path, right_corner=[round(float(v), 4) for v in P[0]], left_corner=[round(float(v), 4) for v in P[n]],
                            length=round(float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum()), 4))
    report["colours"] = {k: dict(uv=[round(v[0][0], 5), round(v[0][1], 5)], found=v[1], wanted=list(COLOURS[k])) for k, v in colour.items()}

    # 1. cut the surface along the crease: every vertex between the corners becomes an upper and a lower one
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    uv = bm.loops.layers.uv.active
    layers = bm.verts.layers.shape
    smooth = bm.faces[0].smooth
    inner, on_path = set(path[1:-1]), {frozenset(e) for e in zip(path, path[1:])}
    touching = [f for f in bm.faces if any(v.index in inner for v in f.verts)]
    side, groups = {}, []
    for f in touching:                       # the faces at the crease fall into those above it and those below it
        if f in side:
            continue
        groups.append([f])
        side[f] = len(groups) - 1
        for g in groups[-1]:
            for e in g.edges:
                pair = frozenset(v.index for v in e.verts)
                if pair & inner and pair not in on_path:
                    for other in e.link_faces:
                        if other not in side:
                            side[other] = side[g]
                            groups[-1].append(other)
    if len(groups) != 2:
        raise ValueError(f"the crease does not divide the faces around it in two: {len(groups)} groups")
    upper = max(groups, key=lambda g: np.mean([f.calc_center_median().z for f in g]))
    cut = [bm.edges.get((bm.verts[a], bm.verts[b])) for a, b in zip(path, path[1:])]
    where = {tuple(np.round(P[i], 7)): i for i in range(len(path))}
    bmesh.ops.split_edges(bm, edges=cut)
    bm.verts.ensure_lookup_table()
    U, L = [None] * (n + 1), [None] * (n + 1)
    for group, row in ((upper, U), (groups[1 - groups.index(upper)], L)):
        for f in group:
            for v in f.verts:
                i = where.get(tuple(np.round(v.co, 7)))
                if i is not None:
                    row[i] = v
    if len(bm.verts) != old_vertices + n - 1 or U[0] is not L[0] or U[n] is not L[n] or any(U[i] is L[i] for i in range(1, n)):
        raise ValueError("the cut did not give one new vertex for each vertex between the corners")

    # 2. the inside of the mouth.  role[vertex] = (share of the jaw turn, crease vertex it follows, how closely)
    role = {}
    reach = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    t = np.clip(np.minimum(reach, reach[-1] - reach) / OPEN_TAPER, 0, 1)
    t = t * t * (3 - 2 * t)
    jaw_upper, jaw_lower = CORNER_SHARE * (1 - t), CORNER_SHARE + (1 - CORNER_SHARE) * t
    arch = np.sin(np.pi * np.arange(n + 1) / n) ** .5
    inward = fb.unit_rows(np.stack([CENTRE[0] - P[:, 0], CENTRE[1] - P[:, 1], np.zeros(n + 1)], 1))
    into = fb.unit_rows(inward * t[:, None] + np.array([0, 1., 0]) * (1 - t[:, None]))      # at the corners straight back: sideways the cheek is in the way
    up = np.array([0, 0, 1.])

    def vertex(p, jaw, follows, share):
        v = bm.verts.new(p)
        for name in layers.keys():
            v[layers[name]] = p
        role[v] = (jaw, follows, share)
        return v

    def tri(a, b, c, towards, paint):
        """A face that looks towards a point."""
        normal = (b.co - a.co).cross(c.co - a.co)
        middle = (a.co + b.co + c.co) / 3
        f = bm.faces.new((a, b, c) if normal.dot(Vector(towards) - middle) > 0 else (a, c, b))
        f.material_index, f.smooth = 0, smooth
        for k, loop in enumerate(f.loops):            # a hair's breadth apart in UV, see eye_blink.py
            loop[uv].uv = Vector(colour[paint][0]) + Vector((k * blink.UV_STEP, (k == 2) * blink.UV_STEP))
        return f

    def band(row_a, row_b, towards, paint, closed=False):
        made = []
        for k in range(len(row_a) - (0 if closed else 1)):
            a, b, c, d = row_a[k], row_a[(k + 1) % len(row_a)], row_b[(k + 1) % len(row_b)], row_b[k]
            for corners in ((a, b, c), (a, c, d)):
                if len(set(corners)) == 3:
                    made.append(tri(*corners, towards(k) if callable(towards) else towards, paint))
        return made

    front = CENTRE + np.array([0, -1.5, 0])           # a viewer in front of the mouth
    rows = []                                         # rings around the cavity, from the lips to the back: corner, upper 1..n-1, corner, lower n-1..1
    for depth, rise, x_to_centre, share in ((THICK, INNER_RISE, 0, 1), (THICK + .07, .047, .15, .7), (None, .057, .55, .3)):
        ring = {}
        for i in range(n + 1):
            for sign, jaw in ((1, jaw_upper), (-1, jaw_lower)):
                if i in (0, n) and sign < 0:
                    ring[i, -1] = ring[i, 1]
                    continue
                p = P[i] + into[i] * (depth if depth else 0) * (.6 + .4 * t[i]) + up * sign * rise * arch[i]
                p[0] += (CENTRE[0] - p[0]) * x_to_centre
                if depth is None:
                    p[1] = CENTRE[1] - .04
                ring[i, sign] = vertex(p, jaw[i], (i, sign), share)
        rows.append([ring[i, 1] for i in range(n + 1)] + [ring[i, -1] for i in range(n - 1, 0, -1)])
    lip_ring = U + [L[i] for i in range(n - 1, 0, -1)]
    middle_of = lambda row: lambda k: (row[k].co + row[(k + n) % len(row)].co) / 2 + Vector((0, -.01, 0))
    made = dict(inner_lip=band(lip_ring, rows[0], lambda k: Vector(front), "lip", closed=True))
    made["cavity"] = band(rows[0], rows[1], middle_of(rows[0]), "cavity", closed=True) + band(rows[1], rows[2], middle_of(rows[1]), "cavity", closed=True)
    back = vertex(CENTRE, .5, None, 0)
    made["cavity"] += [tri(rows[2][k], rows[2][(k + 1) % len(rows[2])], back, front, "cavity") for k in range(len(rows[2]))]
    if teeth:
        made["teeth"] = []
        for sign, first, last, depth, top, bottom, jaw in ((1, 2, n - 2, THICK + .014, .030, -.004, 0.), (-1, 4, n - 4, THICK + .024, -.010, -.045, 1.)):
            a = [vertex(P[i] + inward[i] * depth + up * top, jaw, None, 0) for i in range(first, last + 1)]
            b = [vertex(P[i] + inward[i] * depth + up * bottom, jaw, None, 0) for i in range(first, last + 1)]
            made["teeth"] += band(a, b, front, "tooth")
            edge = [vertex(v.co + Vector(inward[first + k]) * .02, jaw, None, 0) for k, v in enumerate(b if sign > 0 else a)]     # the biting edge has some depth
            made["teeth"] += band(b if sign > 0 else a, edge, front + up * -sign, "tooth")
    lip = P[n // 2]
    x, y, z = CENTRE[0], lip[1], lip[2]
    hump = vertex((x, y + .15, z - .004), 1., None, 0)
    rim = [vertex(p, 1., None, 0) for p in ((x, y + .07, z - .014), (x + .06, y + .095, z - .024), (x + .085, y + .17, z - .026), (x + .08, CENTRE[1], z - .036),
                                            (x, CENTRE[1], z - .028), (x - .08, CENTRE[1], z - .036), (x - .085, y + .17, z - .026), (x - .06, y + .095, z - .024))]
    made["tongue"] = [tri(hump, rim[k], rim[(k + 1) % len(rim)], hump.co + Vector((0, -.5, 1)), "tongue") for k in range(len(rim))]
    bm.verts.index_update()
    bm.faces.index_update()
    parts = {name: [f.index for f in fs] for name, fs in made.items()}
    chain = dict(upper=[v.index for v in U], lower=[v.index for v in L])
    role = {v.index: r for v, r in role.items()}
    bm.to_mesh(me)
    bm.free()
    me.update()

    # 3. shape keys
    co, faces = arrays(me)
    count = len(co)
    material = np.array([f.material_index for f in me.polygons])
    skin = np.ones(count, bool)
    skin[list(role)] = False
    hair = np.zeros(count, bool)
    hair[np.unique(faces[material == 1])] = True
    neighbours = [set() for _ in co]
    for a, b, c in faces[:old_faces]:                 # the skin only: the inside of the mouth is placed by its role
        neighbours[a] |= {b, c}
        neighbours[b] |= {a, c}
        neighbours[c] |= {a, b}
    up_i, low_i = np.array(chain["upper"]), np.array(chain["lower"])
    P = co[up_i]
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    along /= along[-1]                                # 0 at the right corner, 1 at the left one
    middle_x = (P[0, 0] + P[n, 0]) / 2
    rest = np.cross(co[faces[:, 1]] - co[faces[:, 0]], co[faces[:, 2]] - co[faces[:, 0]])
    area = np.linalg.norm(rest, axis=1) / 2
    vertex_normal = np.zeros_like(co)
    for k in range(3):
        np.add.at(vertex_normal, faces[:old_faces, k], rest[:old_faces])
    vertex_normal = fb.unit_rows(vertex_normal)

    def turning(delta):
        p = co + delta
        now = np.cross(p[faces[:, 1]] - p[faces[:, 0]], p[faces[:, 2]] - p[faces[:, 0]])
        bad = (area > TINY) & ((now * rest).sum(1) < .2 * np.linalg.norm(now, axis=1) * np.linalg.norm(rest, axis=1))
        bad[old_faces:] = False                       # the skin; the inside of the mouth is checked by eye and in verify
        return bad

    solid = np.flatnonzero(area[:old_faces] > TINY)
    shared = {}
    for f in solid:
        for k in range(3):
            shared.setdefault(tuple(sorted((int(faces[f][k]), int(faces[f][(k + 1) % 3])))), []).append(f)
    pairs = np.array([fs for fs in shared.values() if len(fs) == 2])
    facing = lambda p: (fb.unit_rows(np.cross(p[faces[pairs[:, 0], 1]] - p[faces[pairs[:, 0], 0]], p[faces[pairs[:, 0], 2]] - p[faces[pairs[:, 0], 0]]))
                        * fb.unit_rows(np.cross(p[faces[pairs[:, 1], 1]] - p[faces[pairs[:, 1], 0]], p[faces[pairs[:, 1], 2]] - p[faces[pairs[:, 1], 0]]))).sum(1)

    def folding(delta):
        """Faces on both sides of an edge that folds over, which it did not at rest."""
        bad = np.zeros(len(faces), bool)
        bad[pairs[(facing(co + delta) < FOLD) & (facing(co) >= FOLD)].ravel()] = True
        return bad

    still = hair | (co[:, 2] > EYE_LINE)
    on_chain = np.isin(np.arange(count), np.concatenate([up_i, low_i]))
    zone = lambda sign: np.flatnonzero(skin & ~still & ~on_chain & (np.linalg.norm(co - (P[n] if sign > 0 else P[0]), axis=1) < CORNER_ZONE))
    # jaw: 1 on the chin and the lower lip, 0 on the upper face, in between by the skin itself
    fixed = {int(v): 0. for v in np.flatnonzero(skin & (still | (co[:, 2] > -.38) | (co[:, 1] > 0)))}
    fixed.update({int(v): 1. for v in np.flatnonzero(skin & ~still & (co[:, 2] < P[:, 2].min() - JAW_BODY[0]) & (co[:, 1] < JAW_BODY[1]))})
    fixed.update({int(v): CORNER_SHARE for sign in (1, -1) for v in zone(sign)})
    fixed.update({int(v): float(w) for v, w in zip(up_i, jaw_upper)})
    fixed.update({int(v): float(w) for v, w in zip(low_i, jaw_lower)})
    jaw = harmonic(count, neighbours, fixed)
    for v, (w, _, _) in role.items():
        jaw[v] = w

    def corner_weights(sign, reach, power):
        """How much the skin follows one corner of the mouth (sign +1: the character's left)."""
        u = 1 - along if sign > 0 else along
        on_chain = np.clip(1 - u / reach, 0, 1) ** power
        corner = P[n] if sign > 0 else P[0]
        fixed = {int(v): 0. for v in np.flatnonzero(skin & (still | (np.linalg.norm(co - corner, axis=1) > FAR) | ((co[:, 0] - middle_x) * sign < -.1)))}
        fixed.update({int(v): 1. for v in zone(sign)})
        for row in (up_i, low_i):
            fixed.update({int(v): float(w) for v, w in zip(row, on_chain)})
        return harmonic(count, neighbours, fixed)

    def corner_move(sign, out, back, up, reach, power, bulge):
        w = corner_weights(sign, reach, power)
        delta = w[:, None] * np.array([sign * out, back, up])
        if bulge:                                     # the cheek above the corner swells
            corner = P[n] if sign > 0 else P[0]
            cheek = corner + np.array([sign * .09, .03, .15])
            delta += vertex_normal * (bulge * np.exp(-(np.linalg.norm(co - cheek, axis=1) / .11) ** 2) * (~still) * skin)[:, None]
            delta[up_i], delta[low_i] = (w[row, None] * np.array([sign * out, back, up]) for row in (up_i, low_i))      # the lips themselves do not swell
        return delta

    targets = {"jawOpen": turn_jaw(co, jaw) - co}
    narrow = corner_weights(1, .45, 1.5)[:, None] * np.array([-JAW_NARROW, 0, 0]) + corner_weights(-1, .45, 1.5)[:, None] * np.array([JAW_NARROW, 0, 0])
    targets["jawOpen"] += narrow
    for kind, how in (("smile", SMILE), ("mouthFrown", FROWN)):
        for sign, side_name in ((1, "Left"), (-1, "Right")):
            targets[kind + side_name] = corner_move(sign, **how)
    targets["mouthWide"] = corner_move(1, **WIDE) + corner_move(-1, **WIDE)
    lips_w = harmonic(count, neighbours, {**{int(v): 0. for v in np.flatnonzero(skin & (still | (np.linalg.norm(co - P[n // 2], axis=1) > .30)))},
                                          **{int(v): 1. for v in up_i}, **{int(v): 1. for v in low_i}})
    centre_w = np.clip(1 - np.abs(co[:, 0] - middle_x) / .16, 0, 1)
    targets["mouthPucker"] = lips_w[:, None] * np.stack([-(co[:, 0] - middle_x) * PUCKER_IN, -PUCKER_OUT * centre_w, np.zeros(count)], 1)
    slivers = []
    for f in np.flatnonzero(area[:old_faces] > 1e-10):
        length = [np.linalg.norm(co[faces[f][(k + 1) % 3]] - co[faces[f][(k + 2) % 3]]) for k in range(3)]
        k = int(np.argmax(length))
        apex, a, b = faces[f][k], faces[f][(k + 1) % 3], faces[f][(k + 2) % 3]
        height = 2 * area[f] / length[k]
        if height < SLIVER[0] * length[k] and height < SLIVER[1] and not on_chain[apex] and skin[apex] and not still[apex]:
            slivers.append((apex, a, b, float((co[apex] - co[a]) @ (co[b] - co[a]) / length[k] ** 2)))
    report["sliver_faces_kept_in_shape"] = len(slivers)
    eased = {}
    for name, delta in targets.items():
        delta[~skin] = 0
        if name != "jawOpen":                         # the lips stay together: both sides of the slit move alike
            both_sides = (delta[up_i] + delta[low_i]) / 2
            delta[up_i], delta[low_i] = both_sides, both_sides
        for _ in range(3):
            for apex, a, b, share in slivers:
                delta[apex] = delta[a] * (1 - share) + delta[b] * share
        rounds = 0
        first = int(turning(delta).sum())
        wrong = (lambda d: turning(d) | folding(d)) if name == "jawOpen" and JAW_EASE_FOLDS else turning
        for _ in range(40):                           # a face that would turn over: its corners move as their neighbours do
            bad = wrong(delta)
            if not bad.any():
                break
            corners = np.unique(faces[bad])
            corners = corners[skin[corners] & ~np.isin(corners, np.concatenate([up_i, low_i])) & (np.abs(delta[corners]).max(1) > 0)]
            if not len(corners):
                break
            delta[corners] = [np.mean([delta[k] for k in neighbours[v]], axis=0) for v in corners]
            rounds += 1
        for v, (w, follows, share) in role.items():   # the inside of the mouth
            lips = delta[chain["upper" if follows[1] > 0 else "lower"][follows[0]]] if follows else 0
            if name == "jawOpen":
                lips = narrow[chain["upper"][follows[0]]] if follows else 0
                delta[v] = turn_jaw(co[v][None], np.array([w]))[0] - co[v] + lips * share
            elif name == "mouthPucker" and not follows:  # teeth and tongue narrow with the lips, or their ends would come through the cheeks
                delta[v] = np.array([-(co[v][0] - middle_x) * PUCKER_IN, 0, 0])
            else:
                delta[v] = lips * share
        eased[name] = dict(skin_faces_turning_before_easing=first, easing_rounds=rounds, skin_faces_still_turning=int(turning(delta).sum()), skin_faces_at_folded_edges=int(folding(delta).sum()), moved_vertices=int((np.abs(delta).max(1) > 1e-7).sum()),
                           largest_move=round(float(np.linalg.norm(delta, axis=1).max()), 4))
    report["keys"] = eased
    for name in KEYS:
        block = head.shape_key_add(name=name)
        block.slider_min, block.slider_max = 0, 1
        for v in np.flatnonzero(np.abs(targets[name]).max(1) > 1e-7):
            block.data[v].co = co[v] + targets[name][v]
        block.value = 0
    opening = np.linalg.norm((co + targets["jawOpen"])[up_i] - (co + targets["jawOpen"])[low_i], axis=1)
    report["jaw"] = dict(pivot=JAW_PIVOT.tolist(), angle_deg=JAW_ANGLE, slide=JAW_SLIDE.tolist(), body=list(JAW_BODY), opening_at_1=round(float(opening.max()), 4), mouth_width=round(float(np.linalg.norm(P[n] - P[0])), 4),
                         chin_drop=round(float(-targets["jawOpen"][:, 2].min()), 4))
    report["added"] = dict(vertices=count - old_vertices, triangles=len(faces) - old_faces, by_part={k: len(v) for k, v in parts.items()})
    report["triangles"], report["vertices"] = len(faces), count
    np.savez(out / "cache/build.npz", upper=up_i, lower=low_i, inside=np.array(sorted(role)), old_vertices=old_vertices, old_faces=old_faces,
             **{"faces_" + k: np.array(v) for k, v in parts.items()})
    name = NAME if teeth else NAME + "_noteeth"
    if teeth:
        bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{name}.blend"))
    bpy.ops.export_scene.gltf(filepath=str(out / f"{name}.glb"), export_image_format="AUTO", export_vertex_color="MATERIAL",
                              export_extras=True, export_morph=True, export_morph_normal=True, export_animations=False)
    report["glb_bytes_as_exported"] = (out / f"{name}.glb").stat().st_size
    blink.sparse_normals(out / f"{name}.glb")
    report["glb_bytes"] = (out / f"{name}.glb").stat().st_size
    report["source_unchanged"] = report["source"] == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (source / f"{BASE}.blend", source / f"{BASE}.glb")}
    (out / ("build.json" if teeth else "build_noteeth.json")).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


def variant():
    """The same model without teeth, for comparison."""
    build(teeth=False)


# ---------------------------------------------------------------- pose and render

LID_KEYS = ("blink", "lidUp", "lidDown")
both = fb.both
EXPRESSIONS = [      # name, keys; the values recommended as presets (docs/head-mouth.md)
    ("neutral", {}),
    ("soft smile", both(smile=.45)),
    ("big smile", dict(jawOpen=.45, **both(smile=1, browRaise=.35, blink=.2))),
    ("one-sided smile", dict(smileLeft=.9, browRaiseLeft=.5, browLowerRight=.3)),
    ("displeased", dict(mouthPucker=.25, **both(mouthFrown=1, browLower=.8, browOuterUp=.3, lidDown=.25))),
    ("troubled", dict(jawOpen=.08, **both(mouthFrown=.75, browInnerUp=1))),
    ("surprised", dict(jawOpen=.7, mouthPucker=.2, **both(browRaise=1, lidUp=.45))),
    ("sleepy", dict(jawOpen=.1, **both(blink=.55, browInnerUp=.2, mouthFrown=.15)))]
LIMITS = [           # combinations a controller could reach; `allowed` ones must stay sound
    ("smile 1 + jaw 1", dict(jawOpen=1, **both(smile=1)), True), ("frown 1 + jaw 1", dict(jawOpen=1, **both(mouthFrown=1)), True),
    ("wide 1 + jaw 1", dict(jawOpen=1, mouthWide=1), True), ("pucker 1 + jaw 1", dict(jawOpen=1, mouthPucker=1), True),
    ("smile left 1 + frown right 1", dict(smileLeft=1, mouthFrownRight=1), True), ("smile 1 + wide 0.5", dict(mouthWide=.5, **both(smile=1)), True),
    ("frown 1 + pucker 0.5", dict(mouthPucker=.5, **both(mouthFrown=1)), True), ("smile 0.5 + pucker 0.5", dict(mouthPucker=.5, **both(smile=.5)), True),
    ("smile 1 + wide 1", dict(mouthWide=1, **both(smile=1)), False), ("smile 1 + frown 1", both(smile=1, mouthFrown=1), False),
    ("wide 1 + pucker 1", dict(mouthWide=1, mouthPucker=1), False), ("smile 1 + pucker 1", dict(mouthPucker=1, **both(smile=1)), False),
    ("frown 1 + wide 1", dict(mouthWide=1, **both(mouthFrown=1)), False)]


def set_keys(suffix="", **values):
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith("head") and o.data.shape_keys and (o.name.endswith(suffix) if suffix else "." not in o.name):
            for block in o.data.shape_keys.key_blocks[1:]:
                block.value = values.get(block.name, 0)
    bpy.context.view_layer.update()


def pose(suffix="", head_yaw=0, target=None, **keys):
    """Gaze, lids, brows and mouth together, the way the browser controller does it: the upper lids follow the gaze."""
    used = gaze.aim(suffix, head_yaw=head_yaw, target=CAMERA if target is None else target)
    values = dict(keys)
    for key, side in fb.SIDES.items():
        b = keys.get("blink" + side, 0)
        lid = max(-1, min(1, keys.get("lidUp" + side, 0) - keys.get("lidDown" + side, 0) + used[key][1] / rig.PITCH_LIMIT)) * (1 - b)
        values["lidUp" + side], values["lidDown" + side] = max(0, lid), max(0, -lid)
    set_keys(suffix, **values)
    return values


def snap(text, where, at, size, **lens):
    shoot(out / "cache/view.png", where, at, size, **lens)
    return label(Image.open(out / "cache/view.png").convert("RGB"), text)


def around(angle, at, distance=3):
    s, c = math.sin(math.radians(angle)), math.cos(math.radians(angle))
    return Vector(at) + Vector((s, -c, 0)) * distance


def views(text, size=420, angles=(0, -45, -90), **how):
    """One pose: the head from the front, then the mouth from the given angles."""
    pose(**how)
    at = MOUTH + Vector((0, .1, -.04))
    return [snap(text, CAMERA, (0, 0, -.12), (size, size), lens=88)] + [snap(f"{a:+d}", around(a, at if a else at - Vector((0, .1, 0))), at if a else at - Vector((0, .1, 0)), (size, size), ortho=.78) for a in angles]


def tile(text, size=420, **how):
    """One pose: the head above, the mouth large below."""
    pose(**how)
    root = bpy.data.objects["head_root"].matrix_world
    at = root @ (MOUTH + Vector((0, 0, -.04)))
    im = Image.new("RGB", (size, size + size * 2 // 3))
    im.paste(snap(text, CAMERA, (0, 0, -.12), (size, size), lens=88))
    im.paste(snap("", CAMERA + Vector((0, 0, at.z - CAMERA.z)), at, (size, size * 2 // 3), lens=300), (0, size))
    return im


def preview():
    fb.load(out / f"{NAME}.glb")
    tiles = []
    for text, how in (("neutral", {}), ("jawOpen 0.5", dict(jawOpen=.5)), ("jawOpen 1", dict(jawOpen=1)), ("smile 1", both(smile=1)), ("smileLeft 1", dict(smileLeft=1)),
                      ("frown 1", both(mouthFrown=1)), ("wide 1", dict(mouthWide=1)), ("pucker 1", dict(mouthPucker=1)), ("smile 1 + jaw 0.6", dict(jawOpen=.6, **both(smile=1)))):
        tiles += views(text, **how)
    sheet(out / "preview.png", tiles, 8)


def render():
    # 1. neutral, before and after
    rows = []
    for tag, path in ((BASE, source / f"{BASE}.glb"), (NAME, out / f"{NAME}.glb")):
        fb.load(path)
        pose()
        row = [snap(f"{tag} / front", CAMERA, (0, 0, -.12), (480, 480), lens=88)]
        row += [snap(f"{tag} / {a:+d}", around(a, (0, 0, 0)), (0, 0, 0), (480, 480), ortho=2.08) for a in (-45, 45, -90, 90)]
        row += [snap(f"{tag} / mouth {a:+d}", around(a, MOUTH + Vector((0, .1 if a else 0, -.04))), MOUTH + Vector((0, .1 if a else 0, -.04)), (480, 480), ortho=.78) for a in (0, -45, 45, -90, 90)]
        rows.append(row)
    difference = [int(np.abs(np.asarray(a).astype(int) - np.asarray(b).astype(int))[30:].max()) for a, b in zip(*rows)]
    print("neutral before / after, largest pixel difference per view (below the label):", difference)
    sheet(out / "neutral_before_after.png", rows[0] + rows[1], 10)
    # 2. the mouth opening in steps, and each key in steps
    fb.load(out / f"{NAME}.glb")
    sheet(out / "jaw_steps.png", [t for w in (0, .25, .5, .75, 1) for t in views(f"jawOpen {w:g}", angles=(0, -45, 45, -90), jawOpen=w)], 5)
    kinds = (("smile", both(smile=1)), ("smileLeft", dict(smileLeft=1)), ("smileRight", dict(smileRight=1)), ("mouthFrown", both(mouthFrown=1)),
             ("mouthFrownLeft", dict(mouthFrownLeft=1)), ("mouthFrownRight", dict(mouthFrownRight=1)), ("mouthWide", dict(mouthWide=1)), ("mouthPucker", dict(mouthPucker=1)))
    sheet(out / "key_steps.png", [tile(f"{text} {w:g}", size=360, **{k: v * w for k, v in keys.items()}) for text, keys in kinds for w in (.25, .5, .75, 1)], 8)
    # 3. expressions: mouth alone and with brows and lids; then turned
    mouth_only = lambda keys: {k: v for k, v in keys.items() if k.startswith(("jaw", "smile", "mouth"))}
    sheet(out / "expressions.png", [tile(f"{text} / mouth only", size=440, **mouth_only(keys)) for text, keys in EXPRESSIONS]
          + [tile(f"{text} / whole face", size=440, **keys) for text, keys in EXPRESSIONS], len(EXPRESSIONS))
    turned = []
    for text, keys in EXPRESSIONS:
        pose(**keys)
        turned += [snap(f"{text} / {a:+d}", around(a, (0, 0, -.1)), (0, 0, -.1), (400, 400), ortho=1.9) for a in (-45, 45, -90)]
        at = MOUTH + Vector((0, .1, -.04))
        turned += [snap(f"mouth {a:+d}", around(a, at), at, (400, 400), ortho=.78) for a in (-45, 45, -90)]
    sheet(out / "expressions_turned.png", turned, 6)
    # 4. mouth with the eyes, lids, brows and a turned head
    d = -CAMERA.y + EYES.y
    x, z = d * math.tan(math.radians(25)), d * math.tan(math.radians(15))
    named = dict(EXPRESSIONS)
    combos = [("big smile + look left", dict(named["big smile"], target=CAMERA + Vector((-x, 0, 0)))), ("big smile + blink 1", {**named["big smile"], **both(blink=1)}),
              ("surprised + look up", dict(named["surprised"], target=CAMERA + Vector((0, 0, z)))), ("surprised + blink 0.5", {**named["surprised"], **both(blink=.5)}),
              ("displeased + look down", dict(named["displeased"], target=CAMERA + Vector((0, 0, -z)))), ("troubled + look right", dict(named["troubled"], target=CAMERA + Vector((x, 0, 0)))),
              ("one-sided smile + wink right", dict(named["one-sided smile"], blinkRight=1)), ("jaw 1 + brows lowered", dict(jawOpen=1, **both(browLower=1, browOuterUp=.6))),
              ("big smile + head 30", dict(named["big smile"], head_yaw=30)), ("surprised + head -30", dict(named["surprised"], head_yaw=-30)),
              ("displeased + head 45", dict(named["displeased"], head_yaw=45)), ("sleepy + head -20", dict(named["sleepy"], head_yaw=-20))]
    sheet(out / "combined.png", [tile(text, size=400, **how) for text, how in combos], 6)
    # 5. limits: the combinations checked in verify
    sheet(out / "limits.png", [tile(text + ("" if allowed else " (not allowed)"), size=360, **keys) for text, keys, allowed in LIMITS], 7)
    # 6. with and without teeth
    if (out / f"{NAME}_noteeth.glb").exists():
        shots = [("jawOpen 0.5", dict(jawOpen=.5)), ("jawOpen 1", dict(jawOpen=1)), ("big smile", named["big smile"]), ("surprised", named["surprised"]), ("smile 1 + jaw 1", LIMITS[0][1])]
        tiles = {}
        for tag, name in (("teeth", NAME), ("no teeth", NAME + "_noteeth")):
            fb.load(out / f"{name}.glb")
            for text, keys in shots:
                pose(**keys)
                at = MOUTH + Vector((0, .1, -.04))
                tiles[tag, text] = [snap(f"{tag} / {text}", CAMERA, (0, 0, -.12), (400, 400), lens=88), snap("+0", around(0, at - Vector((0, .1, 0))), at - Vector((0, .1, 0)), (400, 400), ortho=.78),
                                    snap("-45", around(-45, at), at, (400, 400), ortho=.78)]
        sheet(out / "teeth_compare.png", [t for text, _ in shots for tag in ("teeth", "no teeth") for t in tiles[tag, text]], 6)


# ---------------------------------------------------------------- verify

def verify():
    info = json.loads((fb.eyes_dir / "rig.json").read_text())
    inputs = (source / f"{BASE}.blend", source / f"{BASE}.glb")
    report = {"inputs": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}}
    made = np.load(out / "cache/build.npz")

    def read(name):
        me = bpy.data.objects[name].data
        co = np.array([v.co[:] for v in me.vertices], float)
        layer = me.uv_layers.active.data if me.uv_layers.active else None
        tris = {}
        for f in me.polygons:
            corners = [tuple(np.round(co[me.loops[l].vertex_index], 6)) + (tuple(np.round(layer[l].uv, 6)) if layer else ()) for l in f.loop_indices]
            k = corners.index(min(corners))
            key = (tuple(corners[k:] + corners[:k]), f.material_index)
            tris[key] = tris.get(key, 0) + 1
        keys = {k.name: np.array([d.co[:] for d in k.data], float) for k in me.shape_keys.key_blocks} if me.shape_keys else {}
        return me, co, tris, keys

    bpy.ops.wm.open_mainfile(filepath=str(source / f"{BASE}.blend"))
    old = {name: read(name) for name in ("head", "eye_L", "eye_R")}
    old_place = {name: bpy.data.objects[name].matrix_world.copy() for name in ("eye_L", "eye_R", "head", "head_root")}
    old_names = [k.name for k in old["head"][0].shape_keys.key_blocks]
    bpy.ops.wm.open_mainfile(filepath=str(out / f"{NAME}.blend"))
    me, co, tris, shape = read("head")
    n_old, f_old = int(made["old_vertices"]), int(made["old_faces"])
    faces = np.array([f.vertices[:] for f in me.polygons])
    material = np.array([f.material_index for f in me.polygons])
    up_i, low_i, inside = made["upper"], made["lower"], made["inside"]
    cut = np.array([v for v in np.concatenate([up_i, low_i]) if v >= n_old])                 # the new half of each cut vertex
    twin = {int(v): int(np.flatnonzero(np.abs(co[:n_old] - co[v]).max(1) < 1e-7)[0]) for v in cut}
    report["rest_shape"] = dict(
        old_triangles=sum(old["head"][2].values()), old_triangles_kept_with_their_colour=sum(min(c, tris.get(k, 0)) for k, c in old["head"][2].items()),
        triangles=len(faces), new_triangles=len(faces) - f_old, old_vertices_unmoved=bool(np.abs(co[:n_old] - old["head"][1]).max() == 0),
        vertices=len(co), cut_vertices=len(cut), inside_vertices=len(inside),
        eyes_identical=all(read(name)[2] == old[name][2] for name in ("eye_L", "eye_R")),
        objects_in_place=all(bpy.data.objects[name].matrix_world == m for name, m in old_place.items()),
        hierarchy={o.name: (o.parent.name if o.parent else None) for o in bpy.data.objects})
    report["key_names"] = dict(old=old_names[1:], now=[k.name for k in me.shape_keys.key_blocks][1:], old_ones_first_and_in_order=[k.name for k in me.shape_keys.key_blocks][:len(old_names)] == old_names)
    report["old_keys_unchanged"] = {name: dict(old_vertices=bool(np.abs(shape[name][:n_old] - old["head"][3][name]).max() == 0),
                                                cut_vertices_move_like_their_twin=bool(all(np.abs((shape[name][v] - co[v]) - (shape[name][t] - co[t])).max() == 0 for v, t in twin.items())),
                                                inside_vertices_still=bool(np.abs(shape[name][inside] - co[inside]).max() == 0)) for name in old_names[1:]}
    report["materials"] = {m.name: dict(faces=int((material == i).sum()),
                                        roughness=round(next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Roughness"].default_value, 3),
                                        metallic=next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Metallic"].default_value)
                           for i, m in enumerate(me.materials)}
    report["materials"]["eye"] = {n.name: round(n.inputs["Roughness"].default_value, 3) for m in bpy.data.materials if m.name.startswith("eye") for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"}
    report["new_faces_material"] = sorted(set(material[f_old:].tolist()))
    hair = np.unique(faces[material == 1])
    lid_keys = [name for name in old_names[1:] if name.startswith(LID_KEYS)]
    lids = np.flatnonzero(np.any([np.abs(shape[name] - co).max(1) > 0 for name in lid_keys], axis=0))
    brows = np.flatnonzero(np.any([np.abs(shape[name] - co).max(1) > 0 for name in old_names[1:] if name.startswith("brow")], axis=0))
    middle = (co[up_i[0], 0] + co[up_i[-1], 0]) / 2
    report["new_keys"] = {}
    for name in KEYS:
        delta = shape[name] - co
        moved = np.flatnonzero(np.abs(delta).max(1) > 1e-7)
        report["new_keys"][name] = dict(
            moved_vertices=len(moved), largest_move=round(float(np.linalg.norm(delta, axis=1).max()), 4), highest_moved_point=round(float(co[moved, 2].max()), 3),
            moves_hair=bool(np.isin(moved, hair).any()), moves_eyelids=bool(np.isin(moved, lids).any()), moves_brow_vertices=int(np.isin(moved, brows).sum()),
            x_range_of_moved=[round(float((co[moved, 0] - middle).min()), 3), round(float((co[moved, 0] - middle).max()), 3)],
            lips_part_by=round(float(np.linalg.norm(delta[up_i] - delta[low_i], axis=1).max()), 5))

    # every combination: no skin face turns over, the lips stay together unless the jaw opens, nothing inside shows while the mouth is closed
    posed = lambda values: co + sum((shape[name] - co) * v for name, v in values.items())
    normal = lambda p: np.cross(p[faces[:, 1]] - p[faces[:, 0]], p[faces[:, 2]] - p[faces[:, 0]])
    rest = normal(co)
    area = np.linalg.norm(rest, axis=1) / 2
    solid = (area > TINY) & (np.arange(len(faces)) < f_old)
    from mathutils.bvhtree import BVHTree
    shared = {}
    for f in np.flatnonzero(solid):
        a, b, c = faces[f]
        for e in ((a, b), (b, c), (c, a)):
            shared.setdefault((min(e), max(e)), []).append(f)
    pairs = np.array([fs for fs in shared.values() if len(fs) == 2])
    folded = lambda p: (fb.unit_rows(normal(p)[pairs[:, 0]]) * fb.unit_rows(normal(p)[pairs[:, 1]])).sum(1) < FOLD       # neighbouring faces lying on each other
    away = lambda p: ((normal(p) * rest).sum(1) < 0) & solid                                                              # faces turned more than 90 degrees from rest
    is_mouth = lambda k: k.startswith(("jaw", "smile", "mouth"))
    spread = np.array([(a, b, 8 - a - b) for a in range(1, 7) for b in range(1, 8 - a)]) / 8
    states = [(text, keys, True) for text, keys in EXPRESSIONS] + [(name + " = 1", {name: 1}, True) for name in KEYS] + LIMITS
    states += [(f"{text} + {lid}", {**keys, **extra}, True) for text, keys in EXPRESSIONS[1:] for lid, extra in (("blink", both(blink=1)), ("lidUp", both(lidUp=1)), ("lidDown", both(lidDown=1)))]
    states += [(f"{text} + {brow}", {**keys, **both(**{brow: 1})}, True) for text, keys in (("jaw 1", dict(jawOpen=1)), ("smile 1", both(smile=1)), ("frown 1", both(mouthFrown=1)))
               for brow in ("browRaise", "browLower", "browInnerUp")]
    rays = [Vector(d).normalized() for d in ((0, -1, 0), (-.7, -.7, 0), (.7, -.7, 0), (0, -.7, -.7), (0, -.7, .7), (-1, 0, 0), (1, 0, 0), (0, 0, -1))]
    rows = {}
    for text, keys, allowed in states:
        p = posed(keys)
        without = posed({k: v for k, v in keys.items() if not is_mouth(k)})          # what the other keys do alone is not counted
        ratio = np.linalg.norm(normal(p)[solid], axis=1) / np.linalg.norm(rest[solid], axis=1)
        row = dict(allowed=allowed, edges_folded_over=int((folded(p) & ~folded(without)).sum()), faces_turned_from_rest=int((away(p) & ~away(without)).sum()),
                   smallest_area_ratio=round(float(ratio.min()), 3), largest_area_ratio=round(float(ratio.max()), 2), lips_apart=round(float(np.linalg.norm(p[up_i] - p[low_i], axis=1).max()), 5))
        if not keys.get("jawOpen"):          # mouth closed: from every direction the skin is in the way of every point inside
            tree = BVHTree.FromPolygons([Vector(v) for v in p], [tuple(f) for f in faces[:f_old]])
            points = np.einsum("kj,njd->nkd", spread, p[faces[f_old:]]).reshape(-1, 3)
            row["inside_points_in_sight"] = int(sum(any(tree.ray_cast(Vector(q) + d * 1e-5, d)[0] is None for d in rays) for q in points))
        rows[text] = row
    report["combinations"] = dict(states=len(rows), allowed_states_with_folded_edges={k: v["edges_folded_over"] for k, v in rows.items() if v["allowed"] and v["edges_folded_over"]},
                                  allowed_states_with_faces_turned_from_rest={k: v["faces_turned_from_rest"] for k, v in rows.items() if v["allowed"] and v["faces_turned_from_rest"]},
                                  allowed_closed_states_with_lips_apart={k: v["lips_apart"] for k, v in rows.items() if v["allowed"] and "inside_points_in_sight" in v and v["lips_apart"] > 1e-6},
                                  closed_states_showing_the_inside={k: v["inside_points_in_sight"] for k, v in rows.items() if v.get("inside_points_in_sight")}, by_state=rows)
    # the mouth keys do not reach the eyelids or the brows, so the clearance of the lids over the eyeballs is as it was
    report["largest_move_of_eyelid_and_brow_vertices_by_mouth_keys"] = {name: round(float(np.abs(shape[name] - co)[np.concatenate([lids, brows])].max()), 6) for name in KEYS}

    # the GLB as a viewer reads it
    g, views_ = blink.read_glb(out / f"{NAME}.glb")
    g0, views0 = blink.read_glb(source / f"{BASE}.glb")
    mesh, mesh0 = (next(m for m in x["meshes"] if m["name"] == "head") for x in (g, g0))
    report["glb"] = dict(bytes=(out / f"{NAME}.glb").stat().st_size, source_bytes=(source / f"{BASE}.glb").stat().st_size, target_names=mesh["extras"]["targetNames"],
                         old_target_names_first=mesh["extras"]["targetNames"][:len(mesh0["extras"]["targetNames"])] == mesh0["extras"]["targetNames"],
                         default_weights=mesh.get("weights"), animations=len(g.get("animations", [])), parts=len(mesh["primitives"]),
                         nodes_same_as_source=g["nodes"] == g0["nodes"], materials_same_as_source=g["materials"] == g0["materials"],
                         materials=[dict(name=m["name"], roughness=round(m["pbrMetallicRoughness"].get("roughnessFactor", 1), 3), metallic=m["pbrMetallicRoughness"].get("metallicFactor", 1),
                                         double_sided=m.get("doubleSided", False)) for m in g["materials"]],
                         images=len(g["images"]), image_bytes_same_as_source=views_[g["images"][0]["bufferView"]] == views0[g0["images"][0]["bufferView"]],
                         sparse_accessors=sum("sparse" in a for a in g["accessors"]), accessors=len(g["accessors"]))

    def accessor(i):
        a = g["accessors"][i]
        kind = {5126: "<f4", 5121: "u1", 5123: "<u2", 5125: "<u4"}[a["componentType"]]
        width = {"VEC3": 3, "VEC2": 2, "SCALAR": 1}[a["type"]]
        data = np.zeros((a["count"], width), kind) if "bufferView" not in a else np.frombuffer(views_[a["bufferView"]], kind).reshape(-1, width).copy()
        if "sparse" in a:
            sp = a["sparse"]
            at = np.frombuffer(views_[sp["indices"]["bufferView"]], {5121: "u1", 5123: "<u2", 5125: "<u4"}[sp["indices"]["componentType"]])[:sp["count"]]
            data[at] = np.frombuffer(views_[sp["values"]["bufferView"]], kind).reshape(-1, width)[:sp["count"]]
        return data

    worst, counts = {}, []
    for prim in mesh["primitives"]:
        pos, nor, idx = accessor(prim["attributes"]["POSITION"]), accessor(prim["attributes"]["NORMAL"]), accessor(prim["indices"]).reshape(-1, 3)
        counts.append(dict(vertices=len(pos), triangles=len(idx)))
        flat = np.linalg.norm(np.cross(pos[idx[:, 1]] - pos[idx[:, 0]], pos[idx[:, 2]] - pos[idx[:, 0]]), axis=1) < 1e-10
        opened = np.zeros(len(idx), bool)
        for name, target in zip(mesh["extras"]["targetNames"], prim["targets"]):
            p1, n1 = pos + accessor(target["POSITION"]), nor + accessor(target["NORMAL"])
            geo = np.cross(p1[idx[:, 1]] - p1[idx[:, 0]], p1[idx[:, 2]] - p1[idx[:, 0]])
            if name in ("blinkLeft", "blinkRight"):
                opened |= flat & (np.linalg.norm(geo, axis=1) > 1e-10)
            tri = (np.abs(p1 - pos)[idx].max((1, 2)) > 0) & (np.linalg.norm(geo, axis=1) > 1e-9)
            if tri.any():
                stored = fb.unit_rows(n1[idx[tri][:, 0]])
                worst[name] = max(worst.get(name, 0), float(np.degrees(np.arccos(np.clip((fb.unit_rows(geo[tri]) * stored).sum(1), -1, 1))).max()))
        counts[-1].update(folded_faces=int(flat.sum()), folded_faces_opened_by_blinks=int(opened.sum()))
    report["glb"]["head_parts"] = counts
    report["glb"]["morph_normal_error_deg"] = {k: round(v, 3) for k, v in worst.items()}
    eye_tris = sum(g["accessors"][p["indices"]]["count"] // 3 for m in g["meshes"] if m["name"] != "head" for p in m["primitives"])
    eye_verts = sum(g["accessors"][p["attributes"]["POSITION"]]["count"] for m in g["meshes"] if m["name"] != "head" for p in m["primitives"])
    report["glb"]["triangles"], report["glb"]["vertices"] = eye_tris + sum(c["triangles"] for c in counts), eye_verts + sum(c["vertices"] for c in counts)
    # read back into Blender
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(out / f"{NAME}.glb"))
    objs = bpy.data.objects
    for o in objs:
        o.rotation_mode = "XYZ"
    bpy.context.view_layer.update()
    heads = [o for o in objs if o.type == "MESH" and o.name.startswith("head")]
    report["glb"]["read_back"] = dict(nodes={o.name: (o.parent.name if o.parent else None) for o in objs}, triangles={o.name: len(o.data.polygons) for o in objs if o.type == "MESH"},
                                      shape_keys={o.name: [k.name for k in o.data.shape_keys.key_blocks][1:] for o in heads})

    def evaluated():
        return np.concatenate([np.array([v.co[:] for v in o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices], float) for o in heads])

    at_rest = evaluated()
    left = at_rest[:, 0] > middle
    moves = {}
    for name in mesh["extras"]["targetNames"]:
        set_keys(**{name: 1})
        d = np.linalg.norm(evaluated() - at_rest, axis=1)
        moves[name] = dict(left=int((d[left] > 1e-7).sum()), right=int((d[~left] > 1e-7).sum()), largest=round(float(d.max()), 4))
    report["glb"]["read_back"]["keys_move"] = moves
    for key in "LR":
        eye = objs["eye_" + key]
        report["glb"]["read_back"]["eye_" + key] = dict(rest_rotation=[round(math.degrees(a), 6) for a in eye.rotation_euler], gaze_offset_deg=eye.get("gaze_offset_deg"),
                                                         origin_error=float((eye.matrix_world.translation - Vector(info[key]["center"])).length))
    # neutral: pixel difference against the source model, same views
    shots = [("front", CAMERA, (0, 0, 0), (640, 640), dict(lens=95)), ("back", Vector((0, 3, 0)), (0, 0, 0), (640, 640), dict(ortho=2.08)), ("below", Vector((0, -1.5, -2.6)), (0, -.2, -.3), (640, 640), dict(ortho=1.6))]
    shots += [(f"head{a:+d}", around(a, (0, 0, 0)), (0, 0, 0), (640, 640), dict(ortho=2.08)) for a in (-45, 45, -90, 90)]
    shots += [(f"mouth{a:+d}", around(a, MOUTH), MOUTH, (800, 600), dict(ortho=.6)) for a in (0, -30, 30, -60, 60, -90, 90)]
    shots += [("mouth_above", MOUTH + Vector((0, -2, 2)), MOUTH, (800, 600), dict(ortho=.6)), ("mouth_below", MOUTH + Vector((0, -2, -2)), MOUTH, (800, 600), dict(ortho=.6))]
    pictures = {}
    for tag, path in (("old", source / f"{BASE}.glb"), ("new", out / f"{NAME}.glb")):
        fb.load(path)
        pose()
        for name, where, at, size, how in shots:
            shoot(out / f"cache/same_{tag}_{name}.png", where, at, size, **how)
            pictures[tag, name] = np.asarray(Image.open(out / f"cache/same_{tag}_{name}.png").convert("RGB")).astype(int)
    report["neutral_render_difference"] = {name: dict(max=int(np.abs(pictures["old", name] - pictures["new", name]).max()),
                                                      pixels_over_2=int((np.abs(pictures["old", name] - pictures["new", name]).max(2) > 2).sum())) for name, *_ in shots}
    report["inputs_unchanged"] = report["inputs"] == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    (out / "verify.json").write_text(json.dumps(report, indent=1))
    print("verify written")


# ---------------------------------------------------------------- video

def film(name, stops, blinks, heads, size, scale):
    """stops: (seconds, text, keys) - the face eases from one to the next.  heads: (suffix, x, extra head yaw) per copy of the model."""
    scene = fb.load(out / f"{NAME}.glb")
    for _ in heads[1:]:
        bpy.ops.import_scene.gltf(filepath=str(out / f"{NAME}.glb"))
    for o in bpy.data.objects:
        o.rotation_mode = "XYZ"
        if o.type == "MESH" and o.name.startswith("head") and "." in o.name:
            bpy.context.view_layer.objects.active = o
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
            o.data.polygons.foreach_set("use_smooth", [False] * len(o.data.polygons))
    for suffix, x, _ in heads:
        bpy.data.objects["head_root" + suffix].location.x = x
    fps, seconds = 30, stops[-1][0]
    cam = scene.camera
    cam.data.type, cam.data.ortho_scale = "ORTHO", scale
    cam.location, cam.rotation_euler = (0, -6, -.12), (math.pi / 2, 0, 0)
    for at, text, _ in stops:
        if text:
            scene.timeline_markers.new(text, frame=int(at * fps) + 1)
    numbers = lambda keys: {k: v for k, v in keys.items() if not isinstance(v, Vector)}
    for frame in range(int(seconds * fps)):
        t = frame / fps
        i = max(k for k, s in enumerate(stops) if s[0] <= t)
        a, b = stops[i], stops[min(i + 1, len(stops) - 1)]
        w = blink.ease((t - a[0]) / (b[0] - a[0])) if b[0] > a[0] else 0
        keys = {k: numbers(a[2]).get(k, 0) * (1 - w) + numbers(b[2]).get(k, 0) * w for k in set(numbers(a[2])) | set(numbers(b[2]))}
        look = a[2].get("look", Vector((0, 0, 0))).lerp(b[2].get("look", Vector((0, 0, 0))), w)
        closed = max([blink.blink_curve(t, s, *blink.NATURAL) for s in blinks] + [0])
        yaw = keys.pop("head_yaw", 0)
        for side in fb.SIDES.values():
            keys["blink" + side] = max(keys.get("blink" + side, 0), closed)
        for suffix, x, turn in heads:
            pose(suffix, head_yaw=yaw + turn, target=CAMERA + Vector((x, 0, 0)) + look, **keys)
        for o in bpy.data.objects:
            if o.name.startswith(("head_root", "eye_")):
                o.keyframe_insert("rotation_euler", frame=frame + 1)
            if o.type == "MESH" and o.name.startswith("head"):
                for block in o.data.shape_keys.key_blocks[1:]:
                    block.keyframe_insert("value", frame=frame + 1)
    scene.frame_start, scene.frame_end, scene.render.fps = 1, int(seconds * fps), fps
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.use_stamp = True
    for part in ("date", "time", "render_time", "frame", "frame_range", "memory", "hostname", "camera", "lens", "scene", "filename", "sequencer_strip", "note"):
        setattr(scene.render, "use_stamp_" + part, False)
    scene.render.use_stamp_marker, scene.render.stamp_font_size = True, 26
    scene.render.stamp_background = (0, 0, 0, .45)
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format, scene.render.ffmpeg.codec, scene.render.ffmpeg.constant_rate_factor = "MPEG4", "H264", "HIGH"
    scene.render.filepath = str(out / name)
    bpy.ops.render.render(animation=True)


def video_mouth():
    """Neutral to each expression and back, mouth only then the whole face; front and three-quarter view."""
    mouth_only = lambda keys: {k: v for k, v in keys.items() if k.startswith(("jaw", "smile", "mouth"))}
    stops, t = [(0, "neutral", {})], .6
    stops += [(t, "jawOpen 0 - 1 - 0", {}), (t + 1.6, "", dict(jawOpen=1)), (t + 2.0, "", dict(jawOpen=1)), (t + 3.4, "", {})]
    t += 3.8
    for text, keys in EXPRESSIONS[1:]:
        for tag, k in (("mouth only", mouth_only(keys)), ("whole face", keys)):
            stops += [(t, f"{text} / {tag}", {}), (t + .45, "", k), (t + 1.35, "", k), (t + 1.8, "", {})]
            t += 2.0
    for kind in ("smile", "mouthFrown"):
        stops += [(t, f"{kind}Left, {kind}Right", {}), (t + .5, "", {kind + "Left": 1}), (t + 1.1, "", {kind + "Left": 1}), (t + 1.7, "", {kind + "Right": 1}), (t + 2.3, "", {kind + "Right": 1}), (t + 2.8, "", {})]
        t += 3.0
    for text, keys in (("mouthWide", dict(mouthWide=1)), ("mouthPucker", dict(mouthPucker=1))):
        stops += [(t, text, {}), (t + .5, "", keys), (t + 1.2, "", keys), (t + 1.7, "", {})]
        t += 1.9
    stops.append((t + .3, "", {}))
    film("mouth_expressions.mp4", stops, (), (("", -.88, 0), (".001", .88, -40)), (1440, 720), 3.52)


def video_face():
    """Mouth with brows, blinks, gaze and a turning head."""
    d = -CAMERA.y + EYES.y
    x, z = d * math.tan(math.radians(25)), d * math.tan(math.radians(15))
    named = dict(EXPRESSIONS)
    L = lambda dx=0, dz=0: Vector((dx, 0, dz))
    stops = [(0, "neutral", {}), (.8, "soft smile, look left", {}), (1.2, "", dict(named["soft smile"], look=L(-x))), (2.4, "", dict(named["soft smile"], look=L(-x))),
             (2.9, "big smile", dict(named["big smile"])), (4.4, "", dict(named["big smile"])), (4.9, "neutral", {}),
             (5.4, "surprised, look up", {}), (5.7, "", dict(named["surprised"], look=L(0, z))), (7.0, "", dict(named["surprised"], look=L(0, z))), (7.5, "", {}),
             (8.0, "displeased, look down", {}), (8.5, "", dict(named["displeased"], look=L(0, -z))), (9.9, "", dict(named["displeased"], look=L(0, -z))), (10.4, "", {}),
             (10.8, "troubled, head turns", {}), (11.3, "", dict(named["troubled"], head_yaw=25, look=L(x))), (12.6, "", dict(named["troubled"], head_yaw=25, look=L(x))),
             (13.2, "one-sided smile", dict(named["one-sided smile"], head_yaw=-25)), (14.6, "", dict(named["one-sided smile"], head_yaw=-25)), (15.2, "", {}),
             (15.6, "sleepy, then a yawn", {}), (16.4, "", dict(named["sleepy"])), (17.2, "", dict(named["sleepy"])), (18.0, "", dict(named["sleepy"], jawOpen=.85, blinkLeft=.9, blinkRight=.9)),
             (18.8, "", dict(named["sleepy"], jawOpen=.85, blinkLeft=.9, blinkRight=.9)), (19.6, "", dict(named["sleepy"])), (20.3, "neutral", {}), (21, "", {})]
    film("face_combined.mp4", stops, (.5, 3.5, 6.4, 9.3, 12.0, 15.4, 20.6), (("", 0, 0),), (720, 720), 1.9)


def video():
    video_mouth()
    video_face()


for step in steps:
    if step in ("inspect", "build", "variant", "preview", "verify", "render", "video", "video_mouth", "video_face"):
        globals()[step]()
