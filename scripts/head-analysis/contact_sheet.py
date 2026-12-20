"""Tile PNG files into one contact sheet (uses Blender's image API + numpy, no PIL needed).

CFG = {"rows": [["a.png", "b.png"], ["c.png", "d.png"]], "out": "sheet.png", "cell": [600, 600]}
All paths absolute. Images are nearest-neighbour resampled to the cell size.
"""
import json
import sys

import bpy
import numpy as np


def get_cfg():
    cfg = globals().get("CFG")
    if cfg is None and "--" in sys.argv:
        cfg = json.loads(sys.argv[sys.argv.index("--") + 1])
    return cfg


def load(path, cw, ch):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    px = px.reshape(h, w, 4)
    ys = (np.arange(ch) * h / ch).astype(int)
    xs = (np.arange(cw) * w / cw).astype(int)
    return px[ys][:, xs]


cfg = get_cfg()
cw, ch = cfg.get("cell", [600, 600])
rows = cfg["rows"]
ncol = max(len(r) for r in rows)
sheet = np.zeros((ch * len(rows), cw * ncol, 4), dtype=np.float32)
sheet[..., 3] = 1
for ri, row in enumerate(rows):
    for ci, p in enumerate(row):
        if not p:
            continue
        y0 = (len(rows) - 1 - ri) * ch  # Blender images are bottom-up
        sheet[y0:y0 + ch, ci * cw:(ci + 1) * cw] = load(p, cw, ch)
out = bpy.data.images.new("ANALYSIS_sheet", cw * ncol, ch * len(rows), alpha=False)
out.pixels.foreach_set(sheet.reshape(-1))
out.filepath_raw = cfg["out"]
out.file_format = "PNG"
out.save()
bpy.data.images.remove(out)
RESULT = {"out": cfg["out"], "size": [cw * ncol, ch * len(rows)]}
