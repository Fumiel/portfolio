"""Read-only structural analysis of one mesh object (numpy based, works on ~2M triangles).

CFG = {"object": "head_high", "self_intersect": false, "facet_angle_deg": 2.0}
RESULT is a JSON-serialisable dict. Nothing in the scene is modified.

Run through run_in_blender.ps1, or headless after setup_scenes.py.
"""
import json
import math
import sys
import time

import bpy
import numpy as np


def get_cfg():
    cfg = globals().get("CFG")
    if cfg is None and "--" in sys.argv:
        cfg = json.loads(sys.argv[sys.argv.index("--") + 1])
    return cfg or {}


def components(n, a, b):
    """Connected component labels for n nodes with undirected edges (a[i], b[i])."""
    lab = np.arange(n, dtype=np.int64)
    while True:
        m = np.minimum(lab[a], lab[b])
        new = lab.copy()
        np.minimum.at(new, a, m)
        np.minimum.at(new, b, m)
        # pointer jumping
        while True:
            nn = new[new]
            if np.array_equal(nn, new):
                break
            new = nn
        if np.array_equal(new, lab):
            return lab
        lab = new


def hist(values, bins):
    h, _ = np.histogram(values, bins=bins)
    return {"%g-%g" % (bins[i], bins[i + 1]): int(h[i]) for i in range(len(h))}


cfg = get_cfg()
ob = bpy.data.objects[cfg["object"]]
me = ob.data
T0 = time.time()
R = {"object": ob.name}

# ---- object / scene level -------------------------------------------------
sc = ob.users_scene[0] if ob.users_scene else bpy.context.scene
R["scene"] = sc.name
R["unit_system"] = sc.unit_settings.system
R["unit_scale_length"] = sc.unit_settings.scale_length
R["parent"] = ob.parent.name if ob.parent else None
R["children"] = [c.name for c in ob.children]
R["location"] = [round(v, 6) for v in ob.location]
R["rotation_euler_deg"] = [round(math.degrees(v), 4) for v in ob.rotation_euler]
R["scale"] = [round(v, 6) for v in ob.scale]
R["modifiers"] = [m.type for m in ob.modifiers]
R["shape_keys"] = len(me.shape_keys.key_blocks) if me.shape_keys else 0
R["vertex_groups"] = len(ob.vertex_groups)

# ---- mesh data ------------------------------------------------------------
nv, ne, npoly, nl = len(me.vertices), len(me.edges), len(me.polygons), len(me.loops)
R["counts_as_imported"] = {"vertices": nv, "edges": ne, "polygons": npoly, "loops": nl}
co = np.empty(nv * 3, dtype=np.float32)
me.vertices.foreach_get("co", co)
co = co.reshape(-1, 3).astype(np.float64)
ls = np.empty(npoly, dtype=np.int32)
me.polygons.foreach_get("loop_total", ls)
R["polygon_sizes"] = {str(int(k)): int(v) for k, v in zip(*np.unique(ls, return_counts=True))}
if not np.all(ls == 3):
    raise RuntimeError("mesh is not all triangles; this script expects triangles")
lv = np.empty(nl, dtype=np.int32)
me.loops.foreach_get("vertex_index", lv)
tri = lv.reshape(-1, 3).astype(np.int64)
R["triangles"] = int(len(tri))

mn, mx = co.min(0), co.max(0)
R["bbox_min_blender_xyz"] = [round(float(v), 5) for v in mn]
R["bbox_max_blender_xyz"] = [round(float(v), 5) for v in mx]
R["dimensions"] = [round(float(v), 5) for v in (mx - mn)]
R["bbox_center"] = [round(float(v), 5) for v in (mx + mn) / 2]

smooth = np.empty(npoly, dtype=bool)
me.polygons.foreach_get("use_smooth", smooth)
R["smooth_polygons"] = int(smooth.sum())
R["flat_polygons"] = int((~smooth).sum())
R["has_custom_normals"] = bool(me.has_custom_normals)
R["uv_layers"] = [u.name for u in me.uv_layers]
R["color_attributes"] = [(a.name, a.domain, a.data_type) for a in me.color_attributes]
R["attributes"] = [(a.name, a.domain, a.data_type) for a in me.attributes]

mats = []
for slot in ob.material_slots:
    m = slot.material
    if m is None:
        mats.append(None)
        continue
    nodes = []
    links = []
    if m.use_nodes:
        for n in m.node_tree.nodes:
            d = {"type": n.bl_idname, "name": n.name}
            if n.bl_idname == "ShaderNodeTexImage" and n.image:
                d["image"] = n.image.name
                d["size"] = list(n.image.size)
                d["colorspace"] = n.image.colorspace_settings.name
            if n.bl_idname == "ShaderNodeBsdfPrincipled":
                d["base_color"] = [round(v, 4) for v in n.inputs["Base Color"].default_value]
                d["metallic"] = n.inputs["Metallic"].default_value
                d["roughness"] = n.inputs["Roughness"].default_value
            nodes.append(d)
        for l in m.node_tree.links:
            links.append("%s.%s -> %s.%s" % (l.from_node.name, l.from_socket.name, l.to_node.name, l.to_socket.name))
    mats.append({"name": m.name, "backface_culling": m.use_backface_culling,
                 "blend_method": getattr(m, "blend_method", None), "nodes": nodes, "links": links})
