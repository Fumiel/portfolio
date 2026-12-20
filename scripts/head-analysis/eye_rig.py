"""Independent eyeballs for candidate B. Run with Blender in background.

    blender -b --factory-startup -P eye_rig.py -- <out> <ab> <step>...

<out>  new, existing folder outside this repository (results are written here)
<ab>   folder produced by compare_heads.py (B.blend, B.jpg, lib/); read only
steps  measure, build, verify, render, video        See docs/head-eyes.md.
"""
import io
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

if not bpy.app.background:
    raise RuntimeError("Use an isolated background process")
args = sys.argv[sys.argv.index("--") + 1:]
out, ab = Path(args[0]).resolve(), Path(args[1]).resolve()
steps = args[2:]
root = Path(__file__).resolve().parents[2]
if out.is_relative_to(root) or not out.is_dir() or out == ab:
    raise ValueError("Create a separate output directory outside this repository")
sys.path[:0] = [str(ab / "lib"), str(Path(__file__).parent)]
from inspect_glb import read_glb
from PIL import Image, ImageDraw
from scipy import ndimage

(out / "cache").mkdir(exist_ok=True)
SOURCE = root / "assets/raw/head-meshy75-multiview-v01-high-textured.glb"
# Blender axes: up +Z, face -Y, character's left +X.  eye_L is the character's left eye.
SEEDS = {"R": (-0.225, -0.062), "L": (0.268, -0.045)}   # rough (x, z) of each eye seen from the front
S = 2000                    # px per unit of the measuring render
WIN = (0.36, 0.18)          # measuring window (x, z)
K = 7                       # lid vertices between the two corners, per lid
LID_OUT = 0.002             # lid edge: outline moved outwards (front projection)
COVER = 0.97                # the opening may reach this fraction of the ball's radius, seen from the front
LIFT = 0.002                # smallest gap between the ball and the eyelid loops
RING_OUT = 0.014            # outer ring of the eyelid loop
SEGMENTS = 24               # eyeball segments around the gaze axis
RINGS = (45, 58, 72, 88, 106, 126, 148)   # sclera rings, degrees from the gaze axis
IRIS_RADIUS = 0.0415        # same linear size for both eyes
WHITE, BLACK = (217, 216, 215), (8, 7, 7)  # medians of the painted source eye
YAW_LIMIT, PITCH_LIMIT = 30, 18     # range used when aiming at a point
YAW_TEST, PITCH_TEST = 35, 25       # wider range checked for gaps and poke-through
TEX = 2048                  # new atlas; the 1536 px atlas of B is pasted unscaled at the top left
OLD = 1536
DENSITY = 1500              # px per unit for the rebuilt eye area
GRID = 0.004                # spacing of the depth samples around the eyes
DEPTH_TOLERANCE = 0.002     # largest depth error of the rebuilt surface at those samples
MAX_EXTRA = 80              # at most this many added vertices per eye
SPACING = 0.008             # added vertices keep this distance from the outlines and from each other


def unit(x):
    x = np.asarray(x, float)
    return x / np.maximum(1e-20, np.linalg.norm(x, axis=-1, keepdims=True))


def weights(p, t):
    a, b, c = (t[:, k] for k in range(3))
    u, v, r = b - a, c - a, p - a
    n = np.cross(u, v)
    m = np.maximum((n * n).sum(1), 1e-30)
    j, k = (np.cross(r, v) * n).sum(1) / m, (np.cross(u, r) * n).sum(1) / m
    return np.stack((1 - j - k, j, k), 1)


def fit_sphere(p):
    sol = np.linalg.lstsq(np.c_[2 * p, np.ones(len(p))], (p ** 2).sum(1), rcond=None)[0]
    return sol[:3], math.sqrt(sol[3] + sol[:3] @ sol[:3])


_source = None


def source():
    """Eye-region crop of the textured original: vertices, faces, UVs, base colour, BVH."""
    global _source
    if _source is None:
        _, _, g, data = read_glb(SOURCE)
        p = g["meshes"][0]["primitives"][0]

        def array(index, width):
            a = g["accessors"][index]
            b = g["bufferViews"][a["bufferView"]]
            return np.frombuffer(data, {5126: "<f4", 5125: "<u4"}[a["componentType"]], a["count"] * width,
                                 b.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, width)

        v = array(p["attributes"]["POSITION"], 3)[:, [0, 2, 1]].astype(float)
        v[:, 1] *= -1
        f = array(p["indices"], 1).reshape(-1, 3)
        uv = array(p["attributes"]["TEXCOORD_0"], 2)
        b = g["bufferViews"][g["images"][0]["bufferView"]]
        tex = np.asarray(Image.open(io.BytesIO(data[b["byteOffset"]:b["byteOffset"] + b["byteLength"]])).convert("RGB"))
        c = v[f].mean(1)
        f = f[(np.abs(c[:, 0]) < 0.55) & (c[:, 1] < -0.2) & (c[:, 2] > -0.3) & (c[:, 2] < 0.25)]
        ids, inv = np.unique(f, return_inverse=True)
        v, f, uv = v[ids], inv.reshape(-1, 3), uv[ids]
        _source = v, f, uv, tex, BVHTree.FromPolygons(v.tolist(), f.tolist(), all_triangles=True)
    return _source


def front_color(points):
    """Base colour of the original as seen from the front at the (x, z) of each point; False where nothing is hit."""
    v, f, uv, tex, bvh = source()
    points = np.asarray(points, float)
    hits = [bvh.ray_cast((x, -2, z), (0, 1, 0)) for x, _, z in points.tolist()]
    ok = np.array([h[0] is not None for h in hits])
    ids = np.array([h[2] for h in hits if h[0] is not None])
    pos = np.array([h[0][:] for h in hits if h[0] is not None])
    t = (uv[f[ids]] * weights(pos, v[f[ids]])[:, :, None]).sum(1)
    rgb = np.zeros((len(points), 3), np.uint8)
    rgb[ok] = tex[tuple(((t[:, ::-1] * tex.shape[:2]).astype(int) % tex.shape[:2]).T)]
    return rgb, ok


