import { it, expect } from "vitest";
import { constrain, names, required, sync } from "./control";
import { expression, presets, type Expression } from "./presets";
it("subtracts opposing corners separately and keeps jaw independent", () => {
  const v = constrain({
    smileLeft: 0.8,
    mouthFrownLeft: 0.5,
    smileRight: 0.3,
    mouthFrownRight: 0.8,
    jawOpen: 1,
  });
  expect(v.smileLeft).toBeCloseTo(0.3);
  expect([
    v.mouthFrownLeft,
    v.smileRight,
    v.mouthFrownRight,
    v.jawOpen,
  ]).toEqual([0, 0, 0.5, 1]);
});
it("caps signed width after cancellation by the strongest net smile", () => {
  for (const s of ["Left", "Right"]) {
    const base = { ["smile" + s]: 0.9, ["mouthFrown" + s]: 0.15 };
    expect(
      constrain({ ...base, mouthWide: 1, mouthPucker: 0.1 }).mouthWide,
    ).toBeCloseTo(0.4);
    expect(
      constrain({ ...base, mouthWide: 0.1, mouthPucker: 1 }).mouthPucker,
    ).toBeCloseTo(0.25);
    expect(
      constrain({ ...base, mouthWide: 0.6, mouthPucker: 0.5 }).mouthWide,
    ).toBeCloseTo(0.1);
  }
});
it("tolerates partial keys, invalid inputs and legacy models", () => {
  const v = constrain({
    jawOpen: NaN,
    mouthWide: Infinity,
    mouthFrownLeft: -3,
    smileRight: 2,
  });
  expect(v.smileRight).toBe(1);
  expect(Object.values(v).reduce((a, b) => a + b)).toBe(1);
  expect(
    constrain({ smileLeft: 1, mouthWide: 1 }, [...required, "mouthWide"])
      .mouthWide,
  ).toBe(1);
  for (const name of Object.keys(presets) as Expression[]) {
    expect(expression(name, true).jawOpen).toBeLessThanOrEqual(0.7);
    expect(expression(name, true, required).jawOpen).toBe(0);
  }
  expect([required.length, names.length]).toEqual([14, 21]);
});
it("syncs reordered jaw slots and skips missing keys", () => {
  const a = [1, 1],
    b = [1],
    c = [0.1];
  sync(
    [
      {
        morphTargetDictionary: { smileRight: 0, jawOpen: 1 },
        morphTargetInfluences: a,
      },
      { morphTargetDictionary: { jawOpen: 0 }, morphTargetInfluences: b },
      { morphTargetDictionary: { future: 0 }, morphTargetInfluences: c },
    ],
    constrain({ jawOpen: 0.55 }),
  );
  expect([a, b, c]).toEqual([[0, 0.55], [0.55], [0.1]]);
});
