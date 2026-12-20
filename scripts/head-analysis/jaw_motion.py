"""Jaw motion: where the lower jaw turns when the mouth opens. Candidates side by side, then the chosen one as a model. Run with Blender in background.

    blender -b --factory-startup -P jaw_motion.py -- <out> <ab> <eyes> <blink> <brows> <mouth> <step>...

<out>    new, existing folder outside this repository (results are written here)
<ab> <eyes> <blink> <brows>    as for face_mouth.py; read only
<mouth>  folder produced by face_mouth.py (B_mouth.blend, the model whose jaw is improved); read only
steps    candidates, measure, compare, path, adopt, video        See docs/head-jaw.md.

Only the jawOpen key differs between the candidates: the mesh, the other twenty keys and the materials are those of B_mouth.
Every candidate opens the mouth as far as B_mouth does, so the same value of jawOpen can be compared.
"""
import json
import math
import sys
from pathlib import Path

split = sys.argv.index("--") + 6
(mouth, *steps), sys.argv = sys.argv[split:], sys.argv[:split]      # face_mouth.py sees its five folders and no steps
sys.path.insert(0, str(Path(__file__).parent))
import face_mouth as fm
from face_mouth import CAMERA, Image, ImageDraw, Vector, blink, bpy, fb, label, np, sheet, shoot

root, mouth = fm.out, Path(mouth).resolve()
if root == mouth:
    raise ValueError("Write to a new folder")
EAR = dict(y=(-0.01, 0.145), z=(-0.41, -0.13))      # the ear of the model, measured: depth and height (the face is at y = -0.7, the chin at z = -0.95)
JOINT = (0.0, -0.03, -0.25)                         # the jaw joint: just in front of the ear, at the height of its middle
NOW = (0.0, 0.25, -0.55)                            # the axis B_mouth turns about: behind the ear, at the height of the mouth
CANDIDATES = dict(      # angle None: as much as opens the mouth as far as A
    A=dict(text="A: current", pivot=NOW, angle=15.5, slide=(0, 0, 0), body=(.13, -.30)),
    B=dict(text="B: jaw joint", pivot=JOINT, angle=None, slide=(0, 0, 0), body=(.13, -.30)),
    C=dict(text="C: halfway", pivot=tuple((np.array(NOW) + JOINT) / 2), angle=None, slide=(0, 0, 0), body=(.13, -.30)),
    D=dict(text="D: joint + slide", pivot=JOINT, angle=None, slide=(0, -.045, 0), body=(.13, -.30)),
    E=dict(text="E: C, folds eased", pivot=tuple((np.array(NOW) + JOINT) / 2), angle=None, slide=(0, 0, 0), body=(.13, -.30), ease=True))
CHOSEN = "E"
NAME = "B_mouth_jaw"
STEPS = (0, .25, .5, .75, 1)
COMBOS = [("smile 1 + jaw 1", dict(jawOpen=1, **fm.both(smile=1))), ("frown 1 + jaw 1", dict(jawOpen=1, **fm.both(mouthFrown=1))), ("pucker 1 + jaw 1", dict(jawOpen=1, mouthPucker=1)),
          ("wide 1 + jaw 1", dict(jawOpen=1, mouthWide=1)), ("big smile", dict(fm.EXPRESSIONS)["big smile"]), ("surprised", dict(fm.EXPRESSIONS)["surprised"]),
          ("yawn", dict(jawOpen=.85, **fm.both(blink=.9, browInnerUp=.2)))]
TRACKED = dict(chin_tip="front of the chin", chin_bottom="lowest point of the chin", lower_lip="middle of the lower lip", jaw_side="jaw line below the cheek", jaw_back="jaw line near the ear")


def use(tag, angle=None):
    """Make face_mouth.py build candidate `tag`."""
    c = CANDIDATES[tag]
    fm.JAW_PIVOT, fm.JAW_SLIDE, fm.JAW_BODY = np.array(c["pivot"], float), np.array(c["slide"], float), c["body"]
    fm.JAW_ANGLE = angle or c["angle"]
    fm.JAW_EASE_FOLDS = c.get("ease", False)
    fm.NAME, fm.out = "jaw_" + tag, root / tag
    (fm.out / "cache").mkdir(parents=True, exist_ok=True)


