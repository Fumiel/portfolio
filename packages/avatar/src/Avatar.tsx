import { useFrame } from "@react-three/fiber";
import { useRef } from "react";
import { MathUtils, Vector3 } from "three";
import {
  clamp,
  constrain,
  gaze,
  lids,
  look,
  names,
  pulseAt,
  rad,
  sides,
  sync,
} from "./control";
import type { Model } from "./model";
import type { Settings } from "./settings";

export function Avatar({
  model,
  getSettings,
  pointer,
}: {
  model: Model;
  getSettings: () => Settings;
  pointer: { x: number; y: number };
}) {
  const motion = useRef({
    weights: constrain({}),
    last: getSettings().trigger,
    next: 3,
    time: 0,
    Left: -5,
    Right: -5,
    target: new Vector3(),
  }).current;
  useFrame(({ camera }, dt) => {
    const p = getSettings(),
      m = motion;
    const damp = (a: number, b: number) =>
      MathUtils.damp(a, b, 13, Math.min(dt, 0.1));
    const head = model.root.rotation;
    head.set(
      damp(
        head.x,
        -rad * clamp(p.pitch + (p.headFollow ? pointer.y * 20 : 0), -35, 35),
      ),
      damp(
        head.y,
        rad * clamp(p.yaw + (p.headFollow ? pointer.x * 38 : 0), -180, 180),
      ),
      0,
      "YXZ",
    );
    m.time += dt;
    if (m.last !== p.trigger) {
      m.last = p.trigger;
      if (p.trigger.id)
        for (const s of sides)
          if (p.trigger.side === "Both" || p.trigger.side === s) m[s] = m.time;

      if (!p.trigger.id) m.Left = m.Right = -5;
      m.next = m.time + 3;
    }
    if (m.time >= m.next) {
      if (p.auto) m.Left = m.Right = m.time;
      m.next = m.time + 2.7 + Math.random() * 2;
    }
    const targetWeights = constrain(p.morphs, model.available);
    for (const key of names)
      m.weights[key] = damp(m.weights[key], targetWeights[key]);
    const weights = constrain(m.weights, model.available);
    for (const side of sides) {
      const eye = model.eyes[side];
      let x = 0,
        y = 0;
      if (p.camera) {
        const target = model.root
          .worldToLocal(camera.getWorldPosition(m.target))
          .sub(eye.position);
        [x, y] = look(target.x, target.y, target.z);
      } else if (p.eyeFollow) {
        x = pointer.x * 30;
        y = pointer.y * 18;
      }
      const [yaw, pitch] = gaze(x + p[`${side}X`], y + p[`${side}Y`], p.gain);
      eye.rotation.set(
        damp(eye.rotation.x, -pitch * rad),
        damp(eye.rotation.y, yaw * rad),
        0,
        "YXZ",
      );
      lids(
        weights,
        side,
        p.lidFollow ? -eye.rotation.x / rad : 0,
        pulseAt(((m.time - m[side]) * 1000) / p.duration),
      );
    }
    sync(model.parts, weights);
  });
  return <primitive object={model.scene} dispose={null} />;
}
