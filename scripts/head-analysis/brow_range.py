"""Eyebrows with a wider range (plan A), compared with the current model. Run with Blender in background.

    blender -b --factory-startup -P brow_range.py -- <out> <ab> <eyes> <blink> <brows> <step>...

<out>    new, existing folder outside this repository (results are written here)
<ab>     folder produced by compare_heads.py (only its lib/ is used)
<eyes>   folder produced by eye_rig.py; read only
<blink>  folder produced by eye_blink.py; read only
<brows>  folder produced by face_brows.py (B_brows.glb, the current model); read only
steps    build, verify, compare, video        See docs/head-brows-range.md.

The model is built by face_brows.py from B_eyes_blink again, with larger eyebrow moves; nothing else differs
from B_brows.  A weight of about 0.5 gives the amount B_brows has at 1.
"""
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).parent))
split = sys.argv.index("--") + 5
(current, *steps), sys.argv = sys.argv[split:], sys.argv[:split]     # face_brows.py sees its own four folders, no steps
import eye_blink as blink
import face_brows as fb
from eye_rig import CAMERA, Image, label, sheet, shoot, unit

out, current = fb.out, Path(current).resolve()
if out == current:
    raise ValueError("Write to a new folder")
NOW = dict(RAISE=fb.RAISE, LOWER=fb.LOWER, INNER_UP=fb.INNER_UP, OUTER_UP=fb.OUTER_UP, LOWER_IN=fb.LOWER_IN, LOWER_OUTER=fb.LOWER_OUTER, RAISE_OUTER=fb.RAISE_OUTER)
WIDE = dict(RAISE=0.075, LOWER=0.048, INNER_UP=0.062, OUTER_UP=0.050, LOWER_IN=0.014, LOWER_OUTER=0.40, RAISE_OUTER=0.35)
fb.NAME = "B_brows_wide"
for name, value in WIDE.items():
    setattr(fb, name, value)

REACH = 0.20             # the skin around a brow follows up to this distance
ROOM = 0.6               # a vertex moves at most this fraction of its distance to the fixed vertex ahead of it (hair, eyelid)
AHEAD = 0.3              # "ahead": within this cosine of the direction it moves in
EDGE_SHARE = 0.004       # a face with this share of eyebrow paint belongs to the brow
COLUMN = 0.12            # brow vertices this close along the brow (as a fraction of its length) move by the same amount: keeps its thickness
MIDDLE = 0.04            # the skin follows a brow only on its own side; the effect fades out over this distance from the middle of the face
PAINT_BAND = 0.7         # lash and shadow paint counts as part of the eye up to this many eye radii above and below its centre