R["materials"] = mats

# ---- weld identical positions (glTF splits vertices at UV / normal seams) --
_, inv = np.unique(co, axis=0, return_inverse=True)
inv = inv.reshape(-1)
nw = int(inv.max()) + 1
R["unique_positions"] = nw
wt = inv[tri]
wco = np.zeros((nw, 3))
wco[inv] = co

# degenerate / duplicate
p0, p1, p2 = wco[wt[:, 0]], wco[wt[:, 1]], wco[wt[:, 2]]
fn = np.cross(p1 - p0, p2 - p0)
area = np.linalg.norm(fn, axis=1) / 2
R["surface_area"] = float(area.sum())
collapsed = (wt[:, 0] == wt[:, 1]) | (wt[:, 1] == wt[:, 2]) | (wt[:, 0] == wt[:, 2])
R["triangles_with_repeated_vertex"] = int(collapsed.sum())
R["triangles_area_below_1e-12"] = int((area < 1e-12).sum())
st = np.sort(wt, axis=1)
R["duplicate_triangles"] = int(len(st) - len(np.unique(st, axis=0)))
R["triangle_area"] = {"min": float(area.min()), "median": float(np.median(area)), "max": float(area.max())}
el = np.concatenate([np.linalg.norm(p1 - p0, axis=1), np.linalg.norm(p2 - p1, axis=1), np.linalg.norm(p0 - p2, axis=1)])
R["edge_length"] = {"min": float(el.min()), "median": float(np.median(el)), "max": float(el.max())}
R["signed_volume"] = float(np.einsum("ij,ij->i", p0, np.cross(p1, p2)).sum() / 6.0)

# ---- edges on welded topology ---------------------------------------------
keep = ~collapsed
wt_k = wt[keep]
nt = len(wt_k)
de_a = np.concatenate([wt_k[:, 0], wt_k[:, 1], wt_k[:, 2]])
de_b = np.concatenate([wt_k[:, 1], wt_k[:, 2], wt_k[:, 0]])
de_f = np.concatenate([np.arange(nt)] * 3)
lo, hi = np.minimum(de_a, de_b), np.maximum(de_a, de_b)
key = lo * nw + hi
order = np.argsort(key, kind="stable")
ks = key[order]
uniq, start, cnt = np.unique(ks, return_index=True, return_counts=True)
R["welded_edges"] = int(len(uniq))
R["boundary_edges"] = int((cnt == 1).sum())
R["manifold_edges"] = int((cnt == 2).sum())
R["nonmanifold_edges_3plus_faces"] = int((cnt > 2).sum())
R["euler_characteristic_V-E+F"] = int(nw - len(uniq) + nt)

# winding consistency + dihedral on 2-face edges
m2 = cnt == 2
i0 = order[start[m2]]
i1 = order[start[m2] + 1]
same_dir = de_a[i0] == de_a[i1]
R["edges_with_inconsistent_winding"] = int(same_dir.sum())
fnu = fn[keep] / np.maximum(np.linalg.norm(fn[keep], axis=1), 1e-30)[:, None]
f0, f1 = de_f[i0], de_f[i1]
cosd = np.clip(np.einsum("ij,ij->i", fnu[f0], fnu[f1]), -1, 1)
dih = np.degrees(np.arccos(cosd))
bins = [0, 0.5, 2, 5, 15, 30, 60, 90, 150, 180.0001]
R["dihedral_angle_deg_histogram"] = hist(dih, bins)
R["dihedral_over_150deg_(folded)"] = int((dih > 150).sum())

# boundary loops location
if R["boundary_edges"]:
    bidx = order[start[cnt == 1]]
    bco = (wco[de_a[bidx]] + wco[de_b[bidx]]) / 2
    ba, bb = de_a[bidx], de_b[bidx]
    blab = components(nw, ba, bb)
    used = np.unique(np.concatenate([ba, bb]))
    loops_ids, loop_counts = np.unique(blab[ba], return_counts=True)
    bl = []
    for lid, c in sorted(zip(loops_ids, loop_counts), key=lambda x: -x[1])[:30]:
        sel = blab[ba] == lid
        pts = bco[sel]
        bl.append({"edges": int(c), "center": [round(float(v), 4) for v in pts.mean(0)],
                   "extent": [round(float(v), 4) for v in (pts.max(0) - pts.min(0))]})
    R["boundary_loops"] = {"count": int(len(loops_ids)), "largest": bl}

