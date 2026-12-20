"""GLB container inspection without Blender (standard library only).

Reports file size, SHA-256, glTF JSON structure (scenes, nodes, meshes,
primitives, accessors, materials, textures, images) and optionally extracts
the embedded images.

Usage:
    python -I inspect_glb.py MODEL.glb [--out report.json] [--extract-images DIR]

The source GLB is opened read-only and never modified.
"""
import argparse
import hashlib
import json
import os
import struct
import sys

COMPONENT = {5120: "i8", 5121: "u8", 5122: "i16", 5123: "u16", 5125: "u32", 5126: "f32"}
MODES = {0: "POINTS", 1: "LINES", 4: "TRIANGLES", 5: "TRIANGLE_STRIP", 6: "TRIANGLE_FAN"}


def read_glb(path):
    with open(path, "rb") as f:
        data = f.read()
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF":
        raise ValueError("not a GLB file")
    off = 12
    gltf = None
    bin_chunk = None
    while off < length:
        clen, ctype = struct.unpack_from("<II", data, off)
        chunk = data[off + 8: off + 8 + clen]
        if ctype == 0x4E4F534A:
            gltf = json.loads(chunk.decode("utf-8"))
        elif ctype == 0x004E4942:
            bin_chunk = chunk
        off += 8 + clen + ((4 - clen % 4) % 4)
    return data, version, gltf, bin_chunk


def png_size(b):
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack_from(">II", b, 16)
        return w, h, "png"
    if b[:2] == b"\xff\xd8":
        i = 2
        while i < len(b):
            if b[i] != 0xFF:
                i += 1
                continue
            marker = b[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack_from(">HH", b, i + 5)
                return w, h, "jpeg"
            seg = struct.unpack_from(">H", b, i + 2)[0]
            i += 2 + seg
        return None, None, "jpeg"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return None, None, "webp"
    return None, None, "unknown"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("glb")
    ap.add_argument("--out")
    ap.add_argument("--extract-images")
    args = ap.parse_args()

    data, version, gltf, bin_chunk = read_glb(args.glb)
    rep = {
        "file": os.path.basename(args.glb),
        "size_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "glb_version": version,
        "asset": gltf.get("asset"),
        "extensionsUsed": gltf.get("extensionsUsed", []),
        "extensionsRequired": gltf.get("extensionsRequired", []),
        "bin_chunk_bytes": len(bin_chunk) if bin_chunk else 0,
        "scene": gltf.get("scene"),
        "scenes": gltf.get("scenes"),
        "nodes": gltf.get("nodes"),
        "skins": len(gltf.get("skins", [])),
        "animations": len(gltf.get("animations", [])),
        "samplers": gltf.get("samplers"),
        "textures": gltf.get("textures"),
        "materials": gltf.get("materials"),
    }
    acc = gltf.get("accessors", [])
    meshes = []
    tot_v = tot_t = 0
    for mi, m in enumerate(gltf.get("meshes", [])):
        prims = []
        for p in m["primitives"]:
            attrs = {}
            for k, ai in p["attributes"].items():
                a = acc[ai]
                attrs[k] = {
                    "count": a["count"], "type": a["type"],
                    "component": COMPONENT.get(a["componentType"]),
                    "normalized": a.get("normalized", False),
                    "min": a.get("min"), "max": a.get("max"),
                }
            nverts = acc[p["attributes"]["POSITION"]]["count"]
            if "indices" in p:
                ia = acc[p["indices"]]
                nidx = ia["count"]
                idx_comp = COMPONENT.get(ia["componentType"])
            else:
                nidx, idx_comp = nverts, None
            mode = p.get("mode", 4)
            ntri = nidx // 3 if mode == 4 else None
            tot_v += nverts
            tot_t += ntri or 0
            prims.append({
                "mode": MODES.get(mode, mode), "material": p.get("material"),
                "vertices": nverts, "indices": nidx, "index_component": idx_comp,
                "triangles": ntri, "attributes": attrs,
                "targets": len(p.get("targets", [])),
                "extensions": list(p.get("extensions", {}).keys()),
            })
        meshes.append({"index": mi, "name": m.get("name"), "primitives": prims})
    rep["meshes"] = meshes
    rep["total_gltf_vertices"] = tot_v
    rep["total_triangles"] = tot_t

    images = []
    bvs = gltf.get("bufferViews", [])
    for ii, im in enumerate(gltf.get("images", [])):
        entry = {"index": ii, "name": im.get("name"), "mimeType": im.get("mimeType"), "uri": im.get("uri")}
        if "bufferView" in im:
            bv = bvs[im["bufferView"]]
            b = bin_chunk[bv.get("byteOffset", 0): bv.get("byteOffset", 0) + bv["byteLength"]]
            w, h, kind = png_size(b)
            entry.update({"bytes": len(b), "width": w, "height": h, "detected": kind,
                          "sha256": hashlib.sha256(b).hexdigest()})
            if args.extract_images:
                os.makedirs(args.extract_images, exist_ok=True)
                ext = {"png": ".png", "jpeg": ".jpg", "webp": ".webp"}.get(kind, ".bin")
                stem = os.path.splitext(os.path.basename(args.glb))[0]
                out = os.path.join(args.extract_images, "%s_image%d%s" % (stem, ii, ext))
                with open(out, "wb") as f:
                    f.write(b)
                entry["extracted_to"] = out
        images.append(entry)
    rep["images"] = images

    text = json.dumps(rep, indent=2, ensure_ascii=False)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
    sys.stdout.write(text + "\n")


if __name__ == "__main__":
    main()