def brow_keys(head, hair, report):
    """As in face_brows.py, but each vertex goes as far as the hair or the eyelid ahead of it leaves room for,
    instead of the whole brow slowing down near the hairline."""
    me = head.data
    co = np.array([v.co[:] for v in me.vertices], float)
    faces = np.array([f.vertices[:] for f in me.polygons])
    fine, _ = fb.texels(me, 30)          # 465 points a face: a thin edge of eyebrow paint must not be missed, or it is stretched
    lum = fine.mean(2)
    grey_share = ((lum < .32) & ~(fine[..., 0] > fine[..., 2] * 1.25)).mean(1)
    centre = co[faces].mean(1)
    rest = np.cross(co[faces[:, 1]] - co[faces[:, 0]], co[faces[:, 2]] - co[faces[:, 0]])
    area = np.linalg.norm(rest, axis=1) / 2
    shapes = {k.name: np.array([d.co[:] for d in k.data], float) for k in me.shape_keys.key_blocks}
    pinned = np.zeros(len(co), bool)
    pinned[np.unique(faces[hair])] = True
    for name in blink.KEYS:
        pinned |= np.abs(shapes[name] - co).max(1) > 0
    colour, _ = fb.texels(me)
    painted = (colour.mean(2) < fb.DARK).mean(1) > .02
    for key in fb.SIDES:
        c, r, loops = blink.loops_of(co, key)
        for loop in loops:
            for v in loop:
                pinned |= np.linalg.norm(co - co[v], axis=1) < 1e-7
        near = (np.linalg.norm(centre - c, axis=1) < r * 1.9) & (np.abs(centre[:, 2] - c[2]) < r * PAINT_BAND)
        pinned[np.unique(faces[painted & near & (grey_share < EDGE_SHARE)])] = True
    neighbours = [set() for _ in co]
    for a, b, c in faces:
        neighbours[a] |= {b, c}
        neighbours[b] |= {a, c}
        neighbours[c] |= {a, b}
    fixed = co[pinned]

    def turning(delta):
        p = co + delta
        now = np.cross(p[faces[:, 1]] - p[faces[:, 0]], p[faces[:, 2]] - p[faces[:, 0]])
        return (area > 1e-10) & ((now * rest).sum(1) < .3 * np.linalg.norm(now, axis=1) * np.linalg.norm(rest, axis=1))

    def room(delta, ids):
        """For each of the given vertices, the fraction of its move that the fixed vertices ahead leave room for."""
        share = np.ones(len(ids))
        for k, v in enumerate(ids):
            size = np.linalg.norm(delta[v])
            if size < 1e-9:
                continue
            to = fixed - co[v]
            far = np.linalg.norm(to, axis=1)
            ahead = (to @ (delta[v] / size)) > AHEAD * far
            if ahead.any():
                share[k] = min(1, ROOM * far[ahead].min() / size)
        return share

    targets = {}
    for key, side in fb.SIDES.items():
        sign = 1 if key == "L" else -1
        mine = (grey_share >= EDGE_SHARE) & (centre[:, 1] < -.3) & (centre[:, 2] > 0) & (centre[:, 2] < .35) & (centre[:, 0] * sign > 0)
        group = max(fb.patches(faces, mine), key=lambda g: area[g].sum())
        solid = np.unique(faces[group[grey_share[group] >= EDGE_SHARE]])
        solid = solid[~pinned[solid]]
        normal = unit(np.sum([np.cross(co[b] - co[a], co[d] - co[a]) for a, b, d in faces[group]], axis=0))
        normal *= 1 if normal[1] < 0 else -1
        up = unit(np.array([0, 0, 1]) - normal[2] * normal)
        inward = unit(np.array([-sign, 0, 0]) - normal[0] * -sign * normal)
        distance = np.linalg.norm(co[:, None] - co[solid][None], axis=2).min(1)
        free = (distance < REACH) & ~pinned
        free[solid] = False
        ids = np.flatnonzero(free)
        x = np.abs(co[:, 0])
        t = np.clip((x - x[solid].min()) / np.ptp(x[solid]), 0, 1)[:, None]      # 0 at the head of the brow, 1 at its tail
        wanted = {"browRaise": up * fb.RAISE * (1 - (1 - fb.RAISE_OUTER) * t * t),
                  "browLower": -up * fb.LOWER * (1 - (1 - fb.LOWER_OUTER) * t) + inward * fb.LOWER_IN * (1 - t),
                  "browInnerUp": up * fb.INNER_UP * (1 - t) ** 1.5, "browOuterUp": up * fb.OUTER_UP * t ** 1.5}
        entry = {}
        for kind, field in wanted.items():
            delta = np.zeros_like(co)
            delta[solid] = field[solid]
            share = room(delta, solid)
            along = t[solid, 0]
            delta[solid] *= np.array([share[np.abs(along - a) < COLUMN].min() for a in along])[:, None]
            for _ in range(600):             # the skin between the brow and the fixed vertices follows smoothly
                delta[ids] = [np.mean([delta[n] for n in neighbours[v]], axis=0) for v in ids]
            delta[ids] *= (room(delta, ids) * np.clip(co[ids, 0] * sign / MIDDLE, 0, 1))[:, None]
            eased = 0
            for _ in range(25):              # a face that would still turn over: its corners move less
                bad = turning(delta)
                if not bad.any():
                    break
                corners = np.unique(faces[bad])
                delta[corners] *= .85
                eased += 1
            targets[kind + side] = delta
            size = np.linalg.norm(delta[solid], axis=1)
            asked = np.linalg.norm(field[solid], axis=1)
            entry[kind] = dict(asked=round(float(asked.max()), 4), largest=round(float(size.max()), 4),
                               brow_vertices_at_full_move=int((size > .98 * asked).sum()), brow_vertices=int(len(solid)),
                               reached_on_average=round(float(size.sum() / asked.sum()), 3), easing_rounds=eased, faces_still_turning=int(turning(delta).sum()))
        report["brow_" + key] = dict(faces=int(len(group)), following_vertices=int(len(ids)), keys=entry)
    for name in fb.BROW_KEYS:
        block = head.shape_key_add(name=name)
        block.slider_min, block.slider_max = 0, 1
        for v in np.flatnonzero(np.abs(targets[name]).max(1) > 1e-7):
            block.data[v].co = co[v] + targets[name][v]
        block.value = 0


fb.brow_keys = brow_keys
both = fb.both
EXPRESSIONS = [("neutral", {}), ("surprise", both(browRaise=1)), ("anger", both(browLower=1, browOuterUp=.6)), ("troubled", both(browInnerUp=1)),
               ("question", dict(browRaiseLeft=1, browLowerRight=.6))]
