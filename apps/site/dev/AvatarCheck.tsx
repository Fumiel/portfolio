import { useEffect, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { Avatar } from "@portfolio/avatar/Avatar";
import { Lighting } from "@portfolio/avatar/Lighting";
import { names } from "@portfolio/avatar/control";
import { loadModel, type Model } from "@portfolio/avatar/model";
import {
  expression,
  presets,
  type Expression,
} from "@portfolio/avatar/presets";
import { defaults, type Settings } from "@portfolio/avatar/settings";
import { syntheticGlb } from "@portfolio/avatar/testing/synthetic-glb";

const pointer = { x: 0, y: 0 };

function Weight({ model, show }: { model: Model; show: (v: string) => void }) {
  useFrame(() => {
    const part = model.parts[0];
    const index = part.morphTargetDictionary!.jawOpen;
    show(part.morphTargetInfluences![index].toFixed(2));
  });
  return null;
}

export function AvatarCheck() {
  const [model, setModel] = useState<Model>();
  const [error, setError] = useState("");
  const [name, setName] = useState<Expression>("通常");
  const [weight, setWeight] = useState("0.00");
  const settings = useRef<Settings>(defaults);
  useEffect(() => {
    let current = true;
    let loaded: Model | undefined;
    loadModel(new File([syntheticGlb(names)], "synthetic.glb")).then(
      (next) => {
        if (!current) return next.dispose();
        loaded = next;
        setModel(next);
      },
      (e) => current && setError(String(e)),
    );
    return () => {
      current = false;
      loaded?.dispose();
    };
  }, []);
  const select = (next: Expression) => {
    settings.current = { ...defaults, morphs: expression(next, true) };
    setName(next);
  };
  return (
    <>
      <p>
        {(Object.keys(presets) as Expression[]).map((key) => (
          <button
            key={key}
            aria-pressed={key === name}
            onClick={() => select(key)}
          >
            {key}
          </button>
        ))}
      </p>
      <p>
        口の開き（jawOpen）: <output>{weight}</output>
      </p>
      {error && <p role="alert">{error}</p>}
      {model && (
        <Canvas style={{ height: 200 }}>
          <Avatar
            model={model}
            pointer={pointer}
            getSettings={() => settings.current}
          />
          <Lighting model={model} p={defaults} />
          <Weight model={model} show={setWeight} />
        </Canvas>
      )}
    </>
  );
}