def front_hit(x, z):
    hit = source()[4].ray_cast((x, -2, z), (0, 1, 0))
    if hit[0] is None:
        raise RuntimeError(f"no surface at {x}, {z}")
    return np.array(hit[0][:])


def inside(poly, pts):
    """Even-odd test: which 2D points lie inside the polygon."""
    pts = np.atleast_2d(pts)
    a, b = poly, np.roll(poly, -1, 0)
    y = pts[:, 1, None]
    cross = (a[:, 1] > y) != (b[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        x = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
    return (cross & (pts[:, 0, None] < x)).sum(1) % 2 == 1


def offset(poly, d):
    """Move the vertices of a counter-clockwise polygon outwards by d (mitred)."""
    e0 = unit(poly - np.roll(poly, 1, 0))
    e1 = unit(np.roll(poly, -1, 0) - poly)
    n = unit(e0[:, [1, 0]] * [1, -1] + e1[:, [1, 0]] * [1, -1])
    cos = (n * (e0[:, [1, 0]] * [1, -1])).sum(1)
    return poly + n * (d / np.maximum(cos, 0.5))[:, None]


# ---------------------------------------------------------------- measure

def front_render(name):
    path = out / f"cache/front_{name}.npz"
    if path.exists():
        d = np.load(path)
        return d["P"], d["C"]
    v, f, uv, tex, bvh = source()
    cx, cz = SEEDS[name]
    w, h = int(WIN[0] * S), int(WIN[1] * S)
    P = np.full((h, w, 3), np.nan)
    C = np.zeros((h, w, 3), np.uint8)
    for y in range(h):
        z = cz + (h / 2 - y - .5) / S
        hits = [bvh.ray_cast((cx + (x + .5 - w / 2) / S, -2, z), (0, 1, 0)) for x in range(w)]
        ok = [x for x in range(w) if hits[x][0] is not None]
        pos = np.array([hits[x][0][:] for x in ok])
        ids = np.array([hits[x][2] for x in ok])
        t = (uv[f[ids]] * weights(pos, v[f[ids]])[:, :, None]).sum(1)
        P[y, ok] = pos
        C[y, ok] = tex[tuple(((t[:, ::-1] * tex.shape[:2]).astype(int) % tex.shape[:2]).T)]
    np.savez(path, P=P, C=C)
    return P, C


def greedy(chain, k):
    """k points of a polyline that keep its shape best (farthest-point insertion)."""
    keep = [0, len(chain) - 1]
    for _ in range(k):
        bend, span = (0.0025, None), (0, None)   # real corners first, then halve the longest span
        for a, b in zip(keep, keep[1:]):
            if b - a < 2:
                continue
            p, d = chain[a + 1:b] - chain[a], unit(chain[b] - chain[a])
            dist = np.abs(p[:, 0] * d[1] - p[:, 1] * d[0])
            i = int(dist.argmax())
            bend = max(bend, (dist[i], a + 1 + i), key=lambda t: t[0])
            length = np.linalg.norm(np.diff(chain[a:b + 1], axis=0), axis=1).cumsum()
            span = max(span, (length[-1], min(a + 1 + int(np.searchsorted(length, length[-1] / 2)), b - 1)), key=lambda t: t[0])
        keep = sorted(keep + [bend[1] if bend[1] is not None else span[1]])
    return chain[keep[1:-1]]


def measure():
    result = {}
    for name in "RL":
        P, C = front_render(name)
        C = C.astype(int)
        cx, cz = SEEDS[name]
        h, w = C.shape[:2]
        X = cx + (np.arange(w) + .5 - w / 2) / S
        Z = cz + (h / 2 - np.arange(h) - .5) / S
        white = (C.min(2) > 140) & (np.ptp(C, axis=2) < 40)
        lab, n = ndimage.label(white)
        white = np.isin(lab, [i + 1 for i, s in enumerate(ndimage.sum(white, lab, range(1, n + 1))) if s > 300])
        # sphere: start from the painted white, then use every pixel that lies on the sphere
        m = ndimage.binary_erosion(white, iterations=3)
        for _ in range(12):
            cen, r = fit_sphere(P[m])
            dist = np.linalg.norm(P - cen, axis=2) - r
            on = np.abs(dist) < 0.0015
            lab, n = ndimage.label(on)
            ids = np.unique(lab[white & on])
            ids = ids[ids > 0]
            m = ndimage.binary_fill_holes(np.isin(lab, ids[ndimage.sum(on, lab, ids) > 200]))
            m = ndimage.binary_erosion(m, iterations=2)
        # the eyelids stand in front of the ball; the iris is the near-black paint on the ball
        ball = (dist < 0.0035) & (dist > -0.006)
        lab, n = ndimage.label(ball)
        ball = np.isin(lab, np.unique(lab[m]))
        iris = (C.max(2) < 25) & ball
        opening = ndimage.binary_fill_holes(ndimage.binary_closing(white | iris, iterations=3))
        lab, n = ndimage.label(opening)
        opening = lab == np.bincount(lab[white]).argmax()
        yy, xx = np.where(opening)
        mid = np.array([xx.mean(), yy.mean()])
        # outline by angle around the centroid, counter-clockwise on screen, starting at +x
        outline = []
        for a in np.radians(np.arange(0, 360, 0.5)):
            t = np.arange(0, 400, 0.25)
            px = np.clip((mid[0] + t * np.cos(a)).astype(int), 0, w - 1)
            py = np.clip((mid[1] - t * np.sin(a)).astype(int), 0, h - 1)
            last = np.where(opening[py, px])[0].max()
            outline.append([cx + (mid[0] + t[last] * np.cos(a) + .5 - w / 2) / S,
                            cz + (h / 2 - (mid[1] - t[last] * np.sin(a)) - .5) / S])
        outline = np.array(outline)
        half = len(outline) // 2
        poly = np.concatenate([outline[:1], greedy(outline[:half + 1], K),
                               outline[half:half + 1], greedy(np.r_[outline[half:], outline[:1]], K)])
        # The painted eye is wider than the tight sphere above (the surface flattens towards the outer
        # corner), so the ball is the smallest sphere fitted to the whole opening whose outline, seen
        # from the front, covers that opening.
        gx, gz = np.meshgrid(X, Z)
        p = P[ndimage.binary_erosion(inside(poly, np.c_[gx.ravel(), gz.ravel()]).reshape(h, w), iterations=3)]
        tight = dict(center=cen.tolist(), radius=r, rms=float(dist[m].std()))
        for r in np.arange(0.08, 0.16, 0.0025):
            for _ in range(60):
                d = p - cen
                n = np.linalg.norm(d, axis=1)
                cen = cen - np.linalg.lstsq(-d / n[:, None], n - r, rcond=None)[0]
            cover = float(np.hypot(poly[:, 0] - cen[0], poly[:, 1] - cen[2]).max() / r)
            if cover <= COVER:
                break
        res = np.linalg.norm(p - cen, axis=1) - r
        rms = float(res.std())
        # eyelid loops on the original surface, lifted where they would touch the ball
        lift = lambda q, gap: cen + unit(q - cen) * np.maximum(np.linalg.norm(q - cen, axis=1), r + gap)[:, None]
        lid0 = np.array([front_hit(*p) for p in offset(poly, LID_OUT)])
        ring0 = np.array([front_hit(*p) for p in offset(poly, RING_OUT)])
        lid, ring = lift(lid0, LIFT), lift(ring0, LIFT)
        edge = np.array([front_hit(*p) for p in offset(poly, -LID_OUT)])      # on the ball
        paint = np.array([front_hit(*p) for p in offset(poly, 2 * LID_OUT)])   # where the wall takes its colour
        # painted iris: boundary between black and white, as a cone around an axis through the centre
        pts = []
        for y in range(h):
            for x in np.where(iris[y, 1:] != iris[y, :-1])[0]:
                lo, hi = max(0, x - 6), min(w, x + 8)
                if white[y, lo:hi].any() and iris[y, lo:hi].any() and ball[y, lo:hi].all():
                    pts.append(P[y, x])
        u = unit(np.array(pts) - cen)
        # the lids hide the top and bottom of the iris, so only the yaw is measurable; pitch is taken as 0
        best = min((np.degrees(np.arccos(np.clip(u @ [math.sin(a), -math.cos(a), 0], -1, 1))).std(), a)
                   for a in np.radians(np.arange(-40, 40, 0.25)))
        ix = np.where(iris.any(0))[0]
        result[name] = dict(
            center=cen.tolist(), radius=float(r), fit_rms=rms, fit_range=[float(res.min()), float(res.max())], cover=cover,
            tight_fit=tight, lid_lift=float(np.linalg.norm(lid - lid0, axis=1).max()),
            ring_lift=float(np.linalg.norm(ring - ring0, axis=1).max()),
            opening_x=[float(X[xx.min()]), float(X[xx.max()])], opening_z=[float(Z[yy.max()]), float(Z[yy.min()])],
            iris_x=[float(X[ix.min()]), float(X[ix.max()])], painted_yaw=float(np.degrees(best[1])),
            painted_yaw_spread=float(best[0]), poly=poly.tolist(), lid=lid.tolist(), ring=ring.tolist(),
            edge=edge.tolist(), paint=paint.tolist())
        print(name, json.dumps({k: v for k, v in result[name].items() if k not in ("poly", "lid", "ring", "edge", "paint")}))
        img = Image.fromarray(C.astype(np.uint8)).resize((w * 2, h * 2), Image.NEAREST)
        draw = ImageDraw.Draw(img)
        to_px = lambda q: ([((x - cx) * S + w / 2) * 2 for x in q[:, 0]], [(h / 2 - (z - cz) * S) * 2 for z in q[:, 1]])
        for q, color in ((outline, "#00ff00"), (poly, "#ff00ff"), (offset(poly, RING_OUT), "#00ffff")):
            xs, ys = to_px(q)
            draw.polygon(list(zip(xs, ys)), outline=color)
        for i, (x, y) in enumerate(zip(*to_px(poly))):
            draw.ellipse((x - 4, y - 4, x + 4, y + 4), outline="#ff00ff")
            draw.text((x + 5, y - 5), str(i), fill="#ffff00")
        img.save(out / f"measure_{name}.png")
    (out / "eyes.json").write_text(json.dumps(result, indent=1))


if "measure" in steps:
    measure()


# ---------------------------------------------------------------- build

def crosses(p1, p2, q1, q2):
    d = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return d(p1, p2, q1) * d(p1, p2, q2) < 0 and d(q1, q2, p1) * d(q1, q2, p2) < 0


def tri_hits(tri, poly):
    if inside(poly, tri).any() or inside(tri, poly).any():
        return True
    return any(crosses(tri[i], tri[(i + 1) % 3], poly[j], poly[(j + 1) % len(poly)])
               for i in range(3) for j in range(len(poly)))


def area(p):
    return 0.5 * float((p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]).sum())


def eyeball(name, center, radius, textured=False, turn=0):
    """Ball whose origin is its centre.  Its iris looks along local -Y, turned by `turn` degrees towards +X."""
    alpha = math.asin(IRIS_RADIUS / radius)
    angles = [alpha] + [math.radians(a) for a in RINGS]
    verts = [(0, -radius, 0)]
    for phi in angles:
        for j in range(SEGMENTS):
            th = 2 * math.pi * j / SEGMENTS
            verts.append((radius * math.sin(phi) * math.cos(th), -radius * math.cos(phi), radius * math.sin(phi) * math.sin(th)))
    faces = [(0, 1 + (j + 1) % SEGMENTS, 1 + j) for j in range(SEGMENTS)]
    for k in range(len(angles) - 1):
        a, b = 1 + k * SEGMENTS, 1 + (k + 1) * SEGMENTS
        for j in range(SEGMENTS):
            n = (j + 1) % SEGMENTS
            faces += [(a + j, a + n, b + n), (a + j, b + n, b + j)]
    vv = np.array(verts)
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    verts = (vv @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])).tolist()      # the sphere stays put, only the iris moves
    faces = [f if np.cross(vv[f[1]] - vv[f[0]], vv[f[2]] - vv[f[0]]) @ vv[list(f)].mean(0) > 0 else f[::-1] for f in faces]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.polygons.foreach_set("use_smooth", [True] * len(faces))
    mat = bpy.data.materials.get("eye_tex" if textured else "eye") or bpy.data.materials.new("eye_tex" if textured else "eye")
    mat.use_nodes = True
    nt = mat.node_tree
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Roughness"].default_value = .85
    if textured:
        # comparison only: painted iris on an azimuthal map
        size, top = 256, angles[-1]
        if "eye_tex" not in bpy.data.images:
            yy, xx = (np.indices((size * 4, size * 4)) + .5) / (size * 4) - .5
            disc = (np.hypot(xx, yy) < alpha / top / 2).reshape(size, 4, size, 4).mean((1, 3))[:, :, None]
            px = np.concatenate([(np.array(BLACK) * disc + np.array(WHITE) * (1 - disc)) / 255, np.ones((size, size, 1))], 2)
            img = bpy.data.images.new("eye_tex", size, size)
            img.pixels.foreach_set(px.astype("f").ravel())
            img.pack()
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = img
            nt.links.new(tex.outputs[0], bs.inputs["Base Color"])
        layer = me.uv_layers.new()
        for loop in me.loops:
            x, y, z = vv[loop.vertex_index] / radius
            phi, th = math.acos(max(-1, min(1, -y))), math.atan2(z, x)
            layer.data[loop.index].uv = (.5 + phi / top / 2 * math.cos(th), .5 + phi / top / 2 * math.sin(th))
    else:
        col = me.color_attributes.new("Col", "BYTE_COLOR", "CORNER")
        for poly in me.polygons:
            c = BLACK if poly.index < SEGMENTS else WHITE
            for i in poly.loop_indices:
                col.data[i].color_srgb = (c[0] / 255, c[1] / 255, c[2] / 255, 1)
        if not bs.inputs["Base Color"].is_linked:
            node = nt.nodes.new("ShaderNodeVertexColor")
            node.layer_name = "Col"
            nt.links.new(node.outputs[0], bs.inputs["Base Color"])
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    obj.location = center
    obj.rotation_mode = "XYZ"
    bpy.context.collection.objects.link(obj)
    return obj