fb.EXPRESSIONS = EXPRESSIONS + [("question, other side", dict(browRaiseRight=1, browLowerLeft=.6)), ("anger, plain", both(browLower=1)),
                                ("surprise and troubled", both(browRaise=.7, browInnerUp=.5))]
MODELS = (("current", current / "B_brows.glb"), ("wide", out / f"{fb.NAME}.glb"))


def digest():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (current / "B_brows.blend", current / "B_brows.glb")}


def build():
    before = digest()
    fb.build()
    (out / "range.json").write_text(json.dumps(dict(current=NOW, wide=WIDE, ratio={k: round(WIDE[k] / NOW[k], 2) for k in NOW},
                                                    current_model=before, current_model_unchanged=before == digest()), indent=1))


def verify():
    before = digest()
    fb.verify()
    report = json.loads((out / "verify.json").read_text())
    report["current_model"] = before
    report["current_model_unchanged"] = before == digest()
    (out / "verify.json").write_text(json.dumps(report, indent=1))
    print("current model unchanged:", report["current_model_unchanged"])


def compare():
    tiles = {}
    turned, steps_ = [], []
    for tag, path in MODELS:
        fb.load(path)
        for i, (text, brows) in enumerate(EXPRESSIONS):
            tiles[tag, i] = fb.tile(f"{tag}{i}", f"{tag} / {text}", size=480, upper=True, brows=brows, target=CAMERA)
        for text, brows in EXPRESSIONS[1:3]:
            fb.face(brows=brows)
            for a in (-45, 45, -90):
                s, c = math.sin(math.radians(a)), math.cos(math.radians(a))
                shoot(out / "cache/turn.png", Vector((s, -c, 0)) * 3, (0, 0, 0), (480, 480), ortho=2.08)
                turned.append(label(Image.open(out / "cache/turn.png").convert("RGB"), f"{tag} / {text} / {a:+d}"))
        if tag == "wide":      # one key from 0 to 1: the restrained and the exaggerated face on one slider
            for text, kinds in (("surprise", dict(browRaise=1)), ("anger", dict(browLower=1, browOuterUp=.6)), ("troubled", dict(browInnerUp=1))):
                for w in (.25, .5, .75, 1):
                    steps_.append(fb.tile(f"s{text}{w}", f"wide / {text} x {w:g}", size=400, upper=True, brows=both(**{k: v * w for k, v in kinds.items()}), target=CAMERA))
            combos = []
            d = -CAMERA.y + fb.EYES.y
            x, z = d * math.tan(math.radians(25)), d * math.tan(math.radians(15))
            for text, brows, how, b in (("surprise + look up", both(browRaise=1), dict(target=CAMERA + Vector((0, 0, z))), 0),
                                        ("anger + look down", both(browLower=1, browOuterUp=.6), dict(target=CAMERA + Vector((0, 0, -z))), 0),
                                        ("anger + look left", both(browLower=1, browOuterUp=.6), dict(target=CAMERA + Vector((-x, 0, 0))), 0),
                                        ("question + look right", dict(browRaiseLeft=1, browLowerRight=.6), dict(target=CAMERA + Vector((x, 0, 0))), 0),
                                        ("surprise + blink 0.5", both(browRaise=1), dict(target=CAMERA), .5), ("surprise + blink 1", both(browRaise=1), dict(target=CAMERA), 1),
                                        ("anger + blink 0.5", both(browLower=1, browOuterUp=.6), dict(target=CAMERA), .5), ("anger + blink 1", both(browLower=1, browOuterUp=.6), dict(target=CAMERA), 1)):
                combos.append(fb.tile("combo", f"wide / {text}", size=400, upper=True, brows=brows, blink_=(b, b), **how))
            sheet(out / "wide_gaze_blink.png", combos, 4)
    sheet(out / "compare_expressions.png", [tiles[tag, i] for tag, _ in MODELS for i in range(len(EXPRESSIONS))], len(EXPRESSIONS))
    sheet(out / "compare_turned.png", turned, 6)
    sheet(out / "wide_steps.png", steps_, 4)


