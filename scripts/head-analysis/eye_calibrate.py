"""Calibrate the resting gaze of the eyeballs made by eye_rig.py. Run with Blender in background.

    blender -b --factory-startup -P eye_calibrate.py -- <out> <ab> <eyes> <step>...

<out>   new, existing folder outside this repository (results are written here)
<ab>    folder produced by compare_heads.py (only its lib/ is used)
<eyes>  folder produced by eye_rig.py (B_eyes.blend, B_eyes.glb, eyes.json, rig.json); read only
steps   analyze, candidates, final, verify, render, video        See docs/head-eyes-calibration.md.

The iris is turned outwards inside each eyeball, so a node rotation of zero still means "looking
straight ahead" and the eyes are aimed at a point exactly as before.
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
split = sys.argv.index("--") + 4
steps, sys.argv = sys.argv[split:], sys.argv[:split]     # eye_rig must not see step names it also knows
import eye_rig as rig          # checks the folders; runs none of its own steps
from eye_rig import CAMERA, EYES, Image, ImageDraw, inside, label, sheet, shoot

out = rig.out
base = Path(rig.args[2]).resolve()
if base == out:
    raise ValueError("Write to a new folder, not to the one that holds B_eyes")

CANDIDATES = [("now", 0, 0), ("3", 3, 3), ("6", 6, 6), ("9", 9, 9), ("12", 12, 12)]   # name, outward degrees left, right
BALANCE = 1.6                 # wanted white area, ear side / nose side, while looking at the camera
RECOMMENDED = None            # set by `candidates` (per-eye fit to BALANCE) and stored in calibration.json
GAIN = 1.0                    # eye angle = gain x angle to the target
NEAR, FAR = 1.5, 60           # distances for the vergence test; the camera is 6 away


def white_balance(name, outward):
    """Visible white on the ear side and on the nose side of the iris, front projection."""
    eyes = json.loads((base / "eyes.json").read_text())[name]
    info = json.loads((base / "rig.json").read_text())[name]
    poly, c, r = np.array(eyes["poly"]), np.array(info["center"]), info["radius"]
    side = 1 if name == "L" else -1
    th, al = math.radians(outward), math.asin(rig.IRIS_RADIUS / r)
    axis = np.array([side * math.sin(th), -math.cos(th), 0])
    g = 0.0005
    gx, gz = np.meshgrid(np.arange(poly[:, 0].min(), poly[:, 0].max(), g), np.arange(poly[:, 1].min(), poly[:, 1].max(), g))
    pts = np.c_[gx.ravel(), gz.ravel()]
    pts = pts[inside(poly, pts)]
    dx, dz = pts[:, 0] - c[0], pts[:, 1] - c[2]
    u = np.c_[dx, -np.sqrt(np.maximum(r * r - dx * dx - dz * dz, 0)), dz] / r
    iris = u @ axis > math.cos(al)
    ix = c[0] + r * math.cos(al) * axis[0]
    ear = (pts[:, 0] - ix) * side > 0
    mid = (poly[:, 0].min() + poly[:, 0].max()) / 2
    return dict(iris_from_middle=float((ix - mid) * side), opening_width=float(np.ptp(poly[:, 0])),
                white_ear=float((~iris & ear).sum() * g * g), white_nose=float((~iris & ~ear).sum() * g * g))


def vergence(distance):
    info = json.loads((base / "rig.json").read_text())
    return math.degrees(math.atan((info["L"]["center"][0] - info["R"]["center"][0]) / 2 / distance))


def analyze():
    info = json.loads((base / "rig.json").read_text())
    result = {"vergence_deg": {str(d): vergence(d) for d in (NEAR, 3, 6, 12, FAR)}, "eyes": {}}
    cam = vergence(-CAMERA.y + EYES.y)
    for name in "RL":
        rows = {}
        for k in (0, 3, 6, 9, 12, 15):
            w = white_balance(name, k - cam)
            rows[str(k)] = dict(w, ratio=w["white_ear"] / w["white_nose"])
        # outward turn that gives the wanted balance while looking at the camera
        lo, hi = 0.0, 20.0
        for _ in range(40):
            mid = (lo + hi) / 2
            w = white_balance(name, mid - cam)
            lo, hi = (mid, hi) if w["white_ear"] / w["white_nose"] > BALANCE else (lo, mid)
        r = info[name]["radius"]
        result["eyes"][name] = dict(radius=r, travel_per_10deg=r * math.sin(math.radians(10)),
                                    travel_ratio_to_tight_ball=r / json.loads((base / "eyes.json").read_text())[name]["tight_fit"]["radius"],
                                    at_camera=rows, fitted_outward=round((lo + hi) / 2, 1))
    result["camera_vergence_deg"] = cam
    result["recommended"] = {name: result["eyes"][name]["fitted_outward"] for name in "LR"}
    (out / "calibration.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))
    return result


def recommended():
    return RECOMMENDED or json.loads((out / "calibration.json").read_text())["recommended"]


def make(name, left, right):
    """Copy of B_eyes whose irises are turned outwards by the given angles; the head is untouched."""
    info = json.loads((base / "rig.json").read_text())
    bpy.ops.wm.open_mainfile(filepath=str(base / "B_eyes.blend"))
    for key, turn in (("L", left), ("R", -right)):
        eye = bpy.data.objects["eye_" + key]
        old = eye.data
        new = rig.eyeball("new", eye.location, info[key]["radius"], turn=turn)
        eye.data = new.data
        eye.data.name = "eye_" + key
        bpy.data.objects.remove(new)
        bpy.data.meshes.remove(old)
        eye["gaze_offset_deg"] = float(turn)       # kept in the GLB as node extras
    bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{name}.blend"))
    bpy.ops.export_scene.gltf(filepath=str(out / f"{name}.glb"), export_image_format="AUTO",
                              export_vertex_color="MATERIAL", export_extras=True)
    return out / f"{name}.glb"


def aim(suffix="", head_yaw=0, target=None, angles=(0, 0), gain=GAIN):
    """Pose one imported model; `suffix` picks a second copy (".001").  Returns the eye angles used."""
    rootobj = bpy.data.objects["head_root" + suffix]
    rootobj.rotation_euler = (0, 0, math.radians(head_yaw))
    bpy.context.view_layer.update()
    used = {}
    for key in "LR":
        eye = bpy.data.objects[f"eye_{key}{suffix}"]
        yaw, pitch = rig.gaze_angles(eye, target) if target is not None else angles
        yaw, pitch = yaw * gain, pitch * gain
        eye.rotation_euler = (math.radians(-pitch), 0, math.radians(yaw))
        used[key] = (yaw, pitch)
    bpy.context.view_layer.update()
    return used


def tile(prefix, text, size=400, **how):
    """Head and eye close-up, perspective camera in front."""
    used = aim(**how)
    eyes = bpy.data.objects["head_root"].matrix_world @ EYES
    shoot(out / f"cache/{prefix}_head.png", CAMERA, (0, 0, 0), (size, size), lens=95)
    shoot(out / f"cache/{prefix}_eyes.png", CAMERA, eyes, (960, 360), lens=250)
    im = Image.new("RGB", (size, size + size * 3 // 8))
    im.paste(Image.open(out / f"cache/{prefix}_head.png"))
    im.paste(Image.open(out / f"cache/{prefix}_eyes.png").resize((size, size * 3 // 8)), (0, size))
    note = "  ".join(f"{k} {a[0]:+.0f}/{a[1]:+.0f}" for k, a in used.items())
    ImageDraw.Draw(im).text((8, size - 22), note, fill="white", stroke_width=2, stroke_fill="black", font_size=14)
    return label(im, text)


def candidates():
    fit = analyze()["recommended"]
    todo = CANDIDATES + [("fit", fit["L"], fit["R"])]
    columns = []
    for name, left, right in todo:
        rig.load(make(f"candidate_{name}", left, right))
        text = f"{name}: L {left:g} / R {right:g} out"
        column = [tile(f"c{name}", text + " / at camera", target=CAMERA)]
        aim()
        for view, angle in (("left45", -45), ("right45", 45)):
            s, c = math.sin(math.radians(angle)), math.cos(math.radians(angle))
            shoot(out / f"cache/c{name}_{view}.png", Vector((s, -c, 0)) * 3, (0, 0, 0), (400, 400), ortho=2.08)
            column.append(label(Image.open(out / f"cache/c{name}_{view}.png").convert("RGB"), f"{name} / {view} / eyes straight"))
            eyes = Vector((0, -.53, -.05))
            shoot(out / f"cache/c{name}_{view}_eyes.png", eyes + Vector((s, -c, 0)) * 3, eyes, (960, 360), ortho=.8)
            column.append(Image.open(out / f"cache/c{name}_{view}_eyes.png").convert("RGB").resize((400, 150)))
        columns.append(column)
    w = 400
    heights = [im.size[1] for im in columns[0]]
    im = Image.new("RGB", (w * len(columns), sum(heights)), "#19263a")
    for i, column in enumerate(columns):
        y = 0
        for t in column:
            im.paste(t, (i * w, y))
            y += t.size[1]
    im.save(out / "candidates.png")
    # the close-ups alone, large
    sheet(out / "candidates_eyes.png", [label(Image.open(out / f"cache/c{n}_eyes.png").convert("RGB"), f"{n}: L {l:g} / R {r:g} out, looking at the camera")
                                        for n, l, r in todo], 2)


if "analyze" in steps:
    analyze()
if "candidates" in steps:
    candidates()


def final():
    fit = recommended()
    make("B_eyes_cal", fit["L"], fit["R"])
    print("B_eyes_cal", fit, (out / "B_eyes_cal.glb").stat().st_size, "bytes")


def render():
    rig.load(out / "B_eyes_cal.glb")
    d = -CAMERA.y + EYES.y
    x, z = d * math.tan(math.radians(25)), d * math.tan(math.radians(15))
    at = lambda dist: Vector((EYES.x, EYES.y - dist, EYES.z))
    shots = [("front, camera", dict(target=CAMERA)), ("look left", dict(target=CAMERA + Vector((-x, 0, 0)))),
             ("look right", dict(target=CAMERA + Vector((x, 0, 0)))), ("look up", dict(target=CAMERA + Vector((0, 0, z)))),
             ("look down", dict(target=CAMERA + Vector((0, 0, -z)))), (f"near target ({NEAR})", dict(target=at(NEAR))),
             (f"far target ({FAR})", dict(target=at(FAR))), ("eyes at rest (0, 0)", dict()),
             ("head turned, eyes on camera", dict(head_yaw=30, target=CAMERA)), ("head turned, eyes on camera", dict(head_yaw=-30, target=CAMERA)),
             ("head turned, eyes straight", dict(head_yaw=30)), ("up left", dict(target=CAMERA + Vector((-x, 0, z))))]
    sheet(out / "gaze_sheet.png", [tile(f"g{i}", text, size=480, **how) for i, (text, how) in enumerate(shots)], 4)
    # is the iris travel too large?  The ball is about 1.45 times the tight fit, so compare gains
    tiles = []
    for gain in (1.0, 0.85, 0.7):
        for text, how in (("look left 25", dict(target=CAMERA + Vector((-x, 0, 0)))), ("look right 25", dict(target=CAMERA + Vector((x, 0, 0)))),
                          ("head 30, eyes on camera", dict(head_yaw=30, target=CAMERA)), ("head -30, eyes on camera", dict(head_yaw=-30, target=CAMERA))):
            tiles.append(tile(f"k{gain}{text}", f"gain {gain} / {text}", size=480, gain=gain, **how))
    sheet(out / "gain_sheet.png", tiles, 4)
    # eyelid interference at the ends of the tested range
    tiles = []
    for i, (yaw, pitch) in enumerate([(-rig.YAW_TEST, rig.PITCH_TEST), (0, rig.PITCH_TEST), (rig.YAW_TEST, rig.PITCH_TEST), (-rig.YAW_TEST, 0),
                                      (rig.YAW_TEST, 0), (-rig.YAW_TEST, -rig.PITCH_TEST), (0, -rig.PITCH_TEST), (rig.YAW_TEST, -rig.PITCH_TEST)]):
        aim(angles=(yaw, pitch))
        for view, angle in (("front", 0), ("side", 50 if yaw <= 0 else -50)):
            s, c = math.sin(math.radians(angle)), math.cos(math.radians(angle))
            shoot(out / f"cache/limit{i}_{view}.png", EYES + Vector((s, -c, .25 if pitch < 0 else -.15)) * 3, EYES, (960, 360), ortho=.8)
            tiles.append(label(Image.open(out / f"cache/limit{i}_{view}.png").resize((640, 240)), f"yaw {yaw:+d} pitch {pitch:+d} / {view}"))
    sheet(out / "limits_sheet.png", tiles, 4)


def video():
    """Before (B_eyes) on the left, after (B_eyes_cal) on the right, same motion."""
    scene = rig.load(base / "B_eyes.glb")
    bpy.ops.import_scene.gltf(filepath=str(out / "B_eyes_cal.glb"))
    shift = Vector((1.05, 0, 0))
    models = (("", -shift), (".001", shift))
    for suffix, offset in models:
        for o in bpy.data.objects:
            if o.name in ("head_root" + suffix, "eye_L" + suffix, "eye_R" + suffix):
                o.rotation_mode = "XYZ"
        bpy.data.objects["head_root" + suffix].location = offset
    for text, offset in (("before", -shift), ("after", shift)):
        bpy.ops.object.text_add(location=offset + Vector((-.95, -.9, .9)), rotation=(math.pi / 2, 0, 0))
        bpy.context.object.data.body = text
        bpy.context.object.data.size = .12
        mat = bpy.data.materials.new(text)
        mat.diffuse_color = (.02, .02, .02, 1)
        bpy.context.object.data.materials.append(mat)
    fps, frames = 30, 360
    ease = lambda t: .5 - .5 * math.cos(math.pi * max(0, min(1, t)))
    d = -CAMERA.y + EYES.y
    x, z = d * math.tan(math.radians(25)), d * math.tan(math.radians(15))
    near = d - NEAR
    stops = [(0, 0, 0, 0, 0), (1, 0, 0, 0, 0), (2, -x, 0, 0, 0), (3.5, x, 0, 0, 0), (4.5, 0, 0, 0, 0), (5.25, 0, z, 0, 0), (6.25, 0, -z, 0, 0),
             (7, 0, 0, 0, 0), (8, 0, 0, near, 0), (9, 0, 0, 0, 0), (10, 0, 0, 0, 30), (11.5, 0, 0, 0, -30), (12, 0, 0, 0, 0)]
    # seconds, target x, target z, target moved towards the face, head yaw
    for frame in range(frames):
        t = frame / fps
        i = max(k for k, s in enumerate(stops) if s[0] <= t)
        a, b = stops[i], stops[min(i + 1, len(stops) - 1)]
        w = ease((t - a[0]) / (b[0] - a[0])) if b[0] > a[0] else 0
        tx, tz, ty, yaw = (a[k] + (b[k] - a[k]) * w for k in (1, 2, 3, 4))
        for suffix, offset in models:
            aim(suffix, yaw, CAMERA + offset + Vector((tx, ty, tz)))
            for name in ("head_root", "eye_L", "eye_R"):
                bpy.data.objects[name + suffix].keyframe_insert("rotation_euler", frame=frame + 1)
    cam = scene.camera
    cam.data.type, cam.data.ortho_scale = "ORTHO", 4.2
    cam.location = (0, -6, 0)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    scene.frame_start, scene.frame_end, scene.render.fps = 1, frames, fps
    scene.render.resolution_x, scene.render.resolution_y = 1280, 640
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.filepath = str(out / "gaze_before_after.mp4")
    bpy.ops.render.render(animation=True)


def verify():
    fit = recommended()
    info = json.loads((base / "rig.json").read_text())
    eyes = json.loads((base / "eyes.json").read_text())
    report = {"inputs": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (base / "B_eyes.blend", base / "B_eyes.glb")}}

    def head_hash():
        me = bpy.data.objects["head"].data
        co = np.empty(len(me.vertices) * 3, "f")
        me.vertices.foreach_get("co", co)
        uv = np.empty(len(me.loops) * 2, "f")
        me.uv_layers.active.data.foreach_get("uv", uv)
        return hashlib.sha256(co.tobytes() + uv.tobytes()).hexdigest(), len(me.polygons)

    bpy.ops.wm.open_mainfile(filepath=str(base / "B_eyes.blend"))
    before = head_hash()
    bpy.ops.wm.open_mainfile(filepath=str(out / "B_eyes_cal.blend"))
    report["head_unchanged"] = before == head_hash()
    report["head_triangles"] = before[1]
    # the GLB as a viewer will read it
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(out / "B_eyes_cal.glb"))
    objs = bpy.data.objects
    for o in objs:
        o.rotation_mode = "XYZ"
    bpy.context.view_layer.update()
    report["glb"] = dict(bytes=(out / "B_eyes_cal.glb").stat().st_size, nodes={o.name: (o.parent.name if o.parent else None) for o in objs},
                         triangles={o.name: len(o.data.polygons) for o in objs if o.type == "MESH"})
    swing = math.degrees(math.acos(math.cos(math.radians(rig.YAW_TEST)) * math.cos(math.radians(rig.PITCH_TEST))))
    for key in "LR":
        eye = objs["eye_" + key]
        r = info[key]["radius"]
        co = np.array([v.co[:] for v in eye.data.vertices])
        # iris axis: mean direction of the black corners
        col = eye.data.color_attributes[0]
        dark = {eye.data.loops[i].vertex_index for i, c in enumerate(col.data) if max(c.color[:3]) < .1}
        axis = rig.unit(co[sorted(dark)].mean(0))
        lid = np.array(eyes[key]["lid"])
        open_angle = float(np.degrees(np.arccos(np.clip(rig.unit(lid - np.array(info[key]["center"])) @ [0, -1, 0], -1, 1))).max())
        report["glb"][key] = dict(
            rest_rotation=[round(math.degrees(a), 6) for a in eye.rotation_euler], extras_gaze_offset_deg=eye.get("gaze_offset_deg"),
            iris_axis_outward_deg=float(math.degrees(math.atan2(axis[0], -axis[1])) * (1 if key == "L" else -1)),
            iris_axis_up_deg=float(math.degrees(math.asin(axis[2]))), wanted_outward_deg=fit[key],
            origin_error=float((eye.matrix_world.translation - Vector(info[key]["center"])).length),
            origin_is_centre=float(np.abs(np.linalg.norm(co, axis=1) - r).max()),
            back_never_seen=bool(open_angle + swing + fit[key] < rig.RINGS[-1]), reach_needed=open_angle + swing + fit[key])
    still = objs["eye_R"].matrix_world.copy()
    objs["eye_L"].rotation_euler = (math.radians(-10), 0, math.radians(20))
    bpy.context.view_layer.update()
    sight = objs["eye_L"].matrix_world.to_3x3() @ Vector((0, -1, 0))
    report["glb"]["eye_L_alone_line_of_sight"] = [math.degrees(math.atan2(sight.x, -sight.y)), math.degrees(math.asin(sight.z))]
    report["glb"]["eye_R_unmoved"] = bool(still == objs["eye_R"].matrix_world)
    # aiming: the angle to a target is unchanged by the calibration, and both eyes converge on it
    objs["eye_L"].rotation_euler = (0, 0, 0)
    report["aim_at_camera"] = {k: [round(a, 3) for a in v] for k, v in aim(target=CAMERA).items()}
    report["aim_near"] = {k: [round(a, 3) for a in v] for k, v in aim(target=Vector((EYES.x, EYES.y - NEAR, EYES.z))).items()}
    report["aim_far"] = {k: [round(a, 3) for a in v] for k, v in aim(target=Vector((EYES.x, EYES.y - FAR, EYES.z))).items()}
    report["inputs_after"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (base / "B_eyes.blend", base / "B_eyes.glb")}
    report["inputs_unchanged"] = report["inputs"] == report["inputs_after"]
    (out / "verify.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


for step in steps:
    if step in ("final", "verify", "render", "video"):
        globals()[step]()
