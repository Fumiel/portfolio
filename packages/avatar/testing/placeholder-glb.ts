// A plain grey head to look at while the real model is not available. It is
// drawn from the formulas below, not derived from the real model, and has the
// same nodes and shape keys, so it passes through the same loading code.
// For development and tests only: check-dist refuses it in a build.
import { names, sides, type Morphs } from "../src/control";
import type { ModelSource } from "../src/source";
import { encodeGlb } from "./encode-glb";

type Point = [number, number, number];
// Corners of the triangles for the given shape key values.
type Part = { color: Point; shape: (w: Morphs) => Point[] };

const SKIN: Point = [0.5, 0.5, 0.52];
const LID: Point = [0.36, 0.36, 0.39];
const DARK: Point = [0.05, 0.05, 0.06];
const HAIR: Point = [0.16, 0.17, 0.2];
const WHITE: Point = [0.85, 0.85, 0.85];

function grid(
  columns: number,
  rows: number,
  at: (u: number, v: number) => Point,
) {
  const out: Point[] = [];
  for (let i = 0; i < columns; i++)
    for (let j = 0; j < rows; j++) {
      const [a, b, c, d] = [
        [i, j],
        [i, j + 1],
        [i + 1, j + 1],
        [i + 1, j],
      ].map(([x, y]) => at(x / columns, y / rows));
      out.push(a, b, c, a, c, d);
    }
  return out;
}
// Turned from the pole at +Y; u = 0 and 1 meet at the back.
function sphere(u: number, angle: number): Point {
  const turn = (u * 2 - 1) * Math.PI;
  const r = Math.sin(angle);
  return [r * Math.sin(turn), Math.cos(angle), r * Math.cos(turn)];
}

const WIDTH = 0.75;
const EYE = { x: 0.25, y: 0, z: 0.56, size: 0.2 };
// Depth of the face at this height and width.
const face = (x: number, y: number) =>
  WIDTH * Math.sqrt(Math.max(0.05, 1 - (x / WIDTH) ** 2 - y ** 2));

const skull: Part = {
  color: SKIN,
  shape: (w) =>
    grid(14, 10, (u, v) => {
      const [x, y, z] = sphere(u, v * Math.PI);
      const chin = z > 0 ? Math.max(0, -0.6 - y) * z : 0;
      return [x * WIDTH, y - chin * 0.9 * w.jawOpen, z * WIDTH];
    }),
};
const nose: Part = {
  color: SKIN,
  shape: () => {
    const top: Point = [0, -0.02, face(0, 0)];
    const tip: Point = [0, -0.24, face(0, -0.24) + 0.14];
    const [l, r] = [0.09, -0.09].map((x): Point => [x, -0.27, face(x, -0.27)]);
    return [top, l, tip, top, tip, r, l, r, tip];
  },
};
const mouth: Part = {
  color: DARK,
  shape: (w) =>
    grid(8, 1, (u, v) => {
      const s = u * 2 - 1;
      const side = s > 0 ? "Left" : "Right";
      const x = s * 0.24 * (1 + 0.35 * w.mouthWide - 0.45 * w.mouthPucker);
      const corner = w["smile" + side] - w["mouthFrown" + side];
      const middle = 1 - s * s;
      const y =
        -0.5 +
        0.12 * corner * s * s +
        (v ? -1 : 1) * (0.015 + 0.03 * w.mouthPucker * middle) -
        v * 0.3 * w.jawOpen * middle;
      return [x, y, face(x, y) + 0.05];
    }),
};
// Left is the character's left, +X.
const eyelid = (side: string, sign: number): Part => ({
  color: LID,
  shape: (w) =>
    grid(6, 1, (u, v) => {
      const dx = (u * 2 - 1) * 0.17;
      const lift = 0.06 * w["lidUp" + side];
      const drop = 0.3 * w["blink" + side] + 0.12 * w["lidDown" + side];
      return [
        sign * EYE.x + dx,
        EYE.y + 0.17 + lift - v * (0.04 + drop),
        EYE.z + EYE.size + 0.03 - dx * dx,
      ];
    }),
});
const brow = (side: string, sign: number): Part => ({
  color: DARK,
  shape: (w) =>
    grid(4, 1, (outer, v) => {
      const x = sign * (0.1 + 0.3 * outer);
      const y =
        0.27 -
        v * 0.06 +
        0.12 * w["browRaise" + side] +
        0.14 * w["browInnerUp" + side] * (1 - outer) +
        0.12 * w["browOuterUp" + side] * outer -
        0.1 * w["browLower" + side] * (1 - 0.6 * outer);
      return [x, y, face(x, y) + 0.07];
    }),
});
// Covers the top and the back, so front and back are never confused.
const cap: Part = {
  color: HAIR,
  shape: () =>
    grid(14, 6, (u, v) => {
      const front = (1 - Math.cos(u * 2 * Math.PI)) / 2;
      const [x, y, z] = sphere(u, (v * (125 - 70 * front) * Math.PI) / 180);
      return [x * WIDTH * 1.07, y * 1.07, z * WIDTH * 1.07];
    }),
};
// Only on the character's left, to notice a mirrored head.
const tuft: Part = {
  color: HAIR,
  shape: () => {
    const tip: Point = [0.5, 1.22, 0.1];
    const base: Point[] = [
      [0.2, 1, 0.2],
      [0.45, 0.82, 0.2],
      [0.3, 0.95, -0.1],
    ];
    return base.flatMap((p, i) => [p, base[(i + 1) % 3], tip]);
  },
};
const eyeball: Part[] = [
  [0, 0.1, DARK],
  [0.1, 1, WHITE],
].map(([from, to, color]) => ({
  color: color as Point,
  shape: () =>
    grid(12, from ? 6 : 1, (u, v) => {
      const angle = (from as number) + v * ((to as number) - (from as number));
      const [x, y, z] = sphere(u, angle * Math.PI);
      // The pole with the pupil looks forward.
      return [x * EYE.size, -z * EYE.size, y * EYE.size];
    }),
}));