def video():
    """Both models side by side with the same weights, gaze and blinks, 18 s."""
    scene = fb.load(MODELS[0][1])
    bpy.ops.import_scene.gltf(filepath=str(MODELS[1][1]))
    for o in bpy.data.objects:
        o.rotation_mode = "XYZ"
        if o.type == "MESH" and o.name.startswith("head") and o.name.endswith(".001"):
            bpy.context.view_layer.objects.active = o
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
            o.data.polygons.foreach_set("use_smooth", [False] * len(o.data.polygons))
    apart = .88
    ink = bpy.data.materials.new("ink")
    ink.use_nodes = True
    ink.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (1, 1, 1, 1)
    for suffix, x, text in (("", -apart, "current"), (".001", apart, "wide")):
        bpy.data.objects["head_root" + suffix].location.x = x
        bpy.ops.object.text_add(location=(x, -1.2, .68), rotation=(math.pi / 2, 0, 0))
        bpy.context.object.data.body, bpy.context.object.data.align_x, bpy.context.object.data.size = text, "CENTER", .1
        bpy.context.object.data.materials.append(ink)
    fps, seconds = 30, 18
    d = -CAMERA.y + fb.EYES.y
    x, z = d * math.tan(math.radians(25)), d * math.tan(math.radians(15))

    def track(t, stops):
        i = max(k for k, s in enumerate(stops) if s[0] <= t)
        a, b = stops[i], stops[min(i + 1, len(stops) - 1)]
        w = blink.ease((t - a[0]) / (b[0] - a[0])) if b[0] > a[0] else 0
        return [a[k] + (b[k] - a[k]) * w for k in range(1, len(a))]

    # seconds, raise L, raise R, lower L, lower R, inner up, outer up
    brow = [(0, 0, 0, 0, 0, 0, 0), (.6, 0, 0, 0, 0, 0, 0), (.9, 1, 1, 0, 0, 0, 0), (2.6, 1, 1, 0, 0, 0, 0), (3.0, 0, 0, 0, 0, 0, 0),       # surprise
            (3.6, 0, 0, 0, 0, 0, 0), (4.0, 0, 0, 1, 1, 0, .6), (5.8, 0, 0, 1, 1, 0, .6), (6.3, 0, 0, 0, 0, 0, 0),                          # anger
            (6.9, 0, 0, 0, 0, 0, 0), (7.3, 0, 0, 0, 0, 1, 0), (9.0, 0, 0, 0, 0, 1, 0), (9.4, 0, 0, 0, 0, 0, 0),                            # troubled
            (10.0, 0, 0, 0, 0, 0, 0), (10.4, 1, 0, 0, .6, 0, 0), (11.6, 1, 0, 0, .6, 0, 0), (12.1, 0, 1, .6, 0, 0, 0), (13.3, 0, 1, .6, 0, 0, 0),   # question
            (13.8, 0, 0, 0, 0, 0, 0), (14.2, 0, 0, 0, 0, 0, 0), (16.2, 1, 1, 0, 0, 0, 0), (16.8, 1, 1, 0, 0, 0, 0), (17.4, 0, 0, 0, 0, 0, 0), (18, 0, 0, 0, 0, 0, 0)]   # slow rise
    # seconds, target x, target z
    look = [(0, 0, 0), (1.4, 0, 0), (1.7, 0, z), (2.6, 0, z), (2.9, 0, 0), (4.6, 0, 0), (4.9, 0, -z), (5.7, 0, -z), (6.0, 0, 0), (7.9, 0, 0), (8.2, -x, 0), (8.9, -x, 0),
            (9.2, 0, 0), (10.8, 0, 0), (11.1, x, 0), (11.6, x, 0), (11.9, 0, 0), (18, 0, 0)]
    blinks = (2.05, 3.2, 5.2, 6.5, 8.55, 9.6, 12.7, 15.0, 17.0)
    cam = scene.camera
    cam.data.type, cam.data.ortho_scale = "ORTHO", 3.52
    cam.location = (0, -6, -.05)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    for frame in range(seconds * fps):
        t = frame / fps
        rl, rr, ll, lr, inner, outer = track(t, brow)
        tx, tz = track(t, look)
        b = max(blink.blink_curve(t, s, *blink.NATURAL) for s in blinks)
        brows = dict(browRaiseLeft=rl, browRaiseRight=rr, browLowerLeft=ll, browLowerRight=lr, browInnerUpLeft=inner, browInnerUpRight=inner,
                     browOuterUpLeft=outer, browOuterUpRight=outer)
        for suffix, at in (("", -apart), (".001", apart)):       # "" first: it sets the keys of every head, the second call corrects its own
            fb.face(suffix, blink_=(b, b), brows=brows, target=CAMERA + Vector((at + tx, 0, tz)))
        for o in bpy.data.objects:
            if o.name.startswith(("head_root", "eye_")):
                o.keyframe_insert("rotation_euler", frame=frame + 1)
            if o.type == "MESH" and o.name.startswith("head"):
                for block in o.data.shape_keys.key_blocks[1:]:
                    block.keyframe_insert("value", frame=frame + 1)
    scene.frame_start, scene.frame_end, scene.render.fps = 1, seconds * fps, fps
    scene.render.resolution_x, scene.render.resolution_y = 1440, 720
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.filepath = str(out / "compare_brows.mp4")
    bpy.ops.render.render(animation=True)


for step in steps:
    if step in ("build", "verify", "compare", "video"):
        globals()[step]()
