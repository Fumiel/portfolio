import { useState } from "react";
import {
  SlidersHorizontal,
  Smile,
  Move3d,
  Sun,
  Eye,
  ScanFace,
  ChevronsUp,
  ChevronDown,
} from "lucide-react";
import { mouth, keys, sides, type Side } from "@portfolio/avatar/control";
import { presets, type Expression } from "@portfolio/avatar/presets";
import type { Settings } from "@portfolio/avatar/settings";
import { playYawn, select, set, useStudio } from "./store";
import { Button } from "./ui/button";
type OfType<T> = {
  [K in keyof Settings]: Settings[K] extends T ? K : never;
}[keyof Settings];
function Range({
  label,
  value,
  min = 0,
  max = 1,
  step = 0.01,
  change,
  unit = "",
}: {
  label: string;
  value: number;
  min?: number;
  max?: number;
  step?: number;
  unit?: string;
  change: (v: number) => void;
}) {
  return (
    <label className="range">
      <span>{label}</span>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        style={{
          background: `linear-gradient(to right,var(--mint) ${((value - min) * 100) / (max - min)}%,#393d47 0)`,
        }}
        onChange={(e) => change(e.target.valueAsNumber)}
      />
      <output>
        {value.toFixed(step >= 1 ? 0 : 2)}
        {unit}
      </output>
    </label>
  );
}
function Slider({
  id,
  label,
  min,
  max,
  step,
  unit,
}: {
  id: OfType<number>;
  label: string;
  min?: number;
  max?: number;
  step?: number;
  unit?: string;
}) {
  const value = useStudio((p) => p[id]);
  return (
    <Range
      {...{ value, label, min, max, step, unit }}
      change={(v) => set({ [id]: v })}
    />
  );
}
function Toggle({
  id,
  label,
}: {
  id: OfType<boolean> | "wide";
  label: string;
}) {
  const on = useStudio((p) => p[id]);
  return (
    <button
      className="toggle"
      role="switch"
      aria-checked={on}
      onClick={() =>
        id === "wide"
          ? select("驚き", !on)
          : set({
              [id]: !on,
              ...(id === "camera"
                ? { eyeFollow: false }
                : id === "eyeFollow"
                  ? { camera: false }
                  : {}),
            })
      }
    >
      {label}
      <i />
    </button>
  );
}
const labels = [
  "閉眼",
  "上まぶた ↑",
  "上まぶた ↓",
  "眉全体 ↑",
  "眉全体 ↓",
  "眉頭 ↑",
  "眉尻 ↑",
];
function MorphList({ brows }: { brows: boolean }) {
  const values = useStudio((p) => p.morphs);
  return sides.map((s, i) => (
    <div key={s} className="side">
      <h4>
        {i ? "右" : "左"} · {s}
      </h4>
      {keys.map((k, j) => {
        if (j >= 3 !== brows) return null;
        const key = k + s;
        return (
          <Range
            key={key}
            label={labels[j] + " " + s[0]}
            value={values[key]}
            change={(v) => {
              const next = { ...values, [key]: v };
              if (k === "lidDown" || k === "lidUp")
                next[(k === "lidUp" ? "lidDown" : "lidUp") + s] = 0;
              if (k === "browLower")
                next["browRaise" + s] = next["browInnerUp" + s] = 0;
              if (k === "browRaise" || k === "browInnerUp")
                next["browLower" + s] = 0;
              set({ preset: null, morphs: next });
            }}
          />
        );
      })}
    </div>
  ));
}
const mouthLabels = [
  "口の開閉",
  "口角 ↑ L",
  "口角 ↑ R",
  "口角 ↓ L",
  "口角 ↓ R",
  "横に広げる",
  "すぼめる",
];
function Mouth() {
  const { available, morphs, link } = useStudio();
  const count = mouth.filter((k) => available.includes(k)).length;
  if (!count)
    return (
      <div className="flex justify-between py-3 text-sm text-gray-400">
        口・顎{" "}
        <small>
          {available.length ? "非対応 · 14モーフ版" : "モデル未選択"}
        </small>
      </div>
    );
  return (
    <details>
      <summary>
        口・顎<span>{count}</span>
        <ChevronDown />
      </summary>
      {count === 7 && (
        <button
          className="toggle"
          role="switch"
          aria-checked={link}
          onClick={() => set({ link: !link })}
        >
          左右の口角を連動
          <i />
        </button>
      )}
      {mouth.map(
        (name, i) =>
          available.includes(name) && (
            <Range
              key={name}
              label={mouthLabels[i]}
              value={morphs[name]}
              change={(v) => {
                const next = { ...morphs };
                const change = (index: number) => {
                  next[mouth[index]] = v;
                  const opposite = [-1, 3, 4, 1, 2, 6, 5][index];
                  if (opposite >= 0) next[mouth[opposite]] = 0;
                };
                change(i);
                if (link && count === 7 && i >= 1 && i <= 4)
                  change(i % 2 ? i + 1 : i - 1);
                set({ preset: null, morphs: next });
              }}
            />
          ),
      )}
      <small>笑顔に応じて横幅・すぼめを制限します。</small>
      {morphs.jawOpen >= 0.8 && (
        <p className="text-xs text-amber-300 py-2">
          可動域の検証中 · 口元の折れに注意
        </p>
      )}
    </details>
  );
}
const faces = [
  "M7 16h10",
  "M10 17a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
  "M6 7l4 2m4 0 4-2M8 18q4-4 8 0",
  "M6 9l4-2m4 0 4 2M8 17q3-3 8 0",
  "M13 7q3-3 5 0M7 17l9-1",
  "M6 9h4m4 0h4M9 16h6",
  "M6 12q2 2 4 0m4 0q2 2 4 0M10 17h4",
  "M7 15q5 6 10 0",
  "M6 10q2-3 4 0m4 0q2-3 4 0M7 14h10q-5 10-10 0Z",
  "M13 7l5 1M8 17q7 1 9-3",
  "M6 11h4m4 0h4M10 16a2 3 0 1 0 4 0a2 3 0 1 0-4 0",
];
function Expressions() {
  const p = useStudio();
  return (
    <>
      <section>
        <h3>
          <ScanFace />
          表情プリセット
        </h3>
        <div className="grid grid-cols-4 gap-2">
          {(Object.keys(presets) as Expression[]).map((name, i) => (
            <button
              key={name}
              className="face"
              aria-pressed={p.preset === name}
              onClick={() => select(name)}
            >
              <svg
                width="26"
                height="26"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.6"
                strokeLinecap="round"
              >
                <circle cx="12" cy="12" r="10" />
                {![6, 8, 10].includes(i) && <path d="M8 11v1m8-1v1" />}
                <path d={faces[i]} />
              </svg>
              {name}
            </button>
          ))}
        </div>
        {p.preset === "あくび" && (
          <Button className="mt-3 w-full" onClick={playYawn}>
            あくびを再生
          </Button>
        )}
        {p.preset === "驚き" && (
          <Toggle id="wide" label="目を見開く（lidUp 0.45）" />
        )}
      </section>
      <section>
        <h3>
          <Eye />
          まばたき
        </h3>
        <Toggle id="auto" label="自動まばたき" />
        <Slider
          id="duration"
          label="閉じて開く"
          min={140}
          max={800}
          step={10}
          unit=" ms"
        />
        <div className="flex gap-2 mt-3">
          {(["Both", ...sides] as (Side | "Both")[]).map((side, i) => (
            <Button
              key={side}
              className="flex-1 px-1"
              onClick={() => set({ trigger: { side, id: p.trigger.id + 1 } })}
            >
              {["両目", "左ウインク", "右ウインク"][i]}
            </Button>
          ))}
        </div>
      </section>
      <section>
        <h3>
          <ChevronsUp />
          モーフ調整 <small>キャラクター基準</small>
        </h3>
        {["まぶた", "眉"].map((n, i) => (
          <details key={n}>
            <summary>
              {n}
              <span>{i ? 8 : 6}</span>
              <ChevronDown />
            </summary>
            <MorphList brows={!!i} />
          </details>
        ))}
        <Mouth />
      </section>
    </>
  );
}
function Motion() {
  return (
    <>
      <section>
        <h3>頭部の回転</h3>
        <Toggle id="headFollow" label="頭部のカーソル追従" />
        <Slider id="yaw" label="左右" min={-180} max={180} step={1} unit="°" />
        <Slider id="pitch" label="上下" min={-35} max={35} step={1} unit="°" />
      </section>
      <section>
        <h3>視線</h3>
        <Toggle id="eyeFollow" label="視線のカーソル追従" />
        <Toggle id="camera" label="カメラ注視" />
        <Toggle id="lidFollow" label="まぶたの視線追従" />
        <Slider id="gain" label="ゲイン" min={0.5} max={1} step={0.05} />
        {sides.map((s, i) => (
          <div key={s} className="side">
            <h4>
              {i ? "右目" : "左目"} · {s}
            </h4>
            <Slider
              id={`${s}X`}
              label={s + " X"}
              min={-30}
              max={30}
              step={1}
              unit="°"
            />
            <Slider
              id={`${s}Y`}
              label={s + " Y"}
              min={-18}
              max={18}
              step={1}
              unit="°"
            />
          </div>
        ))}
      </section>
    </>
  );
}
function Light() {
  const bg = useStudio((s) => s.bg);
  return (
    <>
      <section>
        <h3>
          表面粗さ <small>Roughness</small>
        </h3>
        <Slider id="skin" label="肌" />
        <Slider id="hair" label="髪" />
        <Slider id="eye" label="眼球" />
      </section>
      <section>
        <h3>照明と背景</h3>
        <Slider id="intensity" label="照明強度" max={6} />
        <Slider
          id="direction"
          label="光の方向"
          min={-180}
          max={180}
          step={1}
          unit="°"
        />
        <Slider id="env" label="環境反射" max={3} />
        <Slider id="exposure" label="露出" min={0.2} max={2} />
        <label className="flex items-center gap-3 mt-3">
          背景色<code className="ml-auto">{bg}</code>
          <input
            type="color"
            value={bg}
            onChange={(e) => set({ bg: e.target.value })}
          />
        </label>
      </section>
    </>
  );
}
export function Panel() {
  const [tab, go] = useState(0);
  return (
    <aside>
      <h2>
        <SlidersHorizontal />
        コントロール
      </h2>
      <nav>
        {[Smile, Move3d, Sun].map((Icon, i) => (
          <button key={i} aria-pressed={i === tab} onClick={() => go(i)}>
            <Icon />
            {["表情", "動き", "照明"][i]}
          </button>
        ))}
      </nav>
      <div key={tab} className="scroll">
        {[<Expressions />, <Motion />, <Light />][tab]}
      </div>
    </aside>
  );
}
