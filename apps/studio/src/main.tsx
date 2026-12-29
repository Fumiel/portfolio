import { createRoot } from "react-dom/client";
import { useRef, useState } from "react";
import {
  Box,
  FileBox,
  FolderOpen,
  RotateCcw,
  Minus,
  Plus,
  Activity,
  LockKeyhole,
  Axis3d,
  Focus,
} from "lucide-react";
import { loadModel, type Model } from "@portfolio/avatar/model";
import { Panel } from "./Panel";
import { Preview, type Metrics } from "./Preview";
import { front, reset, pointer, set, useStudio } from "./store";
import { Button } from "./ui/button";
import "./style.css";

function App() {
  const input = useRef<HTMLInputElement>(null);
  const [model, show] = useState<Model>();
  const [status, message] = useState("");
  const [busy, loading] = useState(false);
  const [metrics, report] = useState<Metrics>();
  const { zoom, bg } = useStudio();
  const stats = model?.stats;
  async function open(file?: File) {
    if (!file || busy) return;
    loading(true);
    message("");
    try {
      const next = await loadModel(file);
      if (import.meta.env.DEV && location.search === "?inspect")
        window.dispatchEvent(
          new CustomEvent("studio:loaded", { detail: next }),
        );
      show(next);
      report(undefined);
      reset(next.available);
    } catch (e) {
      message(e instanceof Error ? e.message : "読み込み失敗");
    } finally {
      loading(false);
    }
  }
  const pick = () => input.current?.click();
  return (
    <>
      <header>
        <div className="logo">
          <Box />
        </div>
        <h1>Avatar Studio</h1>
        <span className="local">
          <LockKeyhole />
          ローカル専用
        </span>
        <input
          hidden
          ref={input}
          type="file"
          accept=".glb"
          onChange={(e) => {
            open(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        <Button
          className="ml-auto"
          title="リセット"
          onClick={() => {
            reset();
          }}
        >
          <RotateCcw />
          <span className="reset">リセット</span>
        </Button>
        <Button className="primary" disabled={busy} onClick={pick}>
          <FolderOpen />
          {busy ? "読み込み中" : "GLB を開く"}
        </Button>
      </header>
      <main>
        <div
          className="stage"
          style={{ backgroundColor: bg }}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            open(e.dataTransfer.files[0]);
          }}
          onPointerMove={(e) => {
            const b = e.currentTarget.getBoundingClientRect();
            pointer.x = ((e.clientX - b.left) * 2) / b.width - 1;
            pointer.y = 1 - ((e.clientY - b.top) * 2) / b.height;
          }}
          onPointerLeave={() => {
            pointer.x = pointer.y = 0;
          }}
        >
          <div className="gridbg" />
          <div className="filename">
            <FileBox />
            {stats?.name ?? "モデル未選択"}
          </div>
          <span className={"badge " + (stats ? "live" : "")}>
            <i />
            {stats ? "LIVE" : "STANDBY"}
          </span>
          {model ? (
            <Preview model={model} report={report} />
          ) : (
            <button className="empty" onClick={pick}>
              <svg
                width="114"
                height="126"
                viewBox="0 0 100 110"
                fill="none"
                stroke="currentColor"
                strokeLinejoin="round"
              >
                <path
                  fill="#24433f"
                  fillOpacity=".45"
                  d="M50 5L79 15 91 38 83 76 62 98 50 104 38 98 17 76 9 38 21 15Z"
                />
                <path d="M50 5L28 30 9 38 28 61 17 76 41 83 50 104 59 83 83 76 72 61 91 38 72 30 50 5V45L28 30 21 15M79 15L72 30 50 45 42 66 50 71 58 66 50 45 72 61 59 83H41L28 61 50 45M28 30V61L42 66 41 83M72 30V61L58 66 59 83" />
              </svg>
              <strong>GLB をドロップ</strong>
              <span>またはクリックしてファイルを選択</span>
            </button>
          )}
          {status && <div role="alert">{status}</div>}
          <div className="bar">
            <Button
              title="縮小"
              disabled={zoom <= 0.6}
              onClick={() => set({ zoom: Math.round(zoom * 10 - 1) / 10 })}
            >
              <Minus />
            </Button>
            <button title="表示を合わせる" onClick={() => set({ zoom: 1 })}>
              {Math.round(zoom * 100)}%
            </button>
            <Button
              title="拡大"
              disabled={zoom >= 2}
              onClick={() => set({ zoom: Math.round(zoom * 10 + 1) / 10 })}
            >
              <Plus />
            </Button>
            <b />
            <Button title="正面に戻して追従を停止" onClick={front}>
              <Focus />
              正面
            </Button>
          </div>
          <Axis3d className="axis" />
        </div>
        <Panel />
      </main>
      <footer>
        <Activity />
        {[
          ["FPS", metrics?.fps.toFixed(1)],
          ["Frame", metrics && metrics.ms.toFixed(1) + " ms"],
          [
            "Triangles",
            (metrics?.triangles ?? stats?.triangles)?.toLocaleString(),
          ],
          ["Vertices", stats?.vertices.toLocaleString()],
          ["Draw calls", metrics?.calls],
          ["GLB", stats && (stats.bytes / 1e6).toFixed(2) + " MB"],
          ["Load", stats && Math.round(stats.ms) + " ms"],
          [
            "First frame",
            stats?.firstFrame
              ? Math.round(stats.firstFrame) + " ms"
              : undefined,
          ],
        ].map(([k, v]) => (
          <div key={k}>
            {k}
            <code>{v ?? "—"}</code>
          </div>
        ))}
      </footer>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
