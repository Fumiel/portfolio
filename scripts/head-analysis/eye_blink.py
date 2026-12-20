"""Blink shape keys for the head with calibrated eyeballs. Run with Blender in background.

    blender -b --factory-startup -P eye_blink.py -- <out> <ab> <eyes> <cal> <step>...

<out>   new, existing folder outside this repository (results are written here)
<ab>    folder produced by compare_heads.py (only its lib/ is used)
<eyes>  folder produced by eye_rig.py (eyes.json, rig.json); read only
<cal>   folder produced by eye_calibrate.py (B_eyes_cal.blend, B_eyes_cal.glb); read only
steps   build, verify, render, video        See docs/head-blink.md.

Only the head mesh changes: the eyelid skin is added as faces folded flat onto the top edge of the
upper lash band (no area while the eye is open), and six shape keys move the lids.  The eyeballs, their pivots and the calibrated irises are kept.
"""
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).parent))
split = sys.argv.index("--") + 4
(cal, *steps), sys.argv = sys.argv[split:], sys.argv[:split]     # the modules below must not see the rest
import eye_calibrate as gaze   # runs none of its own steps
import eye_rig as rig
from eye_rig import CAMERA, EYES, Image, ImageDraw, label, sheet, shoot, unit

out, eyes_dir, cal = rig.out, gaze.base, Path(cal).resolve()
if out in (cal, eyes_dir):
    raise ValueError("Write to a new folder")

SIDES = {"L": "Left", "R": "Right"}      # the character's own left and right
CLOSE = 0.8          # the lids meet this far from the upper lid towards the lower lid
MIN_GAP = 0.005      # closed lid edge above the ball
SKIN_PX = 14         # its colour is read this many texels above the lash band
SKIN_TOLERANCE = 0.06
UV_STEP = 1e-4       # a fifth of a texel
LASH_STEP = 0.003    # closed: the upper end of the lash band stands this far above the lid edge
TUCK = 0.004         # lidUp: the lash band slides this far under the skin above it
WALL = 0.93          # inner end of the eyelid wall, as a fraction of the ball's radius (as in eye_rig.py)
LID_UP = 0.6         # lidUp: upper lid edge moves this far towards the outer ring
LID_DOWN = 0.35      # lidDown: upper lid edge moves this far towards the lower lid
KEYS = [kind + side for kind in ("blink", "lidUp", "lidDown") for side in SIDES.values()]


def slerp(a, b, t):
    w = math.acos(max(-1, min(1, float(a @ b))))
    return a if w < 1e-9 else (math.sin((1 - t) * w) * a + math.sin(t * w) * b) / math.sin(w)


def loops_of(co, key):
    """Vertex indices of the three eyelid loops (16 each): outer ring, lid edge, inner end of the wall."""
    e = json.loads((eyes_dir / "eyes.json").read_text())[key]
    info = json.loads((eyes_dir / "rig.json").read_text())[key]
    c, r = np.array(info["center"]), info["radius"]
    edge = np.array(e["edge"])
    rim = c + (edge - c) / np.linalg.norm(edge - c, axis=1)[:, None] * r * WALL
    found = []
    for pts in (np.array(e["ring"]), np.array(e["lid"]), rim):
        d = np.linalg.norm(co[:, None] - pts[None], axis=2)
        if d.min(0).max() > 1e-6:
            raise ValueError("eyelid loop not found in the head mesh")
        found.append(d.argmin(0).tolist())
    return c, r, found


def turn(a, b):
    """Rotation matrix that takes unit vector a to unit vector b."""
    v, c = np.cross(a, b), float(a @ b)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def read_glb(path):
    data = Path(path).read_bytes()
    n = struct.unpack("<I", data[12:16])[0]
    g = json.loads(data[20:20 + n])
    binary = data[28 + n:28 + n + struct.unpack("<I", data[20 + n:24 + n])[0]]
    return g, [binary[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]] for v in g["bufferViews"]]


