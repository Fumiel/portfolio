import { expect, test, vi } from "vitest";
import { encodeGlb } from "../testing/encode-glb";
import { placeholderGlb, placeholderSource } from "../testing/placeholder-glb";
import { syntheticGlb } from "../testing/synthetic-glb";
import { names, required } from "./control";
import { loadModel, openModel } from "./model";

const file = (bytes: Uint8Array<ArrayBuffer>) => new File([bytes], "test.glb");

test("a file and other sources share the same checks", async () => {
  const model = await loadModel(file(syntheticGlb(names)));
  expect(model.available).toEqual(names);
  expect(model.stats.name).toBe("test.glb");
  const old = await loadModel(file(syntheticGlb(required)));
  expect(old.available).toEqual(required);
  await expect(loadModel(file(syntheticGlb(["blinkLeft"])))).rejects.toThrow(
    "14モーフ",
  );
  await expect(loadModel(file(new Uint8Array(24)))).rejects.toThrow(
    "GLB ファイルを選択",
  );
});

test("damaged files and outside references are refused", async () => {
  const bytes = placeholderGlb();
  await expect(
    loadModel(file(bytes.slice(0, bytes.length / 2))),
  ).rejects.toThrow("壊れている");
  const text = bytes.slice();
  text.fill(0x21, 30, 60);
  await expect(loadModel(file(text))).rejects.toThrow("壊れている");
  const outside = encodeGlb({
    asset: { version: "2.0" },
    scenes: [{ nodes: [0] }],
    nodes: [{ mesh: 0 }],
    meshes: [{ primitives: [{ attributes: { POSITION: 0 } }] }],
    accessors: [{ bufferView: 0, componentType: 5126, count: 3, type: "VEC3" }],
    bufferViews: [{ buffer: 0, byteLength: 36 }],
    buffers: [{ byteLength: 36, uri: "https://example.com/head.bin" }],
  });
  await expect(loadModel(file(outside))).rejects.toThrow("外部ファイル参照");
});

test("an aborted load gives no model", async () => {
  const abort = new AbortController();
  const read = vi.fn(async () => placeholderGlb().buffer);
  const loading = openModel(
    { kind: "remote", name: "late", read },
    abort.signal,
  );
  abort.abort();
  await expect(loading).rejects.toThrow("abort");
  expect(read).toHaveBeenCalledWith(abort.signal);
});

test("the placeholder has the parts of the real head and visible keys", async () => {
  const model = await openModel(placeholderSource());
  expect(model.available).toEqual(names);
  expect(model.parts).toHaveLength(2);
  expect(new Set(model.materials.map((m) => m.name))).toEqual(
    new Set(["skin", "hair", "eye"]),
  );
  // About as large as the real head, so layouts carry over.
  expect(model.size.y).toBeGreaterThan(1.8);
  expect(model.size.y).toBeLessThan(2.4);
  // The character's left eye is at +X and the face looks along +Z.
  expect(model.eyes.Left.position.x).toBeGreaterThan(0);
  expect(model.eyes.Right.position.x).toBeLessThan(0);
  expect(model.eyes.Left.position.z).toBeGreaterThan(0);
  const position = model.parts[0].geometry.morphAttributes.position!;
  names.forEach((name, i) => {
    const moved = Array.from(position[i].array).some((n) => Math.abs(n) > 0.03);
    expect(moved, name).toBe(true);
    expect(Array.from(position[i].array).every(Number.isFinite)).toBe(true);
  });
});
