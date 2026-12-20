export const sides = ["Left", "Right"] as const;
export type Side = (typeof sides)[number];
export const keys = [
  "blink",
  "lidUp",
  "lidDown",
  "browRaise",
  "browLower",
  "browInnerUp",
  "browOuterUp",
] as const;
export type Morphs = Record<string, number>;
export const required = keys.flatMap((k) => sides.map((s) => k + s));
export const mouth = [
  "jawOpen",
  "smileLeft",
  "smileRight",
  "mouthFrownLeft",
  "mouthFrownRight",
  "mouthWide",
  "mouthPucker",
] as const;
export const names = [...required, ...mouth];
export function clamp(x: number, lo = 0, hi = 1) {
  return Number.isFinite(x) ? Math.min(hi, Math.max(lo, x)) : 0;
}
export function constrain(input: Morphs, available: readonly string[] = names) {
  const read = (name: string) =>
    available.includes(name) ? clamp(input[name]) : 0;
  const out: Morphs = {};
  for (const s of sides) {
    const get = (key: string) => read(key + s);
    const raise = get("browRaise"),
      inner = get("browInnerUp"),
      outer = get("browOuterUp");
    const net = raise + inner - get("browLower");
    const scale = Math.max(1, Math.max(0, net) + outer);
    const up = Math.max(0, net) / scale;
    out["browRaise" + s] = up * (raise / (raise + inner || 1));
    out["browInnerUp" + s] = Math.max(0, up - out["browRaise" + s]);
    out["browOuterUp" + s] = Math.min(outer / scale, 1 - up, net < 0 ? 0.6 : 1);
    out["browLower" + s] = Math.max(0, -net);
    out["blink" + s] = get("blink");
    const lid = get("lidUp") - get("lidDown");
    out["lidUp" + s] = Math.max(0, lid);
    out["lidDown" + s] = Math.max(0, -lid);
    const corner = get("smile") - get("mouthFrown");
    out["smile" + s] = Math.max(0, corner);
    out["mouthFrown" + s] = Math.max(0, -corner);
  }
  const smile = Math.max(out.smileLeft, out.smileRight);
  const width = read("mouthWide") - read("mouthPucker");
  out.jawOpen = read("jawOpen");
  out.mouthWide = Math.min(Math.max(0, width), 1 - 0.8 * smile);
  out.mouthPucker = Math.min(Math.max(0, -width), 1 - smile);
  return out;
}
export function lids(values: Morphs, s: Side, pitch: number, pulse: number) {
  const b = Math.max(clamp(values["blink" + s]), clamp(pulse));
  const v =
    clamp(values["lidUp" + s] - values["lidDown" + s] + pitch / 18, -1, 1) *
    (1 - b);
  values["blink" + s] = b;
  values["lidUp" + s] = Math.max(v, 0);
  values["lidDown" + s] = Math.max(-v, 0);
}
export function gaze(yaw: number, pitch: number, gain: number) {
  return [clamp(yaw * gain, -30, 30), clamp(pitch * gain, -18, 18)];
}
export const rad = Math.PI / 180;
export function look(x: number, y: number, z: number) {
  return [Math.atan2(x, z) / rad, Math.atan2(y, Math.hypot(x, z)) / rad];
}
export function pulseAt(t: number) {
  return t < 0 || t >= 1 ? 0 : Math.min(1, t / 0.32, (1 - t) / 0.53);
}
type Part = {
  morphTargetDictionary?: Record<string, number>;
  morphTargetInfluences?: number[];
};
export function sync(parts: Part[], values: Morphs) {
  for (const {
    morphTargetDictionary: dict,
    morphTargetInfluences: weights,
  } of parts) {
    if (dict && weights)
      for (const name of names)
        if (dict[name] !== undefined) weights[dict[name]] = clamp(values[name]);
  }
}