def sparse_normals(path):
    """Tidy the morph data that Blender wrote.

    Blender stores the normal change of every vertex for every target; only the ones that really change are kept
    (the same for positions, where Blender left them dense).  The folded eyelid faces have no area while the eye
    is open, so they have no normal of their own there: they get the normal of the first target that unfolds them,
    which keeps their shading sensible at partial weights.
    """
    g, views = read_glb(path)
    acc = g["accessors"]
    counts = []

    def read(i, kind="<f4", width=3):
        a = acc[i]
        data = np.frombuffer(views[a["bufferView"]], kind).reshape(-1, width).copy() if "bufferView" in a else np.zeros((a["count"], width), kind)
        if "sparse" in a:
            sp = a["sparse"]
            rows = np.frombuffer(views[sp["indices"]["bufferView"]], {5121: "u1", 5123: "<u2", 5125: "<u4"}[sp["indices"]["componentType"]])[:sp["count"]]
            data[rows] = np.frombuffer(views[sp["values"]["bufferView"]], kind).reshape(-1, width)[:sp["count"]]
        return data

    def write_sparse(i, values, noise):
        a = acc[i]
        rows = np.flatnonzero(np.abs(values).max(1) > noise)
        rows = rows if len(rows) else np.array([0])              # a sparse accessor needs at least one entry
        for part in [a.pop("bufferView", None)] + [a["sparse"][k]["bufferView"] for k in ("indices", "values") if "sparse" in a]:
            if part is not None:
                views[part] = None
        views.extend([rows.astype("<u4").tobytes(), values[rows].astype("<f4").tobytes()])
        a["sparse"] = dict(count=len(rows), indices=dict(bufferView=len(views) - 2, componentType=5125), values=dict(bufferView=len(views) - 1))
        return len(rows)

    for mesh in g["meshes"]:
        for prim in mesh["primitives"]:
            if "targets" not in prim:
                continue
            index = acc[prim["indices"]]
            tris = read(prim["indices"], {5121: "u1", 5123: "<u2", 5125: "<u4"}[index["componentType"]], 1).reshape(-1, 3)
            pos, base = read(prim["attributes"]["POSITION"]), read(prim["attributes"]["NORMAL"])
            moves = [read(target["POSITION"]) for target in prim["targets"]]
            normals = [base + read(target["NORMAL"]) for target in prim["targets"]]
            area = lambda p: np.linalg.norm(np.cross(p[tris[:, 1]] - p[tris[:, 0]], p[tris[:, 2]] - p[tris[:, 0]]), axis=1)
            flat = area(pos) < 1e-10
            for k, delta in enumerate(moves):            # first target that gives the face an area
                opened = flat & (area(pos + delta) > 1e-10)
                base[tris[opened].ravel()] = normals[k][tris[opened].ravel()]
                flat &= ~opened
            folded = np.unique(tris[area(pos) < 1e-10])
            for k, delta in enumerate(moves):            # where a target leaves the face folded, it leaves the normal alone
                still = np.unique(tris[(area(pos) < 1e-10) & (area(pos + delta) < 1e-10)])
                normals[k][still] = base[still]
            views[acc[prim["attributes"]["NORMAL"]]["bufferView"]] = base.astype("<f4").tobytes()
            for target, move, normal in zip(prim["targets"], moves, normals):
                write_sparse(target["POSITION"], move, 0)
                counts.append(write_sparse(target["NORMAL"], normal - base, 1e-4))     # below that it is rounding noise
            counts.append(dict(folded_vertices=len(folded)))
    renumber, kept, chunks, at = {}, [], [], 0
    for i, v in enumerate(views):
        if v is None:
            continue
        renumber[i] = len(kept)
        view = dict(g["bufferViews"][i], byteOffset=at, byteLength=len(v)) if i < len(g["bufferViews"]) else dict(buffer=0, byteOffset=at, byteLength=len(v))
        kept.append(view)
        chunks.append(v + b"\0" * (-len(v) % 4))
        at += len(chunks[-1])
    for acc in g["accessors"]:
        if "bufferView" in acc:
            acc["bufferView"] = renumber[acc["bufferView"]]
        for part in ("indices", "values"):
            if "sparse" in acc:
                acc["sparse"][part]["bufferView"] = renumber[acc["sparse"][part]["bufferView"]]
    for image in g.get("images", []):
        image["bufferView"] = renumber[image["bufferView"]]
    g["bufferViews"], g["buffers"] = kept, [dict(byteLength=at)]
    text = json.dumps(g, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    body = b"".join(chunks)
    Path(path).write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(body)) + struct.pack("<I4s", len(text), b"JSON") + text
                           + struct.pack("<I4s", len(body), b"BIN\0") + body)
    return counts


