"""Compare how glossy the head material should be. Run with Blender in background.

    blender -b --factory-startup -P material_gloss.py -- <out> <ab> <glb> <step>...

<out>   new, existing folder outside this repository (results are written here)
<ab>    folder produced by compare_heads.py (only its lib/ is used, for Pillow)
<glb>   model to look at, e.g. B_eyes_blink.glb; read only
steps   stills, video        See docs/head-material-gloss.md.

Six copies of the model stand side by side under the same lights, camera and exposure; only the
roughness of their materials differs.  Nothing is written back to the model.
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
out, ab, glb, steps = Path(args[0]).resolve(), Path(args[1]).resolve(), Path(args[2]).resolve(), args[3:]
root = Path(__file__).resolve().parents[2]
if out.is_relative_to(root) or not out.is_dir() or out == glb.parent:
    raise ValueError("<out> must be an existing folder outside the repository, not the model's folder")
sys.path.insert(0, str(ab / "lib"))
from PIL import Image, ImageDraw

# name, roughness of skin, hair (and brows, lashes), eyeballs.  Metallic stays 0 everywhere.
VARIANTS = [("roughness 0.85", .85, .85, .85), ("roughness 0.60", .60, .60, .60), ("roughness 0.40", .40, .40, .40), ("roughness 0.25", .25, .25, .25),
            ("skin 0.60 / hair 0.40 / eyes 0.25", .60, .40, .25), ("skin 0.85 / hair 0.40 / eyes 0.25", .85, .40, .25)]
DARK = 0.30          # texture brightness below this counts as hair
COLUMNS, STEP = 3, (2.15, 2.25)
SIZE = 640           # pixels per model


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    roots = []
    for n, (name, skin, hair, eyes) in enumerate(VARIANTS):
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(glb))
        mine = set(bpy.data.objects) - before
        top = next(o for o in mine if o.parent is None)
        top.rotation_mode = "XYZ"
        top.location = ((n % COLUMNS - (COLUMNS - 1) / 2) * STEP[0], 0, ((len(VARIANTS) - 1) // COLUMNS / 2 - n // COLUMNS) * STEP[1])
        roots.append(top)
        for o in mine:
            if o.type != "MESH":
                continue
            if o.name.startswith("head"):          # the faces are flat; Blender does not need the stored normals
                bpy.context.view_layer.objects.active = o
                bpy.ops.mesh.customdata_custom_splitnormals_clear()
            for mat in o.data.materials:
                tree = mat.node_tree
                shader = next(x for x in tree.nodes if x.type == "BSDF_PRINCIPLED")
                shader.inputs["Metallic"].default_value = 0
                image = next((x for x in tree.nodes if x.type == "TEX_IMAGE"), None)
                if image is None:                  # eyeballs: vertex colours
                    shader.inputs["Roughness"].default_value = eyes
                elif skin == hair:
                    shader.inputs["Roughness"].default_value = skin
                else:                              # hair and skin share one texture: split them by its brightness
                    grey, test, mix = tree.nodes.new("ShaderNodeRGBToBW"), tree.nodes.new("ShaderNodeMath"), tree.nodes.new("ShaderNodeMapRange")
                    test.operation = "GREATER_THAN"
                    test.inputs[1].default_value = DARK
                    mix.inputs["To Min"].default_value, mix.inputs["To Max"].default_value = hair, skin
                    tree.links.new(image.outputs["Color"], grey.inputs["Color"])
                    tree.links.new(grey.outputs["Val"], test.inputs[0])
                    tree.links.new(test.outputs["Value"], mix.inputs["Value"])
                    tree.links.new(mix.outputs["Result"], shader.inputs["Roughness"])
    # one studio for all: three suns (the same direction everywhere) and a sky that is brighter above
    for rotation, energy, angle in (((.95, 0, -.6), 1.9, 12), ((1.2, 0, .9), .5, 40), ((-1.0, 0, 2.6), 1.8, 12)):
        bpy.ops.object.light_add(type="SUN", rotation=rotation)
        bpy.context.object.data.energy = energy
        bpy.context.object.data.angle = math.radians(angle)
    world = scene.world = bpy.data.worlds.new("Studio")
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    coord, split, ramp = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeSeparateXYZ"), nodes.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value, ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = -1, .15, .8
    links.new(coord.outputs["Generated"], split.inputs["Vector"])
    links.new(split.outputs["Z"], ramp.inputs["Value"])
    links.new(ramp.outputs["Result"], nodes["Background"].inputs["Strength"])
    nodes["Background"].inputs["Color"].default_value = (.8, .82, .86, 1)
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.cycles.max_bounces = 4
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0
    scene.render.film_transparent = False
    bpy.ops.object.camera_add(location=(0, -8, 0), rotation=(math.pi / 2, 0, 0))
    scene.camera = bpy.context.object
    rows = -(-len(VARIANTS) // COLUMNS)
    scene.camera.data.type, scene.camera.data.ortho_scale = "ORTHO", COLUMNS * STEP[0]
    scene.render.resolution_x, scene.render.resolution_y = COLUMNS * SIZE, int(COLUMNS * SIZE * rows * STEP[1] / (COLUMNS * STEP[0]))
    scene.render.resolution_percentage = 100
    return scene, roots


def labelled(path, note):
    im = Image.open(path).convert("RGB")
    draw = ImageDraw.Draw(im)
    w, h = im.size[0] / COLUMNS, im.size[1] / -(-len(VARIANTS) // COLUMNS)
    for n, (name, *_) in enumerate(VARIANTS):
        draw.text((n % COLUMNS * w + 12, n // COLUMNS * h + 10), f"{name} / {note}", fill="white", stroke_width=2, stroke_fill="black", font_size=22)
    im.save(path)


def stills():
    scene, roots = build()
    for name, yaw in (("front", 0), ("turned45", 45), ("turned-45", -45)):
        for top in roots:
            top.rotation_euler = (0, 0, math.radians(yaw))
        scene.render.filepath = str(out / f"gloss_{name}.png")
        bpy.ops.render.render(write_still=True)
        labelled(out / f"gloss_{name}.png", name)
    # the eye area, cut from a larger front render: this is where a matt and a glossy eyeball differ
    for top in roots:
        top.rotation_euler = (0, 0, 0)
    scene.render.resolution_percentage = 250
    scene.render.filepath = str(out / "cache_front.png")
    bpy.ops.render.render(write_still=True)
    big = Image.open(out / "cache_front.png").convert("RGB")
    px = big.size[0] / (COLUMNS * STEP[0])                     # pixels per unit
    w, h = int(1.0 * px), int(.42 * px)
    im = Image.new("RGB", (COLUMNS * w, -(-len(VARIANTS) // COLUMNS) * h))
    for n, (name, *_) in enumerate(VARIANTS):
        x, z = big.size[0] / 2 + (roots[n].location.x + .02) * px, big.size[1] / 2 - (roots[n].location.z - .07) * px
        at = (n % COLUMNS * w, n // COLUMNS * h)
        im.paste(big.crop((int(x - w / 2), int(z - h / 2), int(x - w / 2) + w, int(z - h / 2) + h)), at)
        ImageDraw.Draw(im).text((at[0] + 12, at[1] + 10), name, fill="white", stroke_width=2, stroke_fill="black", font_size=22)
    im.save(out / "gloss_eyes.png")
    (out / "cache_front.png").unlink()


def video():
    scene, roots = build()
    fps, seconds = 24, 5
    for frame in range(fps * seconds):
        yaw = 50 * math.sin(2 * math.pi * frame / (fps * seconds))
        for top in roots:
            top.rotation_euler = (0, 0, math.radians(yaw))
            top.keyframe_insert("rotation_euler", frame=frame + 1)
    for n, (name, *_) in enumerate(VARIANTS):
        bpy.ops.object.text_add(location=roots[n].location + Vector((-1.0, -1.5, .98)), rotation=(math.pi / 2, 0, 0))
        text = bpy.context.object
        text.data.body, text.data.size = name, .075
        mat = bpy.data.materials.new("label")
        mat.diffuse_color = (.02, .02, .02, 1)
        text.data.materials.append(mat)
    scene.cycles.samples = 16
    scene.render.resolution_x, scene.render.resolution_y = (int(v * .6) // 2 * 2 for v in (scene.render.resolution_x, scene.render.resolution_y))   # H.264 needs even sizes
    scene.frame_start, scene.frame_end, scene.render.fps = 1, fps * seconds, fps
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.filepath = str(out / "gloss_turn.mp4")
    bpy.ops.render.render(animation=True)


for step in steps:
    if step in ("stills", "video"):
        globals()[step]()