# ---- connected components (by shared welded vertices) ----------------------
lab = components(nw, lo, hi)
tl = lab[wt_k[:, 0]]
cids, ccnt = np.unique(tl, return_counts=True)
R["connected_components"] = int(len(cids))
area_k = area[keep]
comp = []
for cid, c in sorted(zip(cids, ccnt), key=lambda x: -x[1])[:40]:
    sel = tl == cid
    vs = np.unique(wt_k[sel])
    pts = wco[vs]
    a, b, c3 = wco[wt_k[sel][:, 0]], wco[wt_k[sel][:, 1]], wco[wt_k[sel][:, 2]]
    comp.append({"triangles": int(c), "vertices": int(len(vs)),
                 "bbox_min": [round(float(v), 4) for v in pts.min(0)],
                 "bbox_max": [round(float(v), 4) for v in pts.max(0)],
                 "area": float(area_k[sel].sum()),
                 "signed_volume": float(np.einsum("ij,ij->i", a, np.cross(b, c3)).sum() / 6.0)})
R["components_largest"] = comp
R["component_triangle_count_histogram"] = hist(ccnt, [1, 2, 10, 100, 1000, 10000, 100000, 10 ** 8])

# ---- planar facets: faces joined across edges flatter than facet_angle -----
ang = float(cfg.get("facet_angle_deg", 2.0))
flat_e = dih < ang
flab = components(nt, f0[flat_e], f1[flat_e])
fids, finv = np.unique(flab, return_inverse=True)
farea = np.bincount(finv, weights=area_k)
fcount = np.bincount(finv)
srt = np.sort(farea)[::-1]
cum = np.cumsum(srt) / srt.sum()
R["planar_facets"] = {
    "angle_threshold_deg": ang,
    "facet_count": int(len(fids)),
    "facets_covering_50pct_area": int(np.searchsorted(cum, 0.5) + 1),
    "facets_covering_80pct_area": int(np.searchsorted(cum, 0.8) + 1),
    "facets_covering_90pct_area": int(np.searchsorted(cum, 0.9) + 1),
    "facets_covering_95pct_area": int(np.searchsorted(cum, 0.95) + 1),
    "largest_facet_triangles": int(fcount.max()),
    "single_triangle_facets": int((fcount == 1).sum()),
    "area_fraction_in_single_triangle_facets": float(farea[fcount == 1].sum() / farea.sum()),
}

# ---- stored (shading) normals versus geometric face normals ----------------
try:
    cn = np.empty(nl * 3, dtype=np.float32)
    me.corner_normals.foreach_get("vector", cn)
    cn = cn.reshape(-1, 3).astype(np.float64)
    fnu_all = fn / np.maximum(np.linalg.norm(fn, axis=1), 1e-30)[:, None]
    dev = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", cn, np.repeat(fnu_all, 3, axis=0)), -1, 1)))
    dev = dev[np.repeat(~collapsed & (area > 1e-12), 3)]
    R["corner_normal_vs_face_normal_deg"] = {
        "median": float(np.median(dev)), "p90": float(np.percentile(dev, 90)),
        "p99": float(np.percentile(dev, 99)), "max": float(dev.max()),
        "corners_over_90deg": int((dev > 90).sum()),
    }
except Exception as e:  # pragma: no cover
    R["corner_normal_vs_face_normal_deg"] = "error: %r" % (e,)

# ---- optional self intersection test ---------------------------------------
if cfg.get("self_intersect"):
    from mathutils.bvhtree import BVHTree
    t = time.time()
    # Work in Z slabs so that the Python pair lists stay small on multi-million meshes.
    nslab = max(1, int(cfg.get("self_intersect_slabs", max(1, nt // 60000))))
    tz = wco[wt_k][:, :, 2]
    tzmin, tzmax = tz.min(1), tz.max(1)
    edges_z = np.linspace(tzmin.min(), tzmax.max() + 1e-9, nslab + 1)
    found = []
    for si in range(nslab):
        z0, z1 = edges_z[si], edges_z[si + 1]
        idx = np.nonzero((tzmax >= z0) & (tzmin < z1))[0]
        if len(idx) < 2:
            continue
        sub = wt_k[idx]
        uv, sub_local = np.unique(sub, return_inverse=True)
        tree = BVHTree.FromPolygons(wco[uv].tolist(), sub_local.reshape(-1, 3).tolist(), epsilon=0.0)
        pr = np.array(tree.overlap(tree), dtype=np.int64).reshape(-1, 2)
        del tree
        pr = idx[pr[pr[:, 0] < pr[:, 1]]]
        # drop pairs that share a vertex (neighbours always "overlap")
        a, b = wt_k[pr[:, 0]], wt_k[pr[:, 1]]
        share = (a[:, :, None] == b[:, None, :]).any(axis=(1, 2))
        found.append(pr[~share])
    pr = np.unique(np.concatenate(found), axis=0) if found else np.zeros((0, 2), dtype=np.int64)
    cent = (wco[wt_k[pr[:, 0]]].mean(1)) if len(pr) else np.zeros((0, 3))
    R["self_intersection"] = {
        "intersecting_triangle_pairs_not_sharing_vertices": int(len(pr)),
        "triangles_involved": int(len(np.unique(pr))) if len(pr) else 0,
        "bbox_of_intersections_min": [round(float(v), 4) for v in cent.min(0)] if len(pr) else None,
        "bbox_of_intersections_max": [round(float(v), 4) for v in cent.max(0)] if len(pr) else None,
        "seconds": round(time.time() - t, 1),
    }

R["seconds"] = round(time.time() - T0, 1)
RESULT = R