def build():
    bpy.ops.wm.open_mainfile(filepath=str(cal / "B_eyes_cal.blend"))
    head = bpy.data.objects["head"]
    me = head.data
    co = np.array([v.co[:] for v in me.vertices], float)
    image = next(n.image for n in me.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
    px = np.array(image.pixels[:]).reshape(image.size[1], image.size[0], 4)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    uv = bm.loops.layers.uv.active
    plan, report = {}, {}
    for key in "LR":
        c, r, (ring, lid, rim) = loops_of(co, key)
        upper = set(ring[:9]) | set(lid[:9])
        band = [f for f in bm.faces if all(v.index in upper for v in f.verts)]
        if len(band) != 16:
            raise ValueError("the upper eyelid strip is not the expected 16 triangles")
        # The dark lash band keeps its shape and gets its own copy of the ring vertices 1..7.
        # Between the ring and that copy lies the eyelid skin: two rows of faces.
        ring_uv = {l.vert.index: l[uv].uv.copy() for f in band for l in f.loops if l.vert.index in ring}
        lid_uv = {l.vert.index: l[uv].uv.copy() for f in band for l in f.loops if l.vert.index in lid}
        # the eyelid skin: folded flat onto the top edge of the lash band, so it has no area while the eye is open
        fold = {i: bm.verts.new(co[ring[i]]) for i in range(1, 8)}
        copy = {ring[i]: bm.verts.new(co[ring[i]]) for i in range(1, 8)}
        for f in band:
            verts, uvs, mat = [copy.get(l.vert.index, l.vert) for l in f.loops], [l[uv].uv.copy() for l in f.loops], f.material_index
            bm.faces.remove(f)
            g = bm.faces.new(verts)
            g.material_index = mat
            for l, t in zip(g.loops, uvs):
                l[uv].uv = t
        # skin colour for the folded faces: the texture just above the band, per column
        size = Vector(image.size)
        skin, colours = {}, []
        for i in range(9):
            away = ring_uv[ring[i]] - lid_uv[lid[i]]
            skin[i] = ring_uv[ring[i]] + away.normalized() * SKIN_PX / size.x
            colours.append([round(float(x), 3) for x in px[int(skin[i].y * size.y), int(skin[i].x * size.x), :3]])
        bm.verts.ensure_lookup_table()
        tone = np.array(colours)
        good = [i for i in range(9) if np.abs(tone[i] - np.median(tone, axis=0)).max() < SKIN_TOLERANCE]
        for i in range(9):                         # one texel for the whole lid: nothing else can bleed in between columns
            skin[i] = skin[min(good, key=lambda g: abs(g - 4))]
        rows = [[bm.verts[ring[i]] for i in range(9)],
                [bm.verts[ring[0]]] + [fold[i] for i in range(1, 8)] + [bm.verts[ring[8]]],
                [bm.verts[ring[0]]] + [copy[ring[i]] for i in range(1, 8)] + [bm.verts[ring[8]]]]
        # The three rows share their places while the eye is open.  A hair's breadth of difference in UV keeps
        # the glTF exporter from welding them into one vertex, which would lose their separate shape keys.
        row_uv = {v: skin[0] + Vector((n * UV_STEP, 0)) for n, row in enumerate(rows) for v in row[1:8]}
        made = []
        for top, bottom in zip(rows, rows[1:]):
            for k in range(8):
                for tri in ((top[k], top[k + 1], bottom[k + 1]), (top[k], bottom[k + 1], bottom[k])):
                    if len(set(tri)) == 3:
                        g = bm.faces.new(tri)
                        for l in g.loops:
                            l[uv].uv = row_uv.get(l.vert, skin[0])
                        made.append(g)
        bm.verts.index_update()
        bm.verts.ensure_lookup_table()
        plan[key] = dict(c=c, r=r, ring=ring, lid=lid, rim=rim, copy=[None] + [copy[ring[i]].index for i in range(1, 8)],
                         fold=[None] + [fold[i].index for i in range(1, 8)])
        report[key] = dict(added_vertices=14, added_triangles=len(made), skin_colours=colours, skin_columns_used=good)
    bm.faces.index_update()
    bm.to_mesh(me)
    bm.free()
    co = np.array([v.co[:] for v in me.vertices], float)

    targets = {k: {} for k in KEYS}
    for key, side in SIDES.items():
        p = plan[key]
        c, r, ring, lid, rim, copy, fold = (p[k] for k in ("c", "r", "ring", "lid", "rim", "copy", "fold"))
        rad = lambda v: float(np.linalg.norm(co[v] - c))
        way = lambda v: unit(co[v] - c)
        for i in range(1, 8):
            j = 16 - i
            for name, other, t, lower, tuck in (("blink", lid[j], CLOSE, True, 0), ("lidDown", lid[j], LID_DOWN, False, 0), ("lidUp", ring[i], LID_UP, False, TUCK)):
                goal = targets[name + side]
                d = slerp(way(lid[i]), way(other), t)
                rot = turn(way(lid[i]), d)
                edge = (1 - t) * rad(lid[i]) + t * rad(other) if name != "lidUp" else rad(lid[i])
                edge = max(edge, r + MIN_GAP)
                goal[lid[i]] = c + d * edge
                goal[rim[i]] = c + rot @ way(rim[i]) * r * WALL
                if tuck:
                    moved = c + rot @ way(ring[i]) * (rad(ring[i]) + edge - rad(lid[i]) - tuck)
                    goal[fold[i]] = (co[ring[i]] + moved) / 2 - way(ring[i]) * tuck
                else:                            # the closed lid lies close to the ball, below the crease at the ring
                    s = t / CLOSE
                    top = (1 - s) * rad(ring[i]) + s * (edge + LASH_STEP)
                    moved = c + rot @ way(ring[i]) * top
                    goal[fold[i]] = c + unit(way(ring[i]) + unit(moved - c)) * ((1 - s) * rad(fold[i]) + s * top)
                goal[copy[i]] = moved
                if lower:
                    goal[lid[j]] = c + d * edge
                    goal[rim[j]] = c + turn(way(lid[j]), d) @ way(rim[j]) * r * WALL
    # the folded faces must face outwards once unfolded
    flip = []
    for key, side in SIDES.items():
        closed = co.copy()
        for v, where in targets["blink" + side].items():
            closed[v] = where
        new = set(plan[key]["copy"][1:] + plan[key]["fold"][1:])
        skin = new | set(plan[key]["ring"][:9])
        for f in me.polygons:
            if new & set(f.vertices) and set(f.vertices) <= skin:
                a, b, d = (closed[v] for v in f.vertices)
                if np.cross(b - a, d - a) @ (a + b + d - 3 * plan[key]["c"]) < 0:
                    flip.append(f.index)
    if flip:
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        bmesh.ops.reverse_faces(bm, faces=[bm.faces[f] for f in flip])
        bm.to_mesh(me)
        bm.free()
    head.shape_key_add(name="Basis")
    for name in KEYS:
        block = head.shape_key_add(name=name)
        block.slider_min, block.slider_max = 0, 1
        for v, where in targets[name].items():
            block.data[v].co = where
        block.value = 0
    report["flipped"] = len(flip)
    report["triangles"] = len(me.polygons)
    report["vertices"] = len(me.vertices)
    report["keys"] = {name: len(targets[name]) for name in KEYS}
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "B_eyes_blink.blend"))
    bpy.ops.export_scene.gltf(filepath=str(out / "B_eyes_blink.glb"), export_image_format="AUTO", export_vertex_color="MATERIAL",
                              export_extras=True, export_morph=True, export_morph_normal=True, export_animations=False)
    report["glb_bytes_as_exported"] = (out / "B_eyes_blink.glb").stat().st_size
    report["sparse_normals"] = sparse_normals(out / "B_eyes_blink.glb")
    report["glb_bytes"] = (out / "B_eyes_blink.glb").stat().st_size
    (out / "blink.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


def load(path):
    """Import a GLB for rendering.  Blender keeps the stored normals of the open eye while shape keys move the
    faces (it does not read morph normals), so the flat faces of the head get their normals from the geometry."""
    scene = rig.load(path)
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith("head"):
            flat = not any(f.use_smooth for f in o.data.polygons)
            bpy.context.view_layer.objects.active = o
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
            o.data.polygons.foreach_set("use_smooth", [False] * len(o.data.polygons))
            print("head faces flat in the file:", flat)
    return scene


def lids(suffix="", **values):
    """Set shape keys of one imported model, e.g. lids(blinkLeft=1).  `blink=` sets both sides."""
    blocks = bpy.data.objects["head" + suffix].data.shape_keys.key_blocks
    for name in KEYS:
        kind = name.replace("Left", "").replace("Right", "")
        blocks[name].value = values.get(name, values.get(kind, 0))
    bpy.context.view_layer.update()


def angled(prefix, angle, size=(960, 360), scale=.8):
    """Eye close-up from `angle` degrees to the side (orthographic)."""
    s, c = math.sin(math.radians(angle)), math.cos(math.radians(angle))
    eyes = Vector((0, -.53, -.05))
    shoot(out / f"cache/{prefix}.png", eyes + Vector((s, -c, 0)) * 3, eyes, size, ortho=scale)
    return Image.open(out / f"cache/{prefix}.png").convert("RGB")


def openness():
    load(out / "B_eyes_blink.glb")
    columns = []
    for percent in (100, 75, 50, 25, 0):
        lids(blink=1 - percent / 100)
        column = [gaze.tile(f"o{percent}", f"open {percent}% (blink {1 - percent / 100:g})", size=480, target=CAMERA)]
        gaze.aim()
        for view, angle in (("left45", -45), ("right45", 45)):
            s, c = math.sin(math.radians(angle)), math.cos(math.radians(angle))
            shoot(out / f"cache/o{percent}_{view}.png", Vector((s, -c, 0)) * 3, (0, 0, 0), (480, 480), ortho=2.08)
            column.append(label(Image.open(out / f"cache/o{percent}_{view}.png").convert("RGB"), f"open {percent}% / {view}"))
            column.append(angled(f"o{percent}_{view}_eyes", angle).resize((480, 180)))
        columns.append(column)
    im = Image.new("RGB", (480 * len(columns), sum(t.size[1] for t in columns[0])), "#19263a")
    for i, column in enumerate(columns):
        y = 0
        for t in column:
            im.paste(t, (i * 480, y))
            y += t.size[1]
    im.save(out / "openness.png")


def face(suffix="", blink=(0, 0), follow=False, **how):
    """Gaze and lids together, the way a controller would drive them.  blink = (left, right).

    The lid keys add up, so a controller scales the gaze-following keys by (1 - blink): a full blink
    then always ends on the same closed shape.
    """
    used = gaze.aim(suffix, **how)
    values = {}
    for key, side, b in (("L", "Left", blink[0]), ("R", "Right", blink[1])):
        pitch = used[key][1] if follow else 0
        values["blink" + side] = b
        values["lidUp" + side] = max(0, pitch) / rig.PITCH_LIMIT * (1 - b)
        values["lidDown" + side] = max(0, -pitch) / rig.PITCH_LIMIT * (1 - b)
    lids(suffix, **values)
    return values


def tile(prefix, text, size=400, **how):
    face(**how)
    eyes = bpy.data.objects["head_root"].matrix_world @ EYES
    shoot(out / f"cache/{prefix}_head.png", CAMERA, (0, 0, 0), (size, size), lens=95)
    shoot(out / f"cache/{prefix}_eyes.png", CAMERA, eyes, (960, 360), lens=250)
    im = Image.new("RGB", (size, size + size * 3 // 8))
    im.paste(Image.open(out / f"cache/{prefix}_head.png"))
    im.paste(Image.open(out / f"cache/{prefix}_eyes.png").resize((size, size * 3 // 8)), (0, size))
    return label(im, text)


def render():
    openness()
    load(out / "B_eyes_blink.glb")
    d = -CAMERA.y + EYES.y
    x, z = d * math.tan(math.radians(25)), d * math.tan(math.radians(15))
    looks = [("front", dict(target=CAMERA)), ("look left", dict(target=CAMERA + Vector((-x, 0, 0)))), ("look right", dict(target=CAMERA + Vector((x, 0, 0)))),
             ("look up", dict(target=CAMERA + Vector((0, 0, z)))), ("look down", dict(target=CAMERA + Vector((0, 0, -z)))),
             ("head +30, eyes on camera", dict(head_yaw=30, target=CAMERA)), ("head -30, eyes on camera", dict(head_yaw=-30, target=CAMERA))]
    tiles = [tile(f"b{i}_{b}", f"{text} / blink {b:g}", blink=(b, b), **how) for i, (text, how) in enumerate(looks) for b in (0.5, 1)]
    tiles += [tile("wl", "wink: blinkLeft 1", blink=(1, 0), target=CAMERA), tile("wr", "wink: blinkRight 1", blink=(0, 1), target=CAMERA),
              tile("wlh", "blinkLeft 0.5", blink=(.5, 0), target=CAMERA), tile("wrh", "blinkRight 0.5", blink=(0, .5), target=CAMERA)]
    sheet(out / "blink_gaze.png", tiles, 6)
    # eyelids following the gaze: separate keys, compared with the lids left alone
    up, down = dict(target=CAMERA + Vector((0, 0, z))), dict(target=CAMERA + Vector((0, 0, -z)))
    tiles = [tile("f0", "look up 15 / lids alone", **up), tile("f1", "look up 15 / lidUp follows", follow=True, **up),
             tile("f2", "look down 15 / lids alone", **down), tile("f3", "look down 15 / lidDown follows", follow=True, **down),
             tile("f4", "look up, follow, blink 0.5", follow=True, blink=(.5, .5), **up), tile("f5", "look up, follow, blink 1", follow=True, blink=(1, 1), **up),
             tile("f6", "look down, follow, blink 0.5", follow=True, blink=(.5, .5), **down), tile("f7", "look down, follow, blink 1", follow=True, blink=(1, 1), **down)]
    gaze.aim()
    for i, (name, values) in enumerate((("lidUp 1, eyes straight", dict(lidUp=1)), ("lidDown 1, eyes straight", dict(lidDown=1)))):
        lids(**values)
        tiles += [label(angled(f"fk{i}_{a}", a).resize((400, 150)), f"{name} / {a:+d}") for a in (0, -45)]
    sheet(out / "lid_follow.png", tiles[:8], 4)
    sheet(out / "lid_follow_keys.png", tiles[8:], 2)
    # closed and nearly closed lids from low and high viewpoints: any gap or eyeball showing?
    tiles = []
    for b in (0.75, 0.9, 1):
        lids(blink=b)
        for text, offset in (("from below", (0, -1, -.9)), ("from above", (0, -1, .9)), ("below left", (-.8, -1, -.7)), ("above right", (.8, -1, .7))):
            eyes = Vector((0, -.53, -.05))
            shoot(out / "cache/gap.png", eyes + Vector(offset).normalized() * 3, eyes, (960, 360), ortho=.8)
            tiles.append(label(Image.open(out / "cache/gap.png").convert("RGB").resize((640, 240)), f"blink {b:g} / {text}"))
    sheet(out / "closed_angles.png", tiles, 4)


def sampled(tris):
    """Points spread over triangles (n, 3, 3)."""
    w = np.array([(a, b, 6 - a - b) for a in range(7) for b in range(7 - a)]) / 6
    return np.einsum("kj,njd->nkd", w, tris).reshape(-1, 3)


def verify():
    info = json.loads((eyes_dir / "rig.json").read_text())
    inputs = (cal / "B_eyes_cal.blend", cal / "B_eyes_cal.glb")
    report = {"inputs": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}}

    def mesh(name):
        me = bpy.data.objects[name].data
        co = np.array([v.co[:] for v in me.vertices], float)
        layer = me.uv_layers.active.data if me.uv_layers.active else None
        tris = set()
        for f in me.polygons:
            corners = [tuple(np.round(co[me.loops[l].vertex_index], 6)) + (tuple(np.round(layer[l].uv, 6)) if layer else ()) for l in f.loop_indices]
            k = corners.index(min(corners))
            tris.add(tuple(corners[k:] + corners[:k]))
        return me, co, tris

    bpy.ops.wm.open_mainfile(filepath=str(cal / "B_eyes_cal.blend"))
    old = {n: mesh(n)[2] for n in ("head", "eye_L", "eye_R")}
    old_place = {n: bpy.data.objects[n].matrix_world.copy() for n in ("eye_L", "eye_R")}
    bpy.ops.wm.open_mainfile(filepath=str(out / "B_eyes_blink.blend"))
    me, co, new = mesh("head")
    report["open_shape"] = dict(
        old_triangles_kept=len(old["head"] & new), old_triangles=len(old["head"]), new_triangles=len(new - old["head"]), triangles=len(me.polygons),
        eyes_identical=all(mesh(n)[2] == old[n] and bpy.data.objects[n].matrix_world == old_place[n] for n in ("eye_L", "eye_R")),
        extras={n: bpy.data.objects[n].get("gaze_offset_deg") for n in ("eye_L", "eye_R")})
    blocks = me.shape_keys.key_blocks
    shape = {k.name: np.array([d.co[:] for d in k.data], float) for k in blocks}
    faces = np.array([f.vertices[:] for f in me.polygons])
    for key, side in SIDES.items():
        c, r, (ring, lid, rim) = loops_of(co, key)
        other = "Right" if side == "Left" else "Left"
        moved = {k: np.flatnonzero(np.abs(shape[k + side] - co).max(1) > 1e-9) for k in ("blink", "lidUp", "lidDown")}
        mine = np.flatnonzero(np.linalg.norm(co - c, axis=1) < r * 1.5)
        # hidden while open: the added faces lie on radial planes below the ring, covered by the band and the skin
        added = [f for f in range(len(faces)) if any(v >= len(co) - 28 for v in faces[f]) and np.isin(faces[f], mine).all()
                 and not np.isin(faces[f], lid).any()]
        closed = shape["blink" + side]
        gap = max(float(np.linalg.norm(closed[lid[i]] - closed[lid[16 - i]])) for i in range(1, 8))
        # nothing but the eyelid walls may enter the ball, at any lid position a controller can produce
        skin = np.array([f for f in faces if np.isin(f, mine).all() and not np.isin(f, rim).any()])
        low = {}
        for name, mix in (("blink", lambda t: {"blink": t}), ("lidUp", lambda t: {"lidUp": t}), ("lidDown", lambda t: {"lidDown": t}),
                          ("lidUp then blink", lambda t: {"lidUp": 1 - t, "blink": t}), ("lidDown then blink", lambda t: {"lidDown": 1 - t, "blink": t})):
            low[name] = min(float((np.linalg.norm(sampled((co + sum((shape[k + side] - co) * w for k, w in mix(t).items()))[skin]) - c, axis=1) - r).min())
                            for t in np.linspace(0, 1, 21))
        outward = np.array([np.cross(closed[b] - closed[a], closed[d] - closed[a]) @ (closed[[a, b, d]].mean(0) - c) for a, b, d in faces[added]])
        report[key] = dict(
            moved_vertices={k: len(v) for k, v in moved.items()}, moves_only_its_own_eye=bool(all(np.isin(v, mine).all() for v in moved.values())),
            other_side_keys_leave_it=bool(all(np.abs(shape[k + other] - co)[mine].max() == 0 for k in ("blink", "lidUp", "lidDown"))),
            added_faces=len(added), added_faces_outward_when_closed=bool((outward > 0).all()),
            closed_gap_between_lid_edges=gap, corners_fixed=bool(np.abs(closed - co)[[lid[0], lid[8], ring[0], ring[8]]].max() == 0),
            outer_ring_fixed=bool(np.abs(closed - co)[ring].max() == 0), clearance_over_ball=low)
    # the GLB as a viewer reads it
    g, views = read_glb(out / "B_eyes_blink.glb")
    head = next(m for m in g["meshes"] if m["name"] == "head")
    prim = head["primitives"][0]

    def accessor(i):
        acc = g["accessors"][i]
        kind = {5126: "<f4", 5121: "u1", 5123: "<u2", 5125: "<u4"}[acc["componentType"]]
        width = {"VEC3": 3, "VEC2": 2, "SCALAR": 1}[acc["type"]]
        data = np.zeros((acc["count"], width), kind) if "bufferView" not in acc else np.frombuffer(views[acc["bufferView"]], kind).reshape(-1, width).copy()
        if "sparse" in acc:
            sp = acc["sparse"]
            rows = np.frombuffer(views[sp["indices"]["bufferView"]], {5121: "u1", 5123: "<u2", 5125: "<u4"}[sp["indices"]["componentType"]])[:sp["count"]]
            data[rows] = np.frombuffer(views[sp["values"]["bufferView"]], kind).reshape(-1, width)[:sp["count"]]
        return data

    pos, nor, idx = accessor(prim["attributes"]["POSITION"]), accessor(prim["attributes"]["NORMAL"]), accessor(prim["indices"]).reshape(-1, 3)
    report["glb_normals"] = dict(shortest=float(np.linalg.norm(nor, axis=1).min()), longest=float(np.linalg.norm(nor, axis=1).max()),
                                 triangles_without_area_when_open=int((np.linalg.norm(np.cross(pos[idx[:, 1]] - pos[idx[:, 0]], pos[idx[:, 2]] - pos[idx[:, 0]]), axis=1) < 1e-10).sum()))
    worst = {}
    for name, target in zip(head["extras"]["targetNames"], prim["targets"]):
        p1, n1 = pos + accessor(target["POSITION"]), nor + accessor(target["NORMAL"])
        tri = idx[(np.abs(p1 - pos)[idx].max((1, 2)) > 0)]
        geo = np.cross(p1[tri[:, 1]] - p1[tri[:, 0]], p1[tri[:, 2]] - p1[tri[:, 0]])
        ok = np.linalg.norm(geo, axis=1) > 1e-9
        geo = geo[ok] / np.linalg.norm(geo[ok], axis=1)[:, None]
        stored = n1[tri[ok][:, 0]] / np.linalg.norm(n1[tri[ok][:, 0]], axis=1)[:, None]
        worst[name] = float(np.degrees(np.arccos(np.clip((geo * stored).sum(1), -1, 1))).max())
    report["glb"] = dict(bytes=(out / "B_eyes_blink.glb").stat().st_size, target_names=head["extras"]["targetNames"], default_weights=head.get("weights"),
                         morph_normal_error_deg=worst, animations=len(g.get("animations", [])),
                         node_extras={n["name"]: n.get("extras") for n in g["nodes"] if "extras" in n})
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(out / "B_eyes_blink.glb"))
    objs = bpy.data.objects
    for o in objs:
        o.rotation_mode = "XYZ"
    bpy.context.view_layer.update()
    head = objs["head"]
    report["glb"]["nodes"] = {o.name: (o.parent.name if o.parent else None) for o in objs}
    report["glb"]["triangles"] = {o.name: len(o.data.polygons) for o in objs if o.type == "MESH"}
    report["glb"]["shape_keys"] = [k.name for k in head.data.shape_keys.key_blocks]

    def evaluated():
        ob = head.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return np.array([v.co[:] for v in ob.data.vertices], float)

    rest = evaluated()
    left = rest[:, 0] > 0
    lids(blinkLeft=1)
    one = evaluated()
    lids(blinkLeft=.5)
    half = evaluated()
    report["glb"]["blinkLeft_moves"] = dict(left=int((np.abs(one - rest).max(1) > 1e-7)[left].sum()), right=int((np.abs(one - rest).max(1) > 1e-7)[~left].sum()),
                                           half_is_halfway=float(np.abs(half - (rest + one) / 2).max()))
    lids(blinkRight=1)
    one = evaluated()
    report["glb"]["blinkRight_moves"] = dict(left=int((np.abs(one - rest).max(1) > 1e-7)[left].sum()), right=int((np.abs(one - rest).max(1) > 1e-7)[~left].sum()))
    for key in "LR":
        eye = objs["eye_" + key]
        ec = np.array([v.co[:] for v in eye.data.vertices])
        col = eye.data.color_attributes[0]
        dark = sorted({eye.data.loops[i].vertex_index for i, c in enumerate(col.data) if max(c.color[:3]) < .1})
        axis = unit(ec[dark].mean(0))
        report["glb"][key] = dict(rest_rotation=[round(math.degrees(a), 6) for a in eye.rotation_euler], extras_gaze_offset_deg=eye.get("gaze_offset_deg"),
                                  iris_axis_outward_deg=float(math.degrees(math.atan2(axis[0], -axis[1])) * (1 if key == "L" else -1)),
                                  origin_error=float((eye.matrix_world.translation - Vector(info[key]["center"])).length))
    # lids and eyes together: turning an eye does not touch the head mesh, a blink does not touch the eyes
    lids(blinkLeft=1, blinkRight=.3)
    before = evaluated()
    still = objs["eye_R"].matrix_world.copy()
    objs["eye_L"].rotation_euler = (math.radians(-10), 0, math.radians(20))
    bpy.context.view_layer.update()
    sight = objs["eye_L"].matrix_world.to_3x3() @ Vector((0, -1, 0))
    report["glb"]["blink_with_gaze"] = dict(head_unchanged_by_eye_turn=bool(np.abs(evaluated() - before).max() == 0), eye_R_unmoved=bool(still == objs["eye_R"].matrix_world),
                                           eye_L_line_of_sight=[math.degrees(math.atan2(sight.x, -sight.y)), math.degrees(math.asin(sight.z))])
    # open eyes: pixel difference against B_eyes_cal, same camera and light
    shots = [("front", CAMERA, (0, 0, 0), (640, 640), dict(lens=95)), ("eyes", CAMERA, EYES, (960, 360), dict(lens=250)),
             ("left45", Vector((-.7071, -.7071, 0)) * 3, (0, 0, 0), (640, 640), dict(ortho=2.08)), ("right45", Vector((.7071, -.7071, 0)) * 3, (0, 0, 0), (640, 640), dict(ortho=2.08)),
             ("eyes_left45", Vector((0, -.53, -.05)) + Vector((-.7071, -.7071, 0)) * 3, (0, -.53, -.05), (960, 360), dict(ortho=.8)),
             ("eyes_right45", Vector((0, -.53, -.05)) + Vector((.7071, -.7071, 0)) * 3, (0, -.53, -.05), (960, 360), dict(ortho=.8))]
    pictures = {}
    for tag, path in (("cal", cal / "B_eyes_cal.glb"), ("blink", out / "B_eyes_blink.glb")):
        load(path)
        gaze.aim(target=CAMERA)
        for name, where, at, size, how in shots:
            shoot(out / f"cache/same_{tag}_{name}.png", where, at, size, **how)
            pictures[tag, name] = np.asarray(Image.open(out / f"cache/same_{tag}_{name}.png").convert("RGB")).astype(int)
    report["open_render_difference"] = {name: dict(max=int(np.abs(pictures["cal", name] - pictures["blink", name]).max()),
                                                    pixels_over_2=int((np.abs(pictures["cal", name] - pictures["blink", name]).max(2) > 2).sum()))
                                        for name, *_ in shots}
    report["inputs_unchanged"] = report["inputs"] == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    (out / "verify.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


ease = lambda t: .5 - .5 * math.cos(math.pi * max(0, min(1, t)))


def blink_curve(t, start, close, hold, open_):
    """Closed fraction at time t for one blink that starts at `start` (seconds)."""
    t -= start
    if t <= 0 or t >= close + hold + open_:
        return 0
    return ease(t / close) if t < close else 1 if t < close + hold else 1 - ease((t - close - hold) / open_)


NATURAL = (0.10, 0.03, 0.17)      # seconds closing, closed, opening
SLOW = (0.40, 0.20, 0.60)
WINK = (0.15, 0.35, 0.25)


def video():
    scene = load(out / "B_eyes_blink.glb")
    fps = 30
    d = -CAMERA.y + EYES.y
    x, z = d * math.tan(math.radians(25)), d * math.tan(math.radians(15))
    both = lambda t, starts, timing: max(blink_curve(t, s, *timing) for s in starts)

    def path(t, stops):
        i = max(k for k, s in enumerate(stops) if s[0] <= t)
        a, b = stops[i], stops[min(i + 1, len(stops) - 1)]
        w = ease((t - a[0]) / (b[0] - a[0])) if b[0] > a[0] else 0
        return [a[k] + (b[k] - a[k]) * w for k in (1, 2, 3)]

    # seconds, target x, target z, head yaw.  Each gaze shift takes 0.3 s and a blink goes with most of them.
    stops = [(0, 0, 0, 0), (1, 0, 0, 0), (1.3, -x, 0, 0), (2.5, -x, 0, 0), (2.8, x, 0, 0), (4, x, 0, 0), (4.3, 0, z, 0), (5.5, 0, z, 0), (5.8, 0, -z, 0), (7, 0, -z, 0),
             (7.3, 0, 0, 0), (8, 0, 0, 0), (9, 0, 0, 30), (10.5, 0, 0, -30), (11.5, 0, 0, 0), (12, 0, 0, 0)]
    clips = [("blink_natural", 4, lambda t: dict(blink=(both(t, (1, 2.6), NATURAL),) * 2, target=CAMERA)),
             ("blink_slow", 4, lambda t: dict(blink=(both(t, (1,), SLOW),) * 2, target=CAMERA)),
             ("wink", 5, lambda t: dict(blink=(both(t, (1,), WINK), both(t, (3,), WINK)), target=CAMERA)),
             ("gaze_blink", 12, lambda t: dict(blink=(both(t, (1.05, 2.55, 4.05, 5.55, 7.05, 9.3, 10.9), NATURAL),) * 2, follow=True, head_yaw=path(t, stops)[2],
                                               target=CAMERA + Vector((path(t, stops)[0], 0, path(t, stops)[1]))))]
    cam = scene.camera
    cam.data.type, cam.data.ortho_scale = "ORTHO", 1.5
    cam.location = (0, -6, -.12)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    scene.render.fps = fps
    scene.render.resolution_x = scene.render.resolution_y = 720
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    head = bpy.data.objects["head"]
    start = 1
    for name, seconds, state in clips:
        for frame in range(seconds * fps):
            face(**state(frame / fps))
            for o in ("head_root", "eye_L", "eye_R"):
                bpy.data.objects[o].keyframe_insert("rotation_euler", frame=start + frame)
            for block in head.data.shape_keys.key_blocks[1:]:
                block.keyframe_insert("value", frame=start + frame)
        scene.frame_start, scene.frame_end = start, start + seconds * fps - 1
        scene.render.filepath = str(out / f"{name}.mp4")
        bpy.ops.render.render(animation=True)
        start += seconds * fps


for step in steps:
    if step in ("build", "openness", "verify", "render", "video"):
        globals()[step]()
