import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useLayoutEffect, useRef } from "react";
import { ACESFilmicToneMapping } from "three";
import { Avatar } from "@portfolio/avatar/Avatar";
import { Lighting } from "@portfolio/avatar/Lighting";
import type { Model } from "@portfolio/avatar/model";
import { pointer, useStudio } from "./store";
export type Metrics = {
  fps: number;
  ms: number;
  calls: number;
  triangles: number;
};
type Props = { model: Model; report: (m: Metrics) => void };
function Meter({ report }: Pick<Props, "report">) {
  const acc = useRef({ frames: 0, time: 0 });
  useFrame(({ gl }, dt) => {
    const a = acc.current;
    a.frames++;
    a.time += dt;
    if (a.time >= 0.75) {
      const { calls, triangles } = gl.info.render;
      report({
        fps: a.frames / a.time,
        ms: (a.time * 1000) / a.frames,
        calls,
        triangles,
      });
      a.frames = a.time = 0;
    }
  });
  return null;
}
function Scene({ model, report }: Props) {
  // Release only after the Fiber renderer has detached the old primitive.
  useEffect(() => () => model.dispose(), [model]);
  const gl = useThree((s) => s.gl);
  const scene = useThree((s) => s.scene);
  useLayoutEffect(() => {
    const previous = scene.onAfterRender;
    scene.onAfterRender = function (...args) {
      previous.apply(this, args);
      if (!model.stats.firstFrame)
        model.stats.firstFrame = performance.now() - model.stats.start;
    };
    if (import.meta.env.DEV && location.search === "?inspect")
      window.dispatchEvent(
        new CustomEvent("studio:renderer", { detail: gl.info }),
      );
    return () => {
      scene.onAfterRender = previous;
    };
  }, [scene, gl, model]);
  const p = useStudio(),
    camera = useThree((s) => s.camera),
    size = useThree((s) => s.size);
  useLayoutEffect(() => {
    const { center: c, size: b } = model;
    const hasJaw = model.available.includes("jawOpen");
    const extent = Math.max(b.y, (b.x * size.height) / size.width);
    camera.position.set(
      c.x,
      c.y - (hasJaw ? b.y * 0.045 : 0),
      c.z + (extent * (2.4 + (hasJaw ? 300 : 245) / size.height)) / p.zoom,
    );
  }, [camera, size, model, p.zoom]);
  return (
    <>
      <Avatar
        key={model.scene.uuid}
        model={model}
        pointer={pointer}
        getSettings={useStudio.getState}
      />
      <Lighting p={p} model={model} />
      <Meter key={`meter-${model.scene.uuid}`} report={report} />
    </>
  );
}
export function Preview(props: Props) {
  return (
    <Canvas
      camera={{ fov: 30 }}
      dpr={[1, 1.75]}
      gl={{ antialias: true, toneMapping: ACESFilmicToneMapping }}
      fallback={<p>WebGL 2 を有効にしてください</p>}
    >
      <Scene {...props} />
    </Canvas>
  );
}
