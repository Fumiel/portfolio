"""Crop and enlarge a region of an image, and report dark / light column profiles.

CFG = {"src": "in.png", "box": [x0, y0, x1, y1], "scale": 8, "out": "crop.png",
       "dark_luma": 0.22, "white_luma": 0.6, "white_sat": 0.18}
box is in pixels with the origin at the top-left. Used to measure where the iris sits
inside the eye opening of the 2D reference image.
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


cfg = get_cfg()
img = bpy.data.images.load(cfg["src"], check_existing=False)
w, h = img.size
px = np.empty(w * h * 4, dtype=np.float32)
img.pixels.foreach_get(px)
bpy.data.images.remove(img)
px = px.reshape(h, w, 4)[::-1]  # top-down
x0, y0, x1, y1 = cfg["box"]
crop = px[y0:y1, x0:x1]
rgb = crop[..., :3]
luma = rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
sat = rgb.max(-1) - rgb.min(-1)
dark = luma < cfg.get("dark_luma", 0.22)
white = (luma > cfg.get("white_luma", 0.6)) & (sat < cfg.get("white_sat", 0.18))


def span(mask):
    cols = np.where(mask.any(0))[0]
    rows = np.where(mask.any(1))[0]
    if len(cols) == 0:
        return None
    ys, xs = np.nonzero(mask)
    return {"x_min": int(cols[0] + x0), "x_max": int(cols[-1] + x0),
            "y_min": int(rows[0] + y0), "y_max": int(rows[-1] + y0),
            "centroid_x": round(float(xs.mean() + x0), 2), "centroid_y": round(float(ys.mean() + y0), 2),
            "pixels": int(mask.sum())}


RESULT = {"image_size": [w, h], "box": cfg["box"], "dark": span(dark), "white": span(white),
          "dark_pixels_per_column": dark.sum(0).tolist(), "white_pixels_per_column": white.sum(0).tolist()}
if cfg.get("out"):
    s = int(cfg.get("scale", 8))
    big = np.repeat(np.repeat(crop, s, axis=0), s, axis=1)[::-1]
    out = bpy.data.images.new("ANALYSIS_crop", big.shape[1], big.shape[0], alpha=True)
    out.pixels.foreach_set(np.ascontiguousarray(big).reshape(-1))
    out.filepath_raw = cfg["out"]
    out.file_format = "PNG"
    out.save()
    bpy.data.images.remove(out)
    RESULT["out"] = cfg["out"]
