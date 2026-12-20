import { Environment, Lightformer } from "@react-three/drei";
import { useThree } from "@react-three/fiber";
import { memo, useLayoutEffect } from "react";
import type { Model } from "./model";
import type { Settings } from "./settings";
import { rad } from "./control";
export function Lighting({ model, p }: { model: Model; p: Settings }) {
  const gl = useThree((s) => s.gl),
    scene = useThree((s) => s.scene);
  useLayoutEffect(() => {
    scene.environmentIntensity = p.env;
    gl.toneMappingExposure = p.exposure;
    for (const mat of model.materials) {
      mat.metalness = 0;
      if (mat.name === "eye" || mat.name === "skin" || mat.name === "hair")
        mat.roughness = p[mat.name];
    }
  }, [scene, gl, model, p]);
  const angle = p.direction * rad;
  return (
    <>
      <hemisphereLight intensity={1.15} groundColor="#c4bac4" />
      <directionalLight
        position={[4 * Math.sin(angle), 3, 4 * Math.cos(angle)]}
        intensity={p.intensity}
      />
      <directionalLight position={[2, 2, -4]} color="#c3e1ff" intensity={1.7} />
      <Reflections />
    </>
  );
}
// Changing a pose must not render the six environment faces again.
const Reflections = memo(function Reflections() {
  return (
    <Environment frames={1} resolution={128}>
      <Lightformer position={[-2, 3, 4]} scale={[4, 3, 1]} intensity={4} />
      <Lightformer
        position={[4, 1, 1]}
        rotation-y={-Math.PI / 2}
        scale={[2, 5, 1]}
        intensity={3}
      />
      <Lightformer
        position={[0, 4, -2]}
        rotation-x={Math.PI / 2}
        scale={[6, 2, 1]}
        intensity={4}
      />
    </Environment>
  );
});
