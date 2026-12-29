import { encodeGlb } from "./encode-glb";

// The smallest GLB that loadModel accepts: the expected nodes and morph names
// with no visible shape. It lets tests run without the private head model.
export function syntheticGlb(keys: readonly string[]) {
  return encodeGlb({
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
  });
}
