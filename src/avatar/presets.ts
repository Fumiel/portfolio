import { constrain, type Morphs } from "./control";
function both(values: Morphs) {
  const out: Morphs = {};
  for (const [key, v] of Object.entries(values))
    out[key + "Left"] = out[key + "Right"] = v;
  return out;
}
export const presets = {
  通常: {},
  驚き: both({ browRaise: 1 }),
  怒り: both({ browLower: 1, browOuterUp: 0.6 }),
  困惑: both({ browInnerUp: 1 }),
  疑問: { browRaiseLeft: 1, browLowerRight: 0.6 },
  集中: both({ browLower: 0.55, lidDown: 0.32 }),
  眠そう: both({ blink: 0.48, browInnerUp: 0.22 }),
};
export type Expression = keyof typeof presets;
export const expression = (name: Expression, wide: boolean) =>
  constrain({
    ...presets[name],
    ...(name === "驚き" && wide ? both({ lidUp: 0.45 }) : {}),
  });
