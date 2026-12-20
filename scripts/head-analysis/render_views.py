"""Render orthographic comparison views of one object with the viewport (OpenGL) renderer.

Needs a Blender GUI session with a 3D viewport (wireframe overlays do not exist in
background mode). Images are written to CFG["outdir"]; keep that outside the repository.

CFG = {
  "object": "head_low", "outdir": "C:/.../renders", "prefix": "low",
  "views": ["front", "back", "char_left", "char_right", "q_front_left", "q_front_right"],
  "modes": ["solid", "flat", "wire", "material"],
  "center": [0, 0, 0], "ortho_scale": 2.1, "res": [1200, 1200]
}

Modes
  solid     Workbench studio light, shading normals exactly as imported
  flat      same, but on a temporary flat-shaded copy (true triangle geometry)
  wire      solid + all-edges wireframe overlay
  flatwire  flat + all-edges wireframe overlay
  material  EEVEE material preview (shows the normal map if the material has one)

The only scene changes are a helper camera (ANALYSIS_cam) and temporary copies that are
removed again. The analysed mesh itself is not edited.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

VIEW_DIRS = {  # direction from the look-at point towards the camera (face looks along -Y)
    "front": (0, -1, 0), "back": (0, 1, 0),
    "char_left": (1, 0, 0), "char_right": (-1, 0, 0),
    "q_front_left": (1, -1, 0), "q_front_right": (-1, -1, 0),
    "q_back_left": (1, 1, 0), "q_back_right": (-1, 1, 0),
    "top": (0, 0, 1), "bottom": (0, 0, -1),
    "front_up30": (0, -1, 0.577), "front_down30": (0, -1, -0.577),
}


def get_cfg():
    cfg = globals().get("CFG")
    if cfg is None and "--" in sys.argv:
        cfg = json.loads(sys.argv[sys.argv.index("--") + 1])
    return cfg


def find_view3d():
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            if area.type == "VIEW_3D":
                region = next(r for r in area.regions if r.type == "WINDOW")
                return win, area, region
    raise RuntimeError("no 3D viewport found; run in a GUI Blender")


cfg = get_cfg()
src = bpy.data.objects[cfg["object"]]
scene = src.users_scene[0]
win, area, region = find_view3d()
win.scene = scene
space = area.spaces.active
os.makedirs(cfg["outdir"], exist_ok=True)

cam_data = bpy.data.cameras.get("ANALYSIS_cam") or bpy.data.cameras.new("ANALYSIS_cam")
cam = bpy.data.objects.get("ANALYSIS_cam") or bpy.data.objects.new("ANALYSIS_cam", cam_data)
if cam.name not in scene.collection.all_objects:
    scene.collection.objects.link(cam)
cam_data.type = "ORTHO"
cam_data.ortho_scale = cfg.get("ortho_scale", 2.1)
cam_data.clip_start, cam_data.clip_end = 0.01, 100
scene.camera = cam
space.camera = cam
space.region_3d.view_perspective = "CAMERA"
res = cfg.get("res", [1200, 1200])
scene.render.resolution_x, scene.render.resolution_y = res
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False

sh = space.shading
ov = space.overlay
for ob in scene.collection.all_objects:
    ob.select_set(False)

# keep overlays minimal so that only wireframes are added in the wire modes
for attr in ("show_floor", "show_axis_x", "show_axis_y", "show_axis_z", "show_cursor",
             "show_object_origins", "show_relationship_lines", "show_text", "show_extras",
             "show_outline_selected", "show_bones", "show_stats", "show_annotation",
             "show_ortho_grid"):
    if hasattr(ov, attr):
        setattr(ov, attr, False)

flat = None
hidden = []
for ob in scene.collection.all_objects:  # show only the analysed object
    if ob.type == "MESH" and ob is not src and not ob.hide_get():
        ob.hide_set(True)
        hidden.append(ob)


def ensure_flat():
    global flat
    if flat is None:
        me = src.data.copy()
        flat = bpy.data.objects.new(src.name + "_TMPFLAT", me)
        scene.collection.objects.link(flat)
        # removing custom normals + shade flat => shading shows real triangle normals only
        if "custom_normal" in me.attributes:
            me.attributes.remove(me.attributes["custom_normal"])
        me.polygons.foreach_set("use_smooth", [False] * len(me.polygons))
        me.update()
    return flat


written = []
center = Vector(cfg.get("center", (0, 0, 0)))
try:
    for mode in cfg.get("modes", ["solid"]):
        use_flat = mode in ("flat", "flatwire")
        target = ensure_flat() if use_flat else src
        src.hide_set(use_flat)
        if flat is not None:
            flat.hide_set(not use_flat)
        if mode == "material":
            sh.type = "MATERIAL"
            sh.use_scene_lights = False
            sh.use_scene_world = False
            sh.studio_light = cfg.get("hdri", "forest.exr")
            sh.studiolight_rotate_z = 0.0
            sh.studiolight_intensity = 1.0
            sh.studiolight_background_alpha = 0.0
        else:
            sh.type = "SOLID"
            sh.light = "STUDIO"
            sh.color_type = "SINGLE"
            sh.single_color = (0.8, 0.8, 0.8)
            sh.show_cavity = False
            sh.show_shadows = False
            sh.show_xray = False
            sh.show_object_outline = False
            sh.show_backface_culling = False
            sh.background_type = "VIEWPORT"
            sh.background_color = (0.25, 0.25, 0.27)
        wire = mode in ("wire", "flatwire")
        ov.show_overlays = True
        ov.show_wireframes = wire
        ov.wireframe_threshold = 1.0
        ov.wireframe_opacity = 1.0
        for view in cfg.get("views", ["front"]):
            d = Vector(VIEW_DIRS[view]).normalized()
            cam.location = center + d * 10
            cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
            if abs(d.z) > 0.99:  # top / bottom: keep the face (-Y) pointing down the image
                cam.rotation_euler = (0, 0, 0) if d.z > 0 else (math.pi, 0, 0)
            bpy.context.view_layer.update()
            path = os.path.join(cfg["outdir"], "%s_%s_%s.png" % (cfg.get("prefix", src.name), mode, view))
            scene.render.filepath = path
            with bpy.context.temp_override(window=win, area=area, region=region, scene=scene):
                bpy.ops.render.opengl(write_still=True, view_context=True)
            written.append(path)
finally:
    if flat is not None:
        me = flat.data
        bpy.data.objects.remove(flat, do_unlink=True)
        bpy.data.meshes.remove(me)
    src.hide_set(False)
    for ob in hidden:
        ob.hide_set(False)
    ov.show_wireframes = False

RESULT = {"written": written}
