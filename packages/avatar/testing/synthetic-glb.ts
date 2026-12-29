// The smallest GLB that loadModel accepts: the expected nodes and morph names
// with no visible shape. It lets tests run without the private head model.
export function syntheticGlb(keys: readonly string[]) {
  const json = {
    asset: { version: "2.0" },
    scenes: [{ nodes: [0] }],
    nodes: [
      { name: "head_root", children: [1, 2, 3] },
      { name: "eye_L" },
      { name: "eye_R" },
      { name: "head", mesh: 0 },
    ],
    meshes: [
      {
        extras: { targetNames: keys },
        primitives: [
          {
            attributes: { POSITION: 0 },
            targets: keys.map(() => ({ POSITION: 0 })),
          },
        ],
      },
    ],
    accessors: [
      {
        componentType: 5126,
        count: 3,
        type: "VEC3",
        min: [0, 0, 0],
        max: [0, 0, 0],
      },
    ],
  };
  const data = new TextEncoder().encode(JSON.stringify(json) + "   ");
  const length = data.length - (data.length % 4);
  const bytes = new Uint8Array(20 + length);
  const view = new DataView(bytes.buffer);
  [0x46546c67, 2, bytes.length, length, 0x4e4f534a].forEach((n, i) =>
    view.setUint32(i * 4, n, true),
  );
  bytes.set(data.subarray(0, length), 20);
  return bytes;
}
