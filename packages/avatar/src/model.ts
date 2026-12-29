import {
  Mesh,
  Texture,
  LoadingManager,
  Box3,
  Vector3,
  type Object3D,
  type MeshStandardMaterial,
} from "three";
import {
  GLTFLoader,
  type GLTFParser,
} from "three/examples/jsm/loaders/GLTFLoader.js";
import { names, required } from "./control";
import { fileSource, type ModelSource } from "./source";

function release(scene: Object3D) {
  const textures = new Set<Texture>(),
    materials = new Set<MeshStandardMaterial>();
  scene.traverse((o) => {
    if (o instanceof Mesh) {
      o.geometry.dispose();
      for (const m of [o.material].flat()) materials.add(m);
    }
  });
  for (const m of materials) {
    for (const v of Object.values(m)) if (v instanceof Texture) textures.add(v);
    m.dispose();
  }
  for (const t of textures) {
    if (t.image instanceof ImageBitmap) t.image.close();
    t.dispose();
  }
}
export const loadModel = (file: File) => openModel(fileSource(file));

export async function openModel(source: ModelSource, signal?: AbortSignal) {
  const start = performance.now();
  const data = await source.read(signal);
  signal?.throwIfAborted();
  const { scene, parser } = await parse(data);
  try {
    signal?.throwIfAborted();
    return inspect(scene, parser, { start, name: source.name, data });
  } catch (e) {
    release(scene);
    throw e;
  }
}

async function parse(data: ArrayBuffer) {
  if (
    data.byteLength < 20 ||
    new DataView(data).getUint32(0, true) !== 0x46546c67
  )
    throw Error("GLB ファイルを選択してください");
  const damaged = "GLB が壊れているため読み込めません";
  if (new DataView(data).getUint32(8, true) > data.byteLength)
    throw Error(damaged);
  let problem = "";
  const manager = new LoadingManager(undefined, undefined, () => {
    problem ||= "GLB 内の画像を読み込めません";
  }).setURLModifier((url) => {
    if (!/^(blob:|data:)/i.test(url)) {
      problem = "外部ファイル参照は使えません";
      throw Error(problem);
    }
    return url;
  });
  const gltf = await new GLTFLoader(manager)
    .parseAsync(data, "")
    .catch((cause) => {
      throw Error(problem || damaged, { cause });
    });
  // The loader itself carries on without an image it could not read.
  if (problem) {
    release(gltf.scene);
    throw Error(problem);
  }
  return gltf;
}

function inspect(
  scene: Object3D,
  parser: GLTFParser,
  { start, name, data }: { start: number; name: string; data: ArrayBuffer },
) {
  const root = scene.getObjectByName("head_root"),
    head = scene.getObjectByName("head");
  const Left = root?.getObjectByName("eye_L"),
    Right = root?.getObjectByName("eye_R");
  if (
    !root ||
    !head ||
    !Left ||
    !Right ||
    head.parent !== root ||
    Left.parent !== root ||
    Right.parent !== root
  )
    throw Error("head_root / head / eye_L / eye_R を確認してください");
  const parts: Mesh[] = [],
    materials: MeshStandardMaterial[] = [];
  let vertices = 0,
    triangles = 0;
  scene.traverse((o) => {
    if (!(o instanceof Mesh)) return;
    const g = o.geometry;
    vertices += g.attributes.position.count;
    triangles += (g.index?.count ?? g.attributes.position.count) / 3;
    materials.push(...[o.material].flat());
    if (o.morphTargetInfluences) parts.push(o);
  });
  const available = names.filter((n) =>
    parts.some((p) => p.morphTargetDictionary?.[n] !== undefined),
  );
  if (required.some((n) => !available.includes(n)))
    throw Error("必要な14モーフがありません");
  const box = new Box3().setFromObject(root, true);
  const size = box.getSize(new Vector3());
  const center = box.getCenter(new Vector3());
  const stats = {
    start,
    firstFrame: 0,
    vertices,
    triangles,
    bytes: data.byteLength,
    ms: performance.now() - start,
    name,
    sparse: parser.json.accessors.filter((a: { sparse?: unknown }) => a.sparse)
      .length,
    maps: parser.json.images?.length ?? 0,
    parts: parts.length,
  };
  return {
    scene,
    root,
    eyes: { Left, Right },
    parts,
    available,
    materials,
    stats,
    center,
    size,
    dispose: () => release(scene),
  };
}
export type Model = Awaited<ReturnType<typeof openModel>>;