def build():
    eyes = json.loads((out / "eyes.json").read_text())
    bpy.ops.wm.open_mainfile(filepath=str(ab / "B.blend"))
    me = bpy.data.objects["B"].data
    v = np.empty(len(me.vertices) * 3, "f")
    me.vertices.foreach_get("co", v)
    v = v.reshape(-1, 3).astype(float)
    f = np.empty(len(me.loops), "i")
    me.loops.foreach_get("vertex_index", f)
    f = f.reshape(-1, 3)
    uv = np.empty(len(me.loops) * 2, "f")
    me.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 3, 2).astype(float)
    px_old = np.stack([uv[:, :, 0] * OLD, (1 - uv[:, :, 1]) * OLD], 2)      # texel coordinates, origin top left
    keep = np.ones(len(f), bool)
    verts = list(v)
    new = []                 # (vertex ids, texel coordinates, positions used for baking, eye, is wall)
    rig, y0 = {}, 8
    for name in "RL":
        e = {k: np.array(val) if isinstance(val, list) else val for k, val in eyes[name].items()}
        cen, poly, n = e["center"], e["poly"], len(e["poly"])
        ringpoly = offset(poly, RING_OUT)
        lo, hi = ringpoly.min(0) - 0.3, ringpoly.max(0) + 0.3
        tri2 = v[f][:, :, [0, 2]]
        cand = np.where(keep & (v[f][:, :, 1].mean(1) < -0.3) & (tri2.min(1) > lo).all(1) & (tri2.max(1) < hi).all(1))[0]
        gone = [i for i in cand if tri_hits(tri2[i], ringpoly)]
        keep[gone] = False
        directed = {(a, b) for t in f[gone] for a, b in zip(t, np.roll(t, -1))}
        nxt = {a: b for a, b in directed if (b, a) not in directed}
        loop = [next(iter(nxt))]
        while nxt[loop[-1]] != loop[0]:
            loop.append(nxt[loop[-1]])
        assert len(loop) == len(nxt), "the removed area must have one outline"
        outer = v[loop][:, [0, 2]]
        assert area(outer) > 0
        base = len(verts)
        ring_i, lid_i, rim_i = (base + k * n + np.arange(n) for k in range(3))
        verts += list(e["ring"]) + list(e["lid"]) + [None] * n
        # between the outline of the removed area and the outer ring: constrained Delaunay, front projection
        # The area is a height field y(x, z).  Vertices are added on the original surface where the
        # triangulation is farthest from it, until the depth error is below DEPTH_TOLERANCE.
        m = len(loop)
        edges = [(i, (i + 1) % m) for i in range(m)] + [(m + i, m + (i + 1) % n) for i in range(n)]
        gx, gz = np.meshgrid(np.arange(outer[:, 0].min(), outer[:, 0].max(), GRID), np.arange(outer[:, 1].min(), outer[:, 1].max(), GRID))
        grid = np.c_[gx.ravel(), gz.ravel()]
        grid = grid[inside(outer, grid) & ~inside(ringpoly, grid)]
        truth = np.array([front_hit(*g) for g in grid])
        truth = cen + unit(truth - cen) * np.maximum(np.linalg.norm(truth - cen, axis=1), e["radius"] + LIFT)[:, None]
        pts, depth, extra = np.r_[outer, ringpoly], np.r_[v[loop][:, 1], e["ring"][:, 1]], []
        # no new vertex close to the two outlines: it would make a thin, steep triangle that shades as a dark line
        a, b = pts, np.r_[np.roll(outer, -1, 0), np.roll(ringpoly, -1, 0)]
        t = np.clip(((grid[:, None] - a) * (b - a)).sum(2) / ((b - a) ** 2).sum(1), 0, 1)
        free = np.linalg.norm(grid[:, None] - a - t[:, :, None] * (b - a), axis=2).min(1) > SPACING
        while True:
            cdt = delaunay_2d_cdt([Vector(p) for p in pts], edges, [], 1, 1e-9)
            assert len(cdt[0]) == len(pts), "outlines intersect in the front projection"
            back = [o[0] for o in cdt[3]]
            tris = np.array([[back[i] for i in t] for t in cdt[2]])
            c = pts[tris].mean(1)
            tris = tris[inside(outer, c) & ~inside(ringpoly, c)]
            tris = np.where((np.array([area(pts[t]) for t in tris]) > 0)[:, None], tris, tris[:, ::-1])
            error = np.zeros(len(grid))
            for t in tris:
                w = weights(np.c_[grid, np.zeros(len(grid))], np.c_[pts[t], np.zeros(3)][None])
                hit = w.min(1) >= 0
                error[hit] = np.abs(w[hit] @ depth[t] - truth[hit, 1])
            error[~free | (np.linalg.norm(grid[:, None] - pts[None], axis=2).min(1) < SPACING)] = 0
            worst = int(error.argmax())
            if error[worst] < DEPTH_TOLERANCE or len(extra) >= MAX_EXTRA:
                break
            extra.append(truth[worst])
            pts, depth = np.r_[pts, grid[worst:worst + 1]], np.r_[depth, truth[worst, 1]]
        assert abs(sum(area(pts[t]) for t in tris) - area(outer) + area(ringpoly)) < 1e-7
        ids = np.array(loop + list(ring_i) + list(len(verts) + np.arange(len(extra))))
        verts += extra
        faces = [ids[t] for t in tris]
        for i in range(n):
            j = (i + 1) % n
            faces += [(ring_i[i], ring_i[j], lid_i[j]), (ring_i[i], lid_i[j], lid_i[i])]
        # texel layout: the front view itself
        used = np.array([verts[i] for i in np.unique(np.concatenate(faces))])
        a, b = used[:, 0], used[:, 2]
        scale = min(DENSITY, (TEX - OLD - 32) / (a.max() - a.min()))
        place = lambda p: np.stack([OLD + 16 + (p[:, 0] - a.min()) * scale, y0 + (b.max() - p[:, 2]) * scale], -1)
        for t in faces:
            p = np.array([verts[i] for i in t])
            new.append((list(t), place(p), p, name, False))
        y0 += int((b.max() - b.min()) * scale) + 24
        # ball: as large as the fit unless the rebuilt surface comes closer
        skin = BVHTree.FromPolygons([(0, 0, 0) if p is None else list(p) for p in verts],
                                    f[keep].tolist() + [list(map(int, t)) for t, *_ in new], all_triangles=True)
        clearance = skin.find_nearest(cen.tolist())[3]
        r_eye = min(e["radius"], clearance - 0.0005)
        rim = cen + unit(e["edge"] - cen) * r_eye * 0.93
        for i in range(n):
            verts[rim_i[i]] = rim[i]
        # eyelid wall down into the ball; coloured like the lid edge next to it
        cw, ch = (TEX - OLD - 32) // n, 12
        for i in range(n):
            j = (i + 1) % n
            x = OLD + 16 + np.array([i, i + 1]) * cw
            quad = [(lid_i[i], x[0], y0, i), (lid_i[j], x[1], y0, j), (rim_i[j], x[1], y0 + ch, j), (rim_i[i], x[0], y0 + ch, i)]
            for tri in ((0, 1, 2), (0, 2, 3)):
                q = [quad[k] for k in tri]
                new.append(([c[0] for c in q], np.array([c[1:3] for c in q], float),
                            np.array([e["paint"][c[3]] for c in q]), name, True))
        y0 += ch + 24
        rig[name] = dict(center=cen.tolist(), fit_radius=float(e["radius"]), clearance=float(clearance), radius=float(r_eye),
                         removed_faces=len(gone), outline_vertices=m, added_vertices=len(extra),
                         depth_error=float(error.max()), painted_yaw=float(e["painted_yaw"]))
        print(name, rig[name])
    assert y0 < TEX

    # bake the new faces from the original
    colors = np.full((TEX, TEX, 3), 128, np.uint8)
    colors[:OLD, :OLD] = np.asarray(Image.open(ab / "B.jpg").convert("RGB"))
    valid = np.zeros((TEX, TEX), bool)
    covered = np.zeros((TEX, TEX), bool)
    for ids, px, pos, name, wall in new:
        t = px - .5
        lo = np.maximum(0, np.ceil(t.min(0)).astype(int))
        hi = np.minimum(TEX, np.floor(t.max(0)).astype(int) + 1)
        y, x = np.mgrid[lo[1]:hi[1], lo[0]:hi[0]]
        if not x.size:
            continue
        w = weights(np.stack([x.ravel(), y.ravel(), np.zeros(x.size)], 1), np.pad(t, ((0, 0), (0, 1)))[None])
        ok = w.min(1) >= -1e-9
        if not ok.any():
            continue
        idx = y.ravel()[ok], x.ravel()[ok]
        hit = w[ok] @ pos
        rgb, seen = front_color(hit)
        poly = np.array(eyes[name]["poly"])
        c = rgb.astype(int)
        # never copy the painted eyeball: no white, and nothing from inside the opening
        bad = ~seen | inside(poly, hit[:, [0, 2]]) | ((c.min(1) > 140) & (np.ptp(c, axis=1) < 40) & inside(offset(poly, 0.01), hit[:, [0, 2]]))
        colors[idx] = rgb
        covered[idx] = True
        valid[idx] = ~bad
    dist, near = ndimage.distance_transform_edt(~valid, return_indices=True)
    fill = (covered | (dist <= 8)) & ~valid
    fill[:OLD, :OLD] = False
    colors[fill] = colors[tuple(near)][fill]
    print("new texels", int(covered.sum()), "replaced eye-coloured texels", int((covered & ~valid).sum()))
    Image.fromarray(colors).save(out / "B_eyes.jpg", quality=92, subsampling=0)

    # assemble
    faces = np.array(f[keep].tolist() + [t for t, *_ in new])
    px = np.concatenate([px_old[keep], np.array([p for _, p, *_ in new])])
    ids, inv = np.unique(faces, return_inverse=True)
    faces = inv.reshape(-1, 3)
    points = np.array([verts[i] for i in ids])
    wall = np.r_[np.zeros(keep.sum(), bool), [w for *_, w in new]]
    directed = {}
    for t in faces:
        for a, b in zip(t, np.roll(t, -1)):
            assert (a, b) not in directed, "inconsistent winding"
            directed[(a, b)] = 1
    open_edges = sum((b, a) not in directed for a, b in directed)
    print("vertices", len(points), "triangles", len(faces), "open edges", open_edges, "(expected", 2 * len(eyes["R"]["poly"]), ")")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    me = bpy.data.meshes.new("head")
    me.from_pydata(points.tolist(), [], faces.tolist())
    me.uv_layers.new().data.foreach_set("uv", np.stack([px[:, :, 0] / TEX, 1 - px[:, :, 1] / TEX], 2).astype("f").ravel())
    mat = bpy.data.materials.new("head")
    mat.use_nodes = True
    nt = mat.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(out / "B_eyes.jpg"))
    tex.image.pack()
    nt.nodes["Principled BSDF"].inputs["Roughness"].default_value = .85
    nt.links.new(tex.outputs[0], nt.nodes["Principled BSDF"].inputs["Base Color"])
    me.materials.append(mat)
    att = me.attributes.new("eyelid_wall", "BOOLEAN", "FACE")
    att.data.foreach_set("value", wall.tolist())
    head = bpy.data.objects.new("head", me)
    bpy.context.collection.objects.link(head)
    rootobj = bpy.data.objects.new("head_root", None)
    bpy.context.collection.objects.link(rootobj)
    head.parent = rootobj
    for name in "LR":
        eyeball("eye_" + name, rig[name]["center"], rig[name]["radius"]).parent = rootobj
    (out / "rig.json").write_text(json.dumps(rig, indent=1))
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "B_eyes.blend"))
    bpy.ops.export_scene.gltf(filepath=str(out / "B_eyes.glb"), export_image_format="AUTO", export_vertex_color="MATERIAL")
    print("GLB bytes", (out / "B_eyes.glb").stat().st_size)


