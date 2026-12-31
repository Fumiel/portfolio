import { missing, none, sample, type Work } from "../schema.ts";

export const sampleAgentStudy: Work = {
  id: "sample-agent-study",
  kind: "research",
  audience: "public",
  title: sample({
    ja: "指示の出どころを見分けるプログラムの研究（仮）",
    en: "A study of where instructions come from (sample)",
  }),
  summary: sample({
    ja: "外部の文書に書かれた指示と利用者の指示を、プログラムが区別できるかを調べたという架空の研究です。",
  }),
  status: sample("active"),
  period: sample({ from: "2030-04", to: "ongoing" }),
  team: none,
  role: sample({ ja: "調査・設計・実装・評価" }),
  technologies: sample(["Python", "TypeScript"]),
  claims: [
    {
      id: "tool",
      subject: "self",
      stage: "implemented",
      text: sample({
        ja: "指示の出どころを記録する実験用プログラムを設計し、実装した（架空）。",
      }),
      evidence: ["report"],
    },
    {
      id: "trial",
      subject: "self",
      stage: "conducted",
      text: sample({
        ja: "架空の文書20件で予備実験を行った。結論を出せる件数ではない。",
      }),
      evidence: ["report"],
    },
    {
      id: "wider-trial",
      subject: "self",
      stage: "planned",
      text: sample({
        ja: "文書の種類を増やした本実験を行う（架空の計画）。",
      }),
      evidence: [],
    },
  ],
  background: sample({
    ja: "プログラムが外部の文書を読むとき、文中の命令を利用者の指示と取り違える場合がある、という架空の課題設定です。",
  }),
  decisions: sample({
    ja: "判定の正しさを人が確かめられるよう、結果だけでなく根拠にした文も残す構成を選んだという想定です。",
  }),
  failures: sample({
    ja: "最初の版は文書を短く分けすぎて前後の文脈を失った。段落単位に改めたという架空の経緯です。",
  }),
  evaluation: sample({
    ja: "人が付けた正解と判定を1件ずつ照合する方法を想定しています。",
  }),
  limits: sample({
    ja: "文書が20件と少なく、日本語だけを扱うため、ほかの条件で同じ結果になるかは分からない（架空）。",
  }),
  next: missing,
  evidence: [
    {
      id: "report",
      audience: "public",
      title: sample({ ja: "実験メモ（仮）", en: "Experiment notes (sample)" }),
      url: sample("https://example.com/agent-study/report"),
      language: "ja",
    },
  ],
  checked: sample("2030-01-15"),
};
