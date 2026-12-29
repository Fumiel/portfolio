import { constrain, type Morphs } from "./control";
function both(values: Morphs) {
  const out: Morphs = {};
  for (const [key, v] of Object.entries(values))
    out[key + "Left"] = out[key + "Right"] = v;
  return out;
}
export const presets = {
  通常: {},
  驚き: { ...both({ browRaise: 1 }), jawOpen: 0.7, mouthPucker: 0.2 },
  怒り: both({ browLower: 1, browOuterUp: 0.6, mouthFrown: 0.85 }),
  困惑: both({ browInnerUp: 1, mouthFrown: 0.75 }),
  疑問: { browRaiseLeft: 1, browLowerRight: 0.6, mouthFrownRight: 0.4 },
  集中: { ...both({ browLower: 0.55, lidDown: 0.32 }), mouthWide: 0.16 },
  眠そう: {
    ...both({ blink: 0.48, browInnerUp: 0.22, mouthFrown: 0.15 }),
    jawOpen: 0.1,
  },
  喜び: both({ smile: 0.65, browRaise: 0.18, blink: 0.12 }),
  大笑い: { ...both({ smile: 1, browRaise: 0.35, blink: 0.2 }), jawOpen: 0.45 },
  得意げ: { smileLeft: 0.9, browRaiseLeft: 0.5, browLowerRight: 0.3 },
  あくび: {
    ...both({ blink: 0.82, browInnerUp: 0.4 }),
    jawOpen: 0.7,
    mouthPucker: 0.15,
  },
};
export type Expression = keyof typeof presets;
export const expression = (
  name: Expression,
  wide: boolean,
  available?: readonly string[],
) =>
  constrain(
    {
      ...presets[name],
      ...(name === "驚き" && wide ? both({ lidUp: 0.45 }) : {}),
    },
    available,
  );