export function placeholderGlb() {
  const rest: Morphs = Object.fromEntries(names.map((n) => [n, 0]));
  const buffers: Float32Array[] = [];
  const accessors: object[] = [];
  let length = 0;
  function add(points: Point[], bounds = true) {
    const axis = (i: number) => points.map((p) => p[i]);
    const range = (pick: (...n: number[]) => number) =>
      [0, 1, 2].map((i) => Math.fround(pick(...axis(i))));
    const data = new Float32Array(points.flat());
    accessors.push({
      // Without a buffer view every value is zero, which most keys are.
      ...(data.some(Boolean) && { bufferView: buffers.length }),
      componentType: 5126,
      count: points.length,
      type: "VEC3",
      ...(bounds && { min: range(Math.min), max: range(Math.max) }),
    });
    if (data.some(Boolean)) {
      buffers.push(data);
      length += data.byteLength;
    }
    return accessors.length - 1;
  }
  // Leaving out normals makes the loader use flat shading.
  function primitive(material: number, parts: Part[], keys: string[] = []) {
    const pose = (w: Morphs) => parts.flatMap((p) => p.shape(w));
    const base = pose(rest);
    return {
      material,
      attributes: {
        POSITION: add(base),
        COLOR_0: add(
          parts.flatMap((p) => p.shape(rest).map(() => p.color)),
          false,
        ),
      },
      ...(keys.length && {
        targets: keys.map((key) => ({
          POSITION: add(
            pose({ ...rest, [key]: 1 }).map((p, i) =>
              p.map((n, axis) => n - base[i][axis]),
            ) as Point[],
          ),
        })),
      }),
    };
  }
  const front = sides.flatMap((side, i) => [
    eyelid(side, i ? -1 : 1),
    brow(side, i ? -1 : 1),
  ]);
  const meshes = [
    {
      extras: { targetNames: names },
      primitives: [
        primitive(0, [skull, nose, mouth, ...front], names),
        primitive(1, [cap, tuft], names),
      ],
    },
    { primitives: [primitive(2, eyeball)] },
  ];
  let byteOffset = 0;
  const body = new Uint8Array(length);
  const bufferViews = buffers.map((data) => {
    body.set(new Uint8Array(data.buffer), byteOffset);
    const view = { buffer: 0, byteOffset, byteLength: data.byteLength };
    byteOffset += data.byteLength;
    return view;
  });
  return encodeGlb(
    {
      asset: { version: "2.0", generator: "portfolio-placeholder" },
      scenes: [{ nodes: [0] }],
      nodes: [
        { name: "head_root", children: [1, 2, 3] },
        { name: "eye_L", mesh: 1, translation: [EYE.x, EYE.y, EYE.z] },
        { name: "eye_R", mesh: 1, translation: [-EYE.x, EYE.y, EYE.z] },
        { name: "head", mesh: 0 },
      ],
      meshes,
      materials: ["skin", "hair", "eye"].map((name) => ({
        name,
        doubleSided: true,
        pbrMetallicRoughness: { metallicFactor: 0 },
      })),
      accessors,
      bufferViews,
      buffers: [{ byteLength: length }],
    },
    body,
  );
}

export const placeholderSource = (): ModelSource => ({
  kind: "placeholder",
  name: "placeholder",
  read: async () => placeholderGlb().buffer,
});
