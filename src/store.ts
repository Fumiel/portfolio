import { create } from "zustand";
import { defaults, type Settings } from "./avatar/settings";
import { expression, type Expression } from "./avatar/presets";
type Studio = Settings & { preset: Expression | null; wide: boolean };
export const initial: Studio = { ...defaults, preset: "通常", wide: true };
export const useStudio = create<Studio>(() => initial);
export const set = useStudio.setState;
export function select(preset: Expression, wide = useStudio.getState().wide) {
  set({ preset, wide, morphs: expression(preset, wide) });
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
