import { constrain } from "@portfolio/avatar/control";
import { create } from "zustand";
import { defaults, type Settings } from "@portfolio/avatar/settings";
import { expression, type Expression } from "@portfolio/avatar/presets";
type Studio = Settings & {
  preset: Expression | null;
  wide: boolean;
  link: boolean;
  available: readonly string[];
};
export const initial: Studio = {
  ...defaults,
  preset: "通常",
  wide: true,
  link: false,
  available: [],
};
export const useStudio = create<Studio>(() => initial);
export function set(update: Partial<Studio>) {
  if (update.morphs)
    update = {
      ...update,
      morphs: constrain(
        update.morphs,
        update.available ?? useStudio.getState().available,
      ),
    };
  useStudio.setState(update);
}
export function select(preset: Expression, wide = useStudio.getState().wide) {
  set({
    preset,
    wide,
    morphs: expression(preset, wide, useStudio.getState().available),
  });
}
export function reset(available = useStudio.getState().available) {
  pointer.x = pointer.y = 0;
  set({ ...initial, available });
}
// A new pose, manual edit or model change cancels pending stages.
export function playYawn() {
  select("通常");
  const stages: [number, Expression][] = [
    [450, "眠そう"],
    [950, "あくび"],
    [2450, "眠そう"],
    [3000, "通常"],
  ];
  let current = useStudio.getState().morphs;
  for (const [ms, name] of stages)
    window.setTimeout(() => {
      if (useStudio.getState().morphs !== current) return;
      select(name);
      current = useStudio.getState().morphs;
    }, ms);
}
export const pointer = { x: 0, y: 0 };
export function front() {
  pointer.x = pointer.y = 0;
  set({
    yaw: 0,
    pitch: 0,
    LeftX: 0,
    LeftY: 0,
    RightX: 0,
    RightY: 0,
    camera: false,
    eyeFollow: false,
    headFollow: false,
  });
}