def read(folder, name):
    """Rest shape, skin faces, keys and the parts of a model built by face_mouth.py."""
    bpy.ops.wm.open_mainfile(filepath=str(folder / f"{name}.blend"))
    me = bpy.data.objects["head"].data
    co, faces = fm.arrays(me)
    made = dict(np.load(folder / "cache/build.npz"))
    keys = {k.name: np.array([d.co[:] for d in k.data], float) - co for k in me.shape_keys.key_blocks[1:]}
    uv = np.array([d.uv[:] for d in me.uv_layers.active.data], float)
    material = np.array([f.material_index for f in me.polygons])
    return co, faces, keys, made, uv, material


def lip_point():
    co, _, _, made, *_ = read(mouth, "B_mouth")
    return co[made["lower"][len(made["lower"]) // 2]]


def matched_angle(tag, lip):
    """The angle that moves the middle of the lower lip as far as candidate A does."""
    travel = lambda: float(np.linalg.norm(fm.turn_jaw(lip[None], np.ones(1))[0] - lip))
    use("A")
    wanted = travel()
    use(tag)
    low, high = 1., 60.
    for _ in range(50):
        fm.JAW_ANGLE = (low + high) / 2
        low, high = (fm.JAW_ANGLE, high) if travel() < wanted else (low, fm.JAW_ANGLE)
    return round(fm.JAW_ANGLE, 2)


def candidates(tags=tuple(a for a in steps if a in CANDIDATES)):
    lip = lip_point()
    for tag in tags or CANDIDATES:
        use(tag, CANDIDATES[tag]["angle"] or matched_angle(tag, lip))
        fm.build()
    fm.out = root


def folds(co, faces, delta, weights):
    """Edges of the skin whose two faces fold onto each other, and faces turned more than 90 degrees from rest, at each weight."""
    normal = lambda p: np.cross(p[faces[:, 1]] - p[faces[:, 0]], p[faces[:, 2]] - p[faces[:, 0]])
    rest = normal(co)
    area = np.linalg.norm(rest, axis=1) / 2
    solid = area > fm.TINY
    shared = {}
    for f in np.flatnonzero(solid):
        a, b, c = faces[f]
        for e in ((a, b), (b, c), (c, a)):
            shared.setdefault((min(e), max(e)), []).append(f)
    pairs = np.array([fs for fs in shared.values() if len(fs) == 2])
    dots = lambda p: (fb.unit_rows(normal(p)[pairs[:, 0]]) * fb.unit_rows(normal(p)[pairs[:, 1]])).sum(1)
    before = dots(co) < fm.FOLD
    rows = {}
    for w in weights:
        now = normal(co + delta * w)
        ratio = np.linalg.norm(now[solid], axis=1) / np.linalg.norm(rest[solid], axis=1)
        rows[f"{w:g}"] = dict(edges_folded_over=int(((dots(co + delta * w) < fm.FOLD) & ~before).sum()), faces_turned_from_rest=int((((now * rest).sum(1) < 0) & solid).sum()),
                              largest_area_ratio=round(float(ratio.max()), 2), smallest_area_ratio=round(float(ratio.min()), 3), faces_over_twice_their_area=int((ratio > 2).sum()))
    return rows


def measure(tags=tuple(a for a in steps if a in CANDIDATES), write=True):
    from mathutils.bvhtree import BVHTree
    report = dict(ear=EAR, jaw_joint=JOINT)
    reference = read(mouth, "B_mouth")
    for tag in tags or CANDIDATES:
        folder, name = (root, NAME) if tag == NAME else (root / tag, "jaw_" + tag)
        co, faces, keys, made, uv, material = read(folder, name)
        build = json.loads((folder / "build.json").read_text())["jaw"]
        n_old, f_old, up_i, low_i = int(made["old_vertices"]), int(made["old_faces"]), made["upper"], made["lower"]
        delta = keys["jawOpen"]
        skin = np.zeros(len(co), bool)
        skin[np.unique(faces[:f_old][material[:f_old] == 0])] = True
        skin[np.unique(faces[material == 1])] = False
        pick = lambda score: int(np.flatnonzero(skin)[np.argmin(score[skin])])
        near = lambda p: pick(np.linalg.norm(co - np.array(p), axis=1))
        points = dict(chin_tip=pick(co[:, 1] + 10 * ((co[:, 2] > -.75) | (np.abs(co[:, 0]) > .15))), chin_bottom=pick(co[:, 2] + 10 * (co[:, 1] > -.4)), lower_lip=int(low_i[len(low_i) // 2]),
                      jaw_side=near((.32, -.45, -.70)), jaw_back=near((.32, -.18, -.76)))
        pivot, angle, slide = np.array(build["pivot"]), math.radians(build["angle_deg"]), np.array(build["slide"])

        def arc(p, w):
            """Where a point of the jaw itself is when the jaw has turned by the share w of its angle."""
            y, z = p[1] - pivot[1], p[2] - pivot[2]
            return np.array([p[0], pivot[1] + y * math.cos(angle * w) - z * math.sin(angle * w), pivot[2] + y * math.sin(angle * w) + z * math.cos(angle * w)]) + slide * w

        row = dict(text=CANDIDATES[tag]["text"] if tag in CANDIDATES else CANDIDATES[CHOSEN]["text"], pivot=build["pivot"], angle_deg=build["angle_deg"], slide=build["slide"], body=build["body"],
                   opening_at_1=round(float(np.linalg.norm(delta[up_i] - delta[low_i], axis=1).max()), 4), moved_vertices=int((np.abs(delta).max(1) > 1e-7).sum()),
                   highest_moved_point=round(float(co[np.abs(delta).max(1) > 1e-7, 2].max()), 3), furthest_back_moved_point=round(float(co[skin & (np.abs(delta).max(1) > 1e-7), 1].max()), 3))
        row["points"] = {}
        for key, v in points.items():
            p, d = co[v], delta[v]
            rigid = arc(p, 1) - p
            share = float(np.linalg.norm(d) / max(np.linalg.norm(rigid), 1e-9))
            half_way = arc(p, .5 * share) if share <= 1.001 else p + d / 2
            row["points"][key] = dict(what=TRACKED[key], at=[round(float(x), 3) for x in p], back=round(float(d[1]), 4), down=round(float(-d[2]), 4), back_per_down=round(float(d[1] / max(-d[2], 1e-9)), 2),
                                      share_of_the_jaw_turn=round(share, 2), radius=round(float(np.linalg.norm((p - pivot)[1:])), 3),
                                      straight_path_off_the_arc_at_half=round(float(np.linalg.norm(p + d / 2 - half_way)), 4))
        row["chin_to_lip_length"] = dict(rest=round(float(np.linalg.norm(co[points["chin_tip"]] - co[points["lower_lip"]])), 4),
                                         **{f"{w:g}": round(float(np.linalg.norm((co + delta * w)[points["chin_tip"]] - (co + delta * w)[points["lower_lip"]])), 4) for w in (.5, 1)})
        row["skin"] = folds(co, faces[:f_old], delta, (.25, .5, .6, .7, .8, .9, 1))
        for text, extra in (("smile 1", fm.both(smile=1)), ("frown 1", fm.both(mouthFrown=1)), ("wide 1", dict(mouthWide=1)), ("pucker 1", dict(mouthPucker=1))):
            other = sum(keys[k] * v for k, v in extra.items())
            with_jaw, alone = folds(co + other, faces[:f_old], delta, (1,))["1"], folds(co, faces[:f_old], other, (1,))["1"]
            row["skin"][f"{text} + jaw 1"] = dict(edges_folded_over=folds(co, faces[:f_old], other + delta, (1,))["1"]["edges_folded_over"], of_which_without_the_jaw=alone["edges_folded_over"],
                                                  largest_area_ratio=with_jaw["largest_area_ratio"])
        # the lower teeth and the tongue against the skin: how near they come to the surface they sit behind
        lower_inside = np.array([v for v in np.unique(np.concatenate([faces[made["faces_teeth"]].ravel(), faces[made["faces_tongue"]].ravel()])) if np.abs(delta[v]).max() > 1e-7])
        gaps = {}
        for w in STEPS:
            p = co + delta * w
            tree = BVHTree.FromPolygons([Vector(v) for v in p], [tuple(f) for f in faces[:f_old]])
            gaps[f"{w:g}"] = round(min(tree.find_nearest(Vector(p[v]))[3] for v in lower_inside), 4)
        row["lower_teeth_and_tongue_nearest_skin"] = gaps
        same = [k for k in keys if k != "jawOpen" and np.abs(keys[k] - reference[2][k]).max() == 0]
        row["same_as_B_mouth"] = dict(rest_shape=bool(np.abs(co - reference[0]).max() == 0 and (faces == reference[1]).all() and np.abs(uv - reference[4]).max() == 0 and (material == reference[5]).all()),
                                      keys_other_than_jawOpen=len(same), keys=len(keys), jawOpen_largest_difference=round(float(np.abs(delta - reference[2]["jawOpen"]).max()), 5))
        row["tracked"] = {key: dict(rest=co[v].tolist(), move=delta[v].tolist()) for key, v in points.items()}
        report[tag] = row
        print(tag, json.dumps({k: v for k, v in row.items() if k != "tracked"}))
    if write:
        (root / "jaw_measure.json").write_text(json.dumps(report, indent=1))
    return report


def around(angle, at, distance=4):
    s, c = math.sin(math.radians(angle)), math.cos(math.radians(angle))
    return Vector(at) + Vector((s, -c, 0)) * distance


def snap(text, angle, at, size, scale):
    shoot(root / "cache/view.png", around(angle, at), at, size, ortho=scale)
    return label(Image.open(root / "cache/view.png").convert("RGB"), text)


VIEWS = (("front", 0), ("left45", -45), ("right45", 45), ("left90", -90), ("right90", 90))      # the side of the picture the camera stands on


def compare():
    (root / "cache").mkdir(exist_ok=True)
    whole, close, combined, profile = {}, {}, {}, {}
    for tag, c in CANDIDATES.items():
        fb.load(root / tag / f"jaw_{tag}.glb")
        for w in STEPS:
            fm.pose(jawOpen=w)
            for view, angle in VIEWS:
                whole[tag, w, view] = snap(f"{c['text']} / jawOpen {w:g} / {view}", angle, (0, 0, -.14), (420, 420), 2.35)
            profile[tag, w] = snap(f"{c['text']} / jawOpen {w:g}", -90, (0, -.36, -.56), (520, 520), 1.5)
            if w >= .75:
                close[tag, w] = [snap(f"{c['text']} / jawOpen {w:g}", -90, (0, -.48, -.68), (420, 420), 1.15), snap("left45", -45, (0, -.36, -.68), (420, 420), 1.15), snap("front", 0, (0, 0, -.68), (420, 420), 1.15), None]
                at = Vector((0, -.5, -.75))                # from below and in front: the teeth, the tongue and the floor of the mouth
                shoot(root / "cache/view.png", at + Vector((0, -2.2, -1.6)), at, (420, 420), ortho=1.15)
                close[tag, w][3] = label(Image.open(root / "cache/view.png").convert("RGB"), "from below")
        for text, keys in COMBOS:
            fm.pose(**keys)
            combined[tag, text] = [snap(f"{c['text']} / {text}", 0, (0, 0, -.5), (380, 380), 1.5), snap("left60", -60, (0, -.2, -.5), (380, 380), 1.5)]
    for view, _ in VIEWS:
        sheet(root / f"jaw_candidates_{view}.png", [whole[tag, w, view] for tag in CANDIDATES for w in STEPS], len(STEPS))
    sheet(root / "jaw_candidates_profile.png", [profile[tag, w] for tag in CANDIDATES for w in STEPS], len(STEPS))
    sheet(root / "jaw_candidates_close.png", [t for tag in CANDIDATES for w in (.75, 1) for t in close[tag, w]], 8)
    sheet(root / "jaw_candidates_combined.png", [t for tag in CANDIDATES for text, _ in COMBOS for t in combined[tag, text]], 2 * len(COMBOS))


def path():
    """Fixed camera at the character's right side: the axis, and the way the chin and the lower lip go as the mouth opens."""
    report = json.loads((root / "jaw_measure.json").read_text())
    size, scale, at = 760, 1.62, Vector((0, -.22, -.60))
    px = lambda p: (size / 2 + (at.y - p[1]) / scale * size, size / 2 - (p[2] - at.z) / scale * size)
    colours = dict(chin_tip=(255, 70, 60), chin_bottom=(255, 170, 0), lower_lip=(0, 200, 255), jaw_side=(120, 255, 120), jaw_back=(230, 120, 255))
    tiles = []
    for tag, c in CANDIDATES.items():
        fb.load(root / tag / f"jaw_{tag}.glb")
        shots = {}
        for w in (0, 1):
            fm.pose(jawOpen=w)
            shoot(root / "cache/view.png", around(-90, at), at, (size, size), ortho=scale)
            shots[w] = Image.open(root / "cache/view.png").convert("RGB")
        im = Image.blend(shots[1], shots[0], .28)
        draw = ImageDraw.Draw(im)
        row = report[tag]
        pivot, angle, slide = np.array(row["pivot"]), math.radians(row["angle_deg"]), np.array(row["slide"])
        ear = [px((0, EAR["y"][1], EAR["z"][1])), px((0, EAR["y"][0], EAR["z"][0]))]
        draw.rectangle([ear[0], ear[1]], outline=(255, 255, 255))
        draw.text((ear[0][0] + 3, ear[0][1] - 16), "ear", fill="white", stroke_width=2, stroke_fill="black", font_size=13)
        x, y = px(pivot)
        for key, track in row["tracked"].items():
            p, d = np.array(track["rest"]), np.array(track["move"])
            share = row["points"][key]["share_of_the_jaw_turn"]
            if key in ("chin_tip", "lower_lip"):
                draw.line([(x, y), px(p)], fill=(90, 90, 90), width=1)
                draw.line([(x, y), px(p + d)], fill=(255, 255, 255), width=1)
            turned = []                                    # the arc a point of the jaw would follow
            for w in np.linspace(0, min(share, 1), 30):
                yy, zz = p[1] - pivot[1], p[2] - pivot[2]
                turned.append(px((0, pivot[1] + yy * math.cos(angle * w) - zz * math.sin(angle * w) + slide[1] * w, pivot[2] + yy * math.sin(angle * w) + zz * math.cos(angle * w) + slide[2] * w)))
            draw.line(turned, fill=(255, 255, 255), width=1)
            draw.line([px(p), px(p + d)], fill=colours[key], width=3)
            for w in STEPS:
                q = px(p + d * w)
                draw.ellipse([q[0] - 5, q[1] - 5, q[0] + 5, q[1] + 5], fill=colours[key], outline="black")
        draw.line([(x - 13, y), (x + 13, y)], fill=(255, 255, 0), width=3)
        draw.line([(x, y - 13), (x, y + 13)], fill=(255, 255, 0), width=3)
        draw.ellipse([x - 8, y - 8, x + 8, y + 8], outline=(255, 255, 0), width=2)
        if np.abs(slide).max() > 0:
            draw.line([(x, y), px(pivot + slide)], fill=(255, 255, 0), width=3)
        tip, lip = row["points"]["chin_tip"], row["points"]["lower_lip"]
        note = [f"{c['text']}   axis y {pivot[1]:+.2f} z {pivot[2]:+.2f}   {row['angle_deg']:g} deg" + (f"   slide {-slide[1]:g} forward" if np.abs(slide).max() > 0 else ""),
                f"opening {row['opening_at_1']:.3f}   chin: down {tip['down']:.3f} back {tip['back']:.3f}   lip: down {lip['down']:.3f} back {lip['back']:.3f}"]
        for k, line in enumerate(note):
            draw.text((8, 6 + 20 * k), line, fill="white", stroke_width=2, stroke_fill="black", font_size=16)
        for k, key in enumerate(colours):
            draw.text((8, size - 20 * (len(colours) - k) - 26), TRACKED[key], fill=colours[key], stroke_width=2, stroke_fill="black", font_size=14)
        draw.text((8, size - 24), "yellow: axis   dots: jawOpen 0, .25, .5, .75, 1   white curve: true arc   pale: closed mouth", fill="white", stroke_width=2, stroke_fill="black", font_size=13)
        tiles.append(im)
    sheet(root / "jaw_paths.png", tiles, 3)


def adopt():
    """The chosen candidate as a model of its own, checked like B_mouth was and against B_mouth."""
    use(CHOSEN, json.loads((root / CHOSEN / "build.json").read_text())["jaw"]["angle_deg"])
    fm.NAME, fm.out = NAME, root
    fm.build()
    fm.verify()
    report = measure([NAME], write=False)
    (root / "jaw_adopted.json").write_text(json.dumps({k: v for k, v in report[NAME].items() if k != "tracked"}, indent=1))
    fm.render()


def video():
    """The current jaw and the chosen one side by side, opening and closing slowly: from the front above, from the side below."""
    heads = [("", root / "A/jaw_A.glb", -1.12, 1.16, 0), (".001", root / f"{NAME}.glb", 1.12, 1.16, 0), (".002", root / "A/jaw_A.glb", -1.12, -1.22, 90), (".003", root / f"{NAME}.glb", 1.12, -1.22, 90)]
    scene = fb.load(heads[0][1])
    for _, glb, *_ in heads[1:]:
        bpy.ops.import_scene.gltf(filepath=str(glb))
    for o in bpy.data.objects:
        o.rotation_mode = "XYZ"
        if o.type == "MESH" and o.name.startswith("head") and "." in o.name:
            bpy.context.view_layer.objects.active = o
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
            o.data.polygons.foreach_set("use_smooth", [False] * len(o.data.polygons))
    for suffix, _, x, z, _ in heads:
        bpy.data.objects["head_root" + suffix].location = (x, 0, z)
    stops = [(0, 0), (.8, 0), (4.6, 1), (5.6, 1), (9.4, 0), (10.0, 0), (11.1, 1), (11.7, 1), (12.8, 0), (13.4, 0)]      # seconds, jawOpen: slowly, then at a natural speed
    fps, seconds = 30, stops[-1][0]
    cam = scene.camera
    cam.data.type, cam.data.ortho_scale = "ORTHO", 4.9
    cam.location, cam.rotation_euler = (0, -8, -.16), (math.pi / 2, 0, 0)
    scene.timeline_markers.new(f"left: A, current     right: {CANDIDATES[CHOSEN]['text'][0]}, improved     jawOpen 0 - 1 - 0 slowly", frame=1)
    scene.timeline_markers.new(f"left: A, current     right: {CANDIDATES[CHOSEN]['text'][0]}, improved     at a natural speed", frame=int(10.0 * fps) + 1)
    for frame in range(int(seconds * fps)):
        t = frame / fps
        i = max(k for k, s in enumerate(stops) if s[0] <= t)
        a, b = stops[i], stops[min(i + 1, len(stops) - 1)]
        w = blink.ease((t - a[0]) / (b[0] - a[0])) if b[0] > a[0] else 0
        for suffix, _, x, z, yaw in heads:
            s, c = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
            fm.pose(suffix, head_yaw=yaw, target=Vector((x + 6 * s, -6 * c, z - .07)), jawOpen=a[1] * (1 - w) + b[1] * w)
        for o in bpy.data.objects:
            if o.name.startswith(("head_root", "eye_")):
                o.keyframe_insert("rotation_euler", frame=frame + 1)
            if o.type == "MESH" and o.name.startswith("head"):
                o.data.shape_keys.key_blocks["jawOpen"].keyframe_insert("value", frame=frame + 1)
    scene.frame_start, scene.frame_end, scene.render.fps = 1, int(seconds * fps), fps
    scene.render.resolution_x, scene.render.resolution_y = 1120, 1120
    scene.render.use_stamp = True
    for part in ("date", "time", "render_time", "frame", "frame_range", "memory", "hostname", "camera", "lens", "scene", "filename", "sequencer_strip", "note"):
        setattr(scene.render, "use_stamp_" + part, False)
    scene.render.use_stamp_marker, scene.render.stamp_font_size = True, 24
    scene.render.stamp_background = (0, 0, 0, .45)
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format, scene.render.ffmpeg.codec, scene.render.ffmpeg.constant_rate_factor = "MPEG4", "H264", "HIGH"
    scene.render.filepath = str(root / "jaw_compare.mp4")
    bpy.ops.render.render(animation=True)


for step in steps:
    if step in ("candidates", "measure", "compare", "path", "adopt", "video"):
        globals()[step]()