if "build" in steps:
    build()


# ---------------------------------------------------------------- pose and render

CAMERA = Vector((0, -6, -0.07))       # viewer for the gaze tests, at eye height
EYES = Vector((0.02, -0.5, -0.07))    # between the eyes, head space


def load(path=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path or out / "B_eyes.glb"))
    for o in bpy.data.objects:
        o.rotation_mode = "XYZ"
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.cycles.max_bounces = 0
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "Standard"
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.color = (.68, .68, .68)
    bpy.ops.object.light_add(type="SUN", rotation=(.8, 0, -.48))
    bpy.context.object.data.energy = 1.8
    bpy.context.object.data.use_shadow = False
    bpy.ops.object.camera_add()
    scene.camera = bpy.context.object
    scene.render.resolution_percentage = 100
    return scene


def gaze_angles(eye, target):
    """Yaw (towards the character's left) and pitch (up) that turn one eye to a world-space point."""
    parent = eye.parent.matrix_world
    d = parent.to_3x3().inverted() @ (Vector(target) - parent @ eye.location)
    yaw, pitch = math.degrees(math.atan2(d.x, -d.y)), math.degrees(math.asin(d.z / d.length))
    return max(-YAW_LIMIT, min(YAW_LIMIT, yaw)), max(-PITCH_LIMIT, min(PITCH_LIMIT, pitch))


