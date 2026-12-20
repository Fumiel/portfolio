"""Import the high and low GLB into two separate Blender scenes (read-only use of the GLBs).

Creates scenes HEAD_HIGH and HEAD_LOW in the current Blender session, each holding
one imported object named head_high / head_low. Existing scenes with those names are
rebuilt. The source files are only read; nothing is exported or saved here.

Run inside Blender, either:
  blender -b --python setup_scenes.py -- '{"high": "C:/.../high.glb", "low": "C:/.../low.glb"}'
or through Meshy DCC `execute_python` with
  runpy.run_path(<this file>, init_globals={"CFG": {...}})
"""
import json
import sys
import time

import bpy


def get_cfg():
    cfg = globals().get("CFG")
    if cfg is None and "--" in sys.argv:
        cfg = json.loads(sys.argv[sys.argv.index("--") + 1])
    if cfg is None:
        raise RuntimeError("no CFG given")
    return cfg


def purge_scene(name):
    sc = bpy.data.scenes.get(name)
    if sc is None:
        return
    for ob in list(sc.collection.all_objects):
        data = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if data is not None and data.users == 0 and isinstance(data, bpy.types.Mesh):
            bpy.data.meshes.remove(data)
    if len(bpy.data.scenes) > 1:
        bpy.data.scenes.remove(sc)


def import_into(scene_name, path, obj_name):
    purge_scene(scene_name)
    sc = bpy.data.scenes.get(scene_name) or bpy.data.scenes.new(scene_name)
    bpy.context.window.scene = sc
    before = set(bpy.data.objects)
    t = time.time()
    # merge_vertices=False keeps the glTF vertex split exactly as stored in the file.
    bpy.ops.import_scene.gltf(filepath=path, merge_vertices=False)
    new = [o for o in bpy.data.objects if o not in before]
    info = []
    for o in new:
        info.append({
            "name": o.name, "type": o.type, "parent": o.parent.name if o.parent else None,
            "location": list(o.location), "rotation_euler": list(o.rotation_euler),
            "scale": list(o.scale),
        })
    meshes = [o for o in new if o.type == "MESH"]
    if len(meshes) == 1:
        meshes[0].name = obj_name
        meshes[0].data.name = obj_name
    return {"scene": scene_name, "source": path, "import_seconds": round(time.time() - t, 2),
            "imported_objects_before_rename": info,
            "mesh_objects": [o.name for o in meshes]}


cfg = get_cfg()
RESULT = {"blender": bpy.app.version_string, "imports": []}
# Low first (small), then high, so memory problems show up late and clearly.
RESULT["imports"].append(import_into("HEAD_LOW", cfg["low"], "head_low"))
RESULT["imports"].append(import_into("HEAD_HIGH", cfg["high"], "head_high"))
RESULT["scenes"] = [s.name for s in bpy.data.scenes]
print(json.dumps(RESULT, indent=2))
