"""Eye-bulge sphere fits and head symmetry-plane estimate (read-only).

CFG = {
  "object": "head_high",
  "eyes": {"char_right": [-0.23, -0.07], "char_left": [0.26, -0.05]},   # approx (x, z) seen from the front
  "half_extent": [0.07, 0.03],          # search window half size in x and z around each eye
  "face_box": {"x": [-0.45, 0.45], "y_max": -0.25, "z": [-0.80, 0.12]}  # region used for the symmetry fit
}
Conventions: Blender Z up, the face looks along -Y, +X is the character's left.
"""
import json
import math
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree


def get_cfg():
    cfg = globals().get("CFG")
    if cfg is None and "--" in sys.argv:
        cfg = json.loads(sys.argv[sys.argv.index("--") + 1])
    return cfg


def fit_sphere(p):
    A = np.c_[2 * p, np.ones(len(p))]
    b = (p ** 2).sum(1)
    sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    c = sol[:3]
    r = math.sqrt(max(sol[3] + c @ c, 0))
    return c, r


cfg = get_cfg()
ob = bpy.data.objects[cfg["object"]]
me = ob.data
nv = len(me.vertices)
co = np.empty(nv * 3, dtype=np.float32)
me.vertices.foreach_get("co", co)
co = co.reshape(-1, 3).astype(np.float64)
no = np.empty(nv * 3, dtype=np.float32)
me.vertices.foreach_get("normal", no)
no = no.reshape(-1, 3).astype(np.float64)

R = {"object": ob.name, "eyes": {}}
hx, hz = cfg.get("half_extent", [0.07, 0.03])
centers = {}
for name, (ex, ez) in cfg["eyes"].items():
    # front-most surface inside the window: vertices facing the viewer in front of the head
    m = (np.abs(co[:, 0] - ex) < hx) & (np.abs(co[:, 2] - ez) < hz) & (co[:, 1] < 0) & (no[:, 1] < -0.2)
    p = co[m]
    info = {"window_vertices": int(m.sum())}
    if len(p) >= 20:
        sel = np.ones(len(p), dtype=bool)
        for tol in (0.02, 0.01, 0.005, 0.003, 0.002, 0.0015, 0.0015):
            c, r = fit_sphere(p[sel])
            res = np.abs(np.linalg.norm(p - c, axis=1) - r)
            sel = res < tol
            if sel.sum() < 20:
                break
        q = p[sel]
        res = np.abs(np.linalg.norm(q - c, axis=1) - r)
        patch = q.mean(0)
        d = patch - c
        d /= np.linalg.norm(d)
        info.update({
            "sphere_center": [round(float(v), 4) for v in c],
            "sphere_radius": round(float(r), 4),
            "inlier_vertices": int(sel.sum()),
            "inlier_rms_residual": float(np.sqrt((res ** 2).mean())),
            "visible_patch_min": [round(float(v), 4) for v in q.min(0)],
            "visible_patch_max": [round(float(v), 4) for v in q.max(0)],
            "visible_patch_centroid": [round(float(v), 4) for v in patch],
            "visible_patch_width_x": round(float(q[:, 0].max() - q[:, 0].min()), 4),
            "visible_patch_height_z": round(float(q[:, 2].max() - q[:, 2].min()), 4),
            # direction sphere centre -> middle of the exposed patch, as angles from straight ahead (-Y)
            "patch_direction_yaw_deg(+=towards char left/+X)": round(math.degrees(math.atan2(d[0], -d[1])), 2),
            "patch_direction_pitch_deg(+=up)": round(math.degrees(math.asin(d[2])), 2),
            "front_most_point": [round(float(v), 4) for v in q[np.argmin(q[:, 1])]],
        })
        centers[name] = c
    R["eyes"][name] = info

if len(centers) == 2:
    a, b = centers["char_right"], centers["char_left"]
    v = b - a
    R["eye_line"] = {
        "interocular_distance": round(float(np.linalg.norm(v)), 4),
        "midpoint": [round(float(x), 4) for x in (a + b) / 2],
        "roll_deg(+=char left eye higher)": round(math.degrees(math.atan2(v[2], v[0])), 2),
        "yaw_deg(+=char left eye further back)": round(math.degrees(math.atan2(v[1], v[0])), 2),
    }

# ---- symmetry plane of the face region --------------------------------------
fb = cfg.get("face_box", {"x": [-0.45, 0.45], "y_max": -0.25, "z": [-0.80, 0.12]})
m = ((co[:, 0] > fb["x"][0]) & (co[:, 0] < fb["x"][1]) & (co[:, 1] < fb["y_max"]) &
     (co[:, 2] > fb["z"][0]) & (co[:, 2] < fb["z"][1]))
face = co[m]
rng = np.random.default_rng(0)
tgt = face[rng.choice(len(face), size=min(len(face), 60000), replace=False)]
srcp = face[rng.choice(len(face), size=min(len(face), 1500), replace=False)]
kd = KDTree(len(tgt))
for i, p in enumerate(tgt):
    kd.insert(Vector(p), i)
kd.balance()


def cost(yaw, roll, off):
    # mirror plane normal: +X rotated by yaw about Z and roll about Y (degrees)
    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cr, sr = math.cos(math.radians(roll)), math.sin(math.radians(roll))
    n = np.array([cy * cr, sy * cr, sr])
    refl = srcp - 2 * ((srcp @ n) - off)[:, None] * n
    d = np.array([kd.find(Vector(p))[2] for p in refl])
    return float(np.median(d))


best = (1e9, 0, 0, 0)
grid = [(y, r, o) for y in range(-20, 21, 4) for r in range(-20, 21, 4) for o in np.arange(-0.08, 0.081, 0.02)]
for step_a, step_o in ((4, 0.02), (1, 0.005), (0.25, 0.00125)):
    if step_a != 4:
        _, y0, r0, o0 = best
        grid = [(y0 + i * step_a, r0 + j * step_a, o0 + k * step_o)
                for i in range(-3, 4) for j in range(-3, 4) for k in range(-3, 4)]
    for y, r, o in grid:
        c = cost(y, r, o)
        if c < best[0]:
            best = (c, y, r, o)
c, y, r, o = best
R["face_symmetry_plane"] = {
    "method": "grid search minimising median distance between mirrored face-region vertices and the surface",
    "face_region_vertices": int(m.sum()),
    "median_mirror_distance": round(c, 5),
    "median_mirror_distance_for_plane_x=0": round(cost(0, 0, 0), 5),
    "normal_yaw_deg(head turned about Z; +=face turned towards char right/-X)": y,
    "normal_roll_deg(head tilted about Y; +=top of head towards char right/-X)": r,
    "plane_offset_along_normal": round(float(o), 4),
}
RESULT = R