def pose(head_yaw=0, target=None, angles=None):
    """Turn the head, then either aim both eyes at a point or set (yaw, pitch) per eye."""
    rootobj = bpy.data.objects["head_root"]
    rootobj.rotation_euler = (0, 0, math.radians(head_yaw))
    bpy.context.view_layer.update()
    result = {}
    for name in ("eye_L", "eye_R"):
        eye = bpy.data.objects[name]
        yaw, pitch = gaze_angles(eye, target) if target is not None else (angles or {}).get(name, (0, 0))
        eye.rotation_euler = (math.radians(-pitch), 0, math.radians(yaw))
        result[name] = (round(yaw, 2), round(pitch, 2))
    bpy.context.view_layer.update()
    return result


def shoot(path, location, aim, size, ortho=None, lens=None):
    scene = bpy.context.scene
    cam = scene.camera
    cam.location = location
    cam.rotation_euler = (Vector(aim) - Vector(location)).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "ORTHO" if ortho else "PERSP"
    if ortho:
        cam.data.ortho_scale = ortho
    else:
        cam.data.lens = lens
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def label(im, text):
    ImageDraw.Draw(im).text((8, 6), text, fill="white", stroke_width=2, stroke_fill="black", font_size=16)
    return im


ORTHO = dict(front=0, left45=-45, right45=45, eyes=0, eyesL=-45, eyesR=45)   # same framing as compare_heads.py


