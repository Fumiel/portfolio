import { expect, it } from "vitest";
import { constrain, gaze, look, lids, pulseAt, sync, names } from "./control";
import { expression, presets, type Expression } from "./presets";
it("limits upward motion even between poses", () => {
  for (const a of [-1, 0, 0.1, 0.4, 0.99, 1, 2, NaN])
    for (const b of [0, 0.4, 0.9, 1])
      for (const c of [0, 0.3, 1]) {
        const v = constrain({
          browRaiseLeft: a,
          browInnerUpLeft: b,
          browOuterUpLeft: c,
          browLowerRight: 2,
        });
        expect(
          v.browRaiseLeft + v.browInnerUpLeft + v.browOuterUpLeft,
        ).toBeLessThanOrEqual(1);
        expect(v.browLowerRight).toBe(1);
        expect(Object.values(v).every((n) => n >= 0 && n <= 1)).toBe(true);
      }
});
it("resolves opposing actions", () => {
  const v = constrain({
    browRaiseLeft: 0.2,
    browLowerLeft: 1,
    browOuterUpLeft: 1,
    lidUpRight: 0.8,
    lidDownRight: 0.6,
  });
  expect(v.browRaiseLeft).toBe(0);
  expect(v.browOuterUpLeft).toBe(0.6);
  expect(v.lidDownRight).toBe(0);
});
it("suppresses lid movement separately", () => {
  const v = constrain({ blinkLeft: 0.25 });
  lids(v, "Left", 18, 0);
  lids(v, "Right", -18, 1);
  expect(v.lidUpLeft).toBe(0.75);
  expect(v.lidDownRight).toBe(0);
});
it("maps names across different primitive orders", () => {
  const a = [0, 0],
    b = [0, 0];
  sync(
    [
      {
        morphTargetDictionary: { blinkLeft: 1, blinkRight: 0 },
        morphTargetInfluences: a,
      },
      {
        morphTargetDictionary: { blinkLeft: 0, blinkRight: 1 },
        morphTargetInfluences: b,
      },
    ],
    constrain({ blinkRight: 0.7 }),
  );
  expect(a).toEqual([0.7, 0]);
  expect(b).toEqual([0, 0.7]);
});
it("uses local +Z and clamps gain", () => {
  expect(look(0, 0, 1)).toEqual([0, 0]);
  expect(look(1, 1, 1)[0]).toBeCloseTo(45);
  expect(gaze(30, -18, 0.85)).toEqual([25.5, expect.closeTo(-15.3)]);
  expect(gaze(-50, 60, 1)).toEqual([-30, 18]);
});
it("closes, holds and reopens", () =>
  expect([0, 0.33, 0.45, 1].map(pulseAt)).toEqual([0, 1, 1, 0]));
it("bounds all presets and supports surprise comparison", () => {
  for (const k of Object.keys(presets) as Expression[]) {
    const v = expression(k, true);
    expect(Object.keys(v)).toHaveLength(names.length);
    expect(constrain(v)).toEqual(v);
  }
  expect(expression("驚き", false).lidUpLeft).toBe(0);
  expect(expression("驚き", true).lidUpLeft).toBe(0.45);
});
