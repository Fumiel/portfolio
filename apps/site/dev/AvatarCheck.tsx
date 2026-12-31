import { useEffect, useRef, useState } from "react";
import { useFrame } from "@react-three/fiber";
import type { Model } from "@portfolio/avatar/model";
import {
  expression,
  presets,
  type Expression,
} from "@portfolio/avatar/presets";
import { defaults, type Settings } from "@portfolio/avatar/settings";
import { fileSource, type ModelSource } from "@portfolio/avatar/source";
import { useModel } from "@portfolio/avatar/useModel";
import { placeholderSource } from "@portfolio/avatar/testing/placeholder-glb";
import { HeadStage } from "../src/head/HeadStage";
import { forgetModel, storedModel, storeModel } from "./stored-model";

const kinds = {
  placeholder: "代替形状",
  local: "ローカルの実モデル",
  remote: "配信モデル",
};
const pointer = { x: 0, y: 0 };

type Request = { file?: File; source: ModelSource };
const request = (file?: File): Request => ({
  file,
  source: file ? fileSource(file) : placeholderSource(),
});
// The real model loads in a moment; this leaves time to look and to cancel.
const delayed = (source: ModelSource): ModelSource => ({
  ...source,
  read: async (signal) => {
    await new Promise((done) => setTimeout(done, 3000));
    signal?.throwIfAborted();
    return source.read(signal);
  },
});

function Probe({ model, show }: { model: Model; show: (v: string[]) => void }) {
  const last = useRef("");
  useFrame(({ gl }) => {
    const part = model.parts[0];
    const index = part.morphTargetDictionary!.jawOpen;
    const { geometries, textures } = gl.info.memory;
    const next = [
      index === undefined
        ? "非対応"
        : part.morphTargetInfluences![index].toFixed(2),
      `geometry ${geometries} / texture ${textures}`,
    ];
    if (last.current === next.join()) return;
    last.current = next.join();
    show(next);
  });
  return null;
}

function Screen({
  request: { source, file },
  reload,
  report,
}: {
  request: Request;
  reload: () => void;
  report: (e: unknown) => void;
}) {
  const { state, session, supported } = useModel(source);
  const [name, setName] = useState<Expression>("通常");
  const [[weight, memory], show] = useState<string[]>(["—", "—"]);
  const settings = useRef<Settings>(defaults);
  const { phase, model, error } = state;
  const ready = phase === "ready" && state.source === source;
  useEffect(() => {
    // Only a file that passed every check is kept.
    if (ready && file) storeModel(file).catch(report);
  }, [ready, file, report]);
  const shown = state.source && kinds[state.source.kind];
  return (
    <>
      <p
        role="status"
        data-phase={supported ? phase : "unsupported"}
        data-kind={state.source?.kind}
      >
        {supported
          ? {
              idle: "停止中",
              loading: "読み込み中",
              ready: "表示中",
              error: "読み込み失敗",
            }[phase]
          : "WebGL 2 を使えません"}
        {shown && `｜${shown}（${model!.stats.name}）`}
        {model && !model.available.includes("jawOpen") && "｜口・顎は非対応"}
      </p>
      {error && <p role="alert">{error.message}</p>}
      <p>
        <button disabled={phase !== "loading"} onClick={session.cancel}>
          読み込みを中止
        </button>
        <button onClick={reload}>読み直す</button>
      </p>
      <p>
        {(Object.keys(presets) as Expression[]).map((key) => (
          <button
            key={key}
            aria-pressed={key === name}
            onClick={() => {
              settings.current = {
                ...defaults,
                morphs: expression(key, true),
              };
              setName(key);
            }}
          >
            {key}
          </button>
        ))}
      </p>
      <p>
        口の開き（jawOpen）: <code aria-label="口の開き">{weight}</code>
        ｜描画資源: <code aria-label="描画資源">{memory}</code>
      </p>
      <div
        onPointerMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          pointer.x = ((e.clientX - box.left) * 2) / box.width - 1;
          pointer.y = 1 - ((e.clientY - box.top) * 2) / box.height;
        }}
        onPointerLeave={() => {
          pointer.x = pointer.y = 0;
        }}
      >
        <HeadStage
          state={state}
          session={session}
          pointer={pointer}
          getSettings={() => settings.current}
          style={{ height: 420 }}
        >
          {model && <Probe key={model.scene.uuid} model={model} show={show} />}
        </HeadStage>
      </div>
    </>
  );
}

export function AvatarCheck() {
  const [current, setCurrent] = useState<Request>();
  const [slow, setSlow] = useState(false);
  const [open, setOpen] = useState(true);
  const [problem, setProblem] = useState("");
  const [report] = useState(() => (e: unknown) => {
    setProblem("ブラウザ内の保存を使えません: " + String(e));
  });
  const start = (file?: File) => {
    const next = request(file);
    setCurrent(slow ? { file, source: delayed(next.source) } : next);
  };
  useEffect(() => {
    let live = true;
    const begin = (file?: File) => {
      // A file picked in the meantime comes first.
      if (live) setCurrent((picked) => picked ?? request(file));
    };
    storedModel().then(begin, (e) => {
      report(e);
      begin();
    });
    return () => {
      live = false;
    };
  }, [report]);
  return (
    <>
      <p>
        <label>
          実モデルを選ぶ{" "}
          <input
            type="file"
            accept=".glb"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) start(file);
              e.target.value = "";
            }}
          />
        </label>
        <button
          onClick={() => {
            forgetModel().catch(report);
            start();
          }}
        >
          保存を消して代替形状に戻す
        </button>
      </p>
      <p>
        <label>
          <input
            type="checkbox"
            checked={slow}
            onChange={(e) => setSlow(e.target.checked)}
          />
          次の読み込みを3秒遅らせる
        </label>
        <button onClick={() => setOpen(!open)}>
          {open ? "本文だけの画面へ移る" : "頭部のある画面へ戻る"}
        </button>
      </p>
      {problem && <p role="alert">{problem}</p>}
      {open && current && (
        <Screen
          request={current}
          reload={() => start(current.file)}
          report={report}
        />
      )}
    </>
  );
}