def ortho_views(prefix):
    for key, angle in ORTHO.items():
        s, c = math.sin(math.radians(angle)), math.cos(math.radians(angle))
        detail = key.startswith("eyes")
        aim = Vector((0, -.53, -.05) if detail else (0, 0, 0))
        shoot(out / f"{prefix}_{key}.png", aim + Vector((s, -c, 0)) * 3, aim, (960, 360) if detail else (640, 640), ortho=.8 if detail else 2.08)


def gaze_views(prefix, text, head_yaw=0, target=None, angles=None):
    used = pose(head_yaw, target, angles)
    aim = bpy.data.objects["head_root"].matrix_world @ EYES
    shoot(out / f"{prefix}_head.png", CAMERA, (0, 0, 0), (480, 480), lens=95)
    shoot(out / f"{prefix}_eyes.png", CAMERA, aim, (960, 360), lens=250)
    tile = Image.new("RGB", (480, 660))
    tile.paste(Image.open(out / f"{prefix}_head.png"))
    tile.paste(Image.open(out / f"{prefix}_eyes.png").resize((480, 180)), (0, 480))
    note = "  ".join(f"{k[-1]} {a[0]:+.0f}/{a[1]:+.0f}" for k, a in used.items())
    ImageDraw.Draw(tile).text((8, 458), note, fill="white", stroke_width=2, stroke_fill="black", font_size=14)
    return label(tile, text)


def sheet(path, tiles, columns):
    w, h = tiles[0].size
    im = Image.new("RGB", (w * columns, h * -(-len(tiles) // columns)), "#19263a")
    for i, t in enumerate(tiles):
        im.paste(t, (i % columns * w, i // columns * h))
    im.save(path)


def render():
    rig = json.loads((out / "rig.json").read_text())
    painted = {"eye_" + k: (rig[k]["painted_yaw"], 0) for k in "LR"}
    load()
    pose()
    ortho_views("after")
    pose(angles=painted)
    ortho_views("painted")
    # before / after: the original, B as delivered (renders made by compare_heads.py), B with eyeballs
    rows = [("Source", ab / "Source_{}_material.png", "original"), ("B", ab / "B_{}_material.png", "before: B"),
            ("after", out / "after_{}.png", "after: eyes straight ahead"),
            ("painted", out / "painted_{}.png", "after: eyes turned to the painted direction")]
    for name, keys, size in (("compare_views.png", ("front", "left45", "right45"), (480, 480)),
                             ("compare_eyes.png", ("eyesL", "eyes", "eyesR"), (640, 240))):
        sheet(out / name, [label(Image.open(str(p).format(k)).convert("RGB").resize(size), f"{t} / {k}")
                           for _, p, t in rows for k in keys], 3)
    # gaze directions; left and right are as seen on screen
    x, z = 6 * math.tan(math.radians(25)), 6 * math.tan(math.radians(18))
    shots = [("front", 0, CAMERA), ("look left", 0, CAMERA + Vector((-x, 0, 0))), ("look right", 0, CAMERA + Vector((x, 0, 0))),
             ("look up", 0, CAMERA + Vector((0, 0, z))), ("look down", 0, CAMERA + Vector((0, 0, -z))),
             ("head turned, eyes on camera", 30, CAMERA), ("head turned, eyes on camera", -30, CAMERA),
             ("head turned, eyes straight", 30, None)]
    sheet(out / "gaze_sheet.png", [gaze_views(f"gaze{i}", t, yaw, target) for i, (t, yaw, target) in enumerate(shots)], 4)
    # rotation limits: the corners are where gaps or poke-through would show first
    tiles = []
    for i, (yaw, pitch) in enumerate([(-YAW_TEST, PITCH_TEST), (0, PITCH_TEST), (YAW_TEST, PITCH_TEST), (-YAW_TEST, 0),
                                      (YAW_TEST, 0), (-YAW_TEST, -PITCH_TEST), (0, -PITCH_TEST), (YAW_TEST, -PITCH_TEST)]):
        pose(angles={"eye_L": (yaw, pitch), "eye_R": (yaw, pitch)})
        for view, angle in (("front", 0), ("side", 50 if yaw <= 0 else -50)):
            s, c = math.sin(math.radians(angle)), math.cos(math.radians(angle))
            shoot(out / f"limit{i}_{view}.png", EYES + Vector((s, -c, .25 if pitch < 0 else -.15)) * 3, EYES, (960, 360), ortho=.8)
            tiles.append(label(Image.open(out / f"limit{i}_{view}.png").resize((640, 240)), f"yaw {yaw:+d} pitch {pitch:+d} / {view}"))
    sheet(out / "limits_sheet.png", tiles, 4)
    # iris by coloured faces (in the GLB) or by a painted texture (comparison only)
    tiles = []
    for method in ("faces", "texture"):
        if method == "texture":
            for name in ("eye_L", "eye_R"):
                old = bpy.data.objects[name]
                old.name = name + "_faces"
                old.hide_render = True
                eye = eyeball(name, old.location, rig[name[-1]]["radius"], textured=True)
                eye.parent = old.parent
        for text, target in (("front", CAMERA), ("left", CAMERA + Vector((-x, 0, 0))), ("up right", CAMERA + Vector((x, 0, z)))):
            pose(target=target)
            shoot(out / f"iris_{method}_{text[:2]}.png", CAMERA, EYES, (960, 360), lens=250)
            tiles.append(label(Image.open(out / f"iris_{method}_{text[:2]}.png"), f"iris by {method} / {text}"))
    sheet(out / "iris_methods.png", tiles, 3)


if "render" in steps:
    render()


# ---------------------------------------------------------------- verify

def verify():
    import hashlib
    rig = json.loads((out / "rig.json").read_text())
    eyes = json.loads((out / "eyes.json").read_text())
    for path in sorted((root / "assets/raw").glob("*.glb")) + [ab / "B.blend", ab / "B.glb", ab / "B.jpg"]:
        print("unchanged input?", path.name, path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())
    # geometry of the saved .blend
    bpy.ops.wm.open_mainfile(filepath=str(out / "B_eyes.blend"))
    me = bpy.data.objects["head"].data
    co = np.array([v.co[:] for v in me.vertices])
    tris = np.array([list(p.vertices) for p in me.polygons])
    wall = np.array([a.value for a in me.attributes["eyelid_wall"].data])
    skin = BVHTree.FromPolygons(co.tolist(), tris[~wall].tolist(), all_triangles=True)
    report = {"head_triangles": len(tris), "head_vertices": len(co)}
    for name in "LR":
        eye = bpy.data.objects["eye_" + name]
        cen, r = np.array(eye.location), rig[name]["radius"]
        ball = np.array([v.co[:] for v in eye.data.vertices])
        faces = np.array([list(p.vertices) for p in eye.data.polygons])
        normal = unit(np.cross(ball[faces[:, 1]] - ball[faces[:, 0]], ball[faces[:, 2]] - ball[faces[:, 0]]))
        inner = float(np.abs((normal * ball[faces[:, 0]]).sum(1)).min())      # the flat faces lie this far from the centre
        lid = np.array(eyes[name]["lid"])
        rim = co[np.unique(tris[wall])]
        rim = rim[(np.linalg.norm(rim - cen, axis=1) < r) & (np.abs(rim[:, 0] - cen[0]) < 0.2)]
        open_angle = np.degrees(np.arccos(np.clip(unit(lid - cen) @ [0, -1, 0], -1, 1))).max()
        swing = math.degrees(math.acos(math.cos(math.radians(YAW_TEST)) * math.cos(math.radians(PITCH_TEST))))
        report[name] = dict(
            origin_is_centre=float(np.abs(np.linalg.norm(ball, axis=1) - r).max()), radius=r, ball_triangles=len(faces),
            skin_clearance=float(skin.find_nearest(cen.tolist())[3] - r),      # > 0: the ball cannot poke through at any rotation
            rim_below_ball=float(inner - np.linalg.norm(rim - cen, axis=1).max()),   # > 0: the wall always ends inside the ball
            rim_vertices=len(rim), opening_half_angle=float(open_angle), largest_swing=swing,
            ball_covers_to=RINGS[-1], back_never_seen=bool(open_angle + swing < RINGS[-1]))
    # the GLB as a viewer will read it
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(out / "B_eyes.glb"))
    objs = bpy.data.objects
    for o in objs:
        o.rotation_mode = "XYZ"
    bpy.context.view_layer.update()
    report["glb"] = dict(bytes=(out / "B_eyes.glb").stat().st_size,
                         nodes={o.name: (o.parent.name if o.parent else None) for o in objs},
                         triangles={o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs if o.type == "MESH"},
                         materials=sorted(m.name for m in bpy.data.materials),
                         images={i.name: list(i.size) for i in bpy.data.images if i.size[0]},
                         eye_colour_attribute=[a.name for a in objs["eye_L"].data.color_attributes])
    for name in "LR":
        eye = objs["eye_" + name]
        report["glb"]["origin_error_" + name] = float((eye.matrix_world.translation - Vector(rig[name]["center"])).length)
    before = objs["eye_R"].matrix_world.copy()
    objs["eye_L"].rotation_euler = (math.radians(-10), 0, math.radians(20))
    bpy.context.view_layer.update()
    axis = objs["eye_L"].matrix_world.to_3x3() @ Vector((0, -1, 0))
    report["glb"]["eye_L_alone_yaw_pitch"] = [math.degrees(math.atan2(axis.x, -axis.y)), math.degrees(math.asin(axis.z))]
    report["glb"]["eye_R_unmoved"] = bool(before == objs["eye_R"].matrix_world)
    report["glb"]["eye_L_stays_in_place"] = float((objs["eye_L"].matrix_world.translation - Vector(rig["L"]["center"])).length)
    (out / "verify.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if "verify" in steps:
    verify()


# ---------------------------------------------------------------- video

def video():
    scene = load()
    fps, frames = 30, 300
    ease = lambda t: .5 - .5 * math.cos(math.pi * max(0, min(1, t)))
    x, z = 6 * math.tan(math.radians(25)), 6 * math.tan(math.radians(15))
    stops = [(0, 0, 0, 0), (1, 0, 0, 0), (2, -x, 0, 0), (3.5, x, 0, 0), (4.5, 0, 0, 0), (5.25, 0, z, 0), (6.25, 0, -z, 0), (7, 0, 0, 0),
             (8, 0, 0, 30), (9.5, 0, 0, -30), (10, 0, 0, 0)]       # seconds, target x, target z, head yaw
    for frame in range(frames):
        t = frame / fps
        i = max(k for k, s in enumerate(stops) if s[0] <= t)
        a, b = stops[i], stops[min(i + 1, len(stops) - 1)]
        w = ease((t - a[0]) / (b[0] - a[0])) if b[0] > a[0] else 0
        tx, tz, yaw = (a[k] + (b[k] - a[k]) * w for k in (1, 2, 3))
        pose(yaw, CAMERA + Vector((tx, 0, tz)))
        for o in (bpy.data.objects["head_root"], bpy.data.objects["eye_L"], bpy.data.objects["eye_R"]):
            o.keyframe_insert("rotation_euler", frame=frame + 1)
    cam = scene.camera
    cam.location, cam.data.lens = CAMERA, 95
    cam.rotation_euler = (Vector((0, 0, 0)) - CAMERA).to_track_quat("-Z", "Y").to_euler()
    scene.frame_start, scene.frame_end, scene.render.fps = 1, frames, fps
    scene.render.resolution_x = scene.render.resolution_y = 720
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.filepath = str(out / "gaze.mp4")
    bpy.ops.render.render(animation=True)


if "video" in steps:
    video()
