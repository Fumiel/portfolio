import { hidden, sample, type Work } from "../schema.ts";

export const sampleDocs: Work = {
  id: "sample-docs",
  kind: "project",
  audience: "public",
  title: sample({
    ja: "設計書チェック支援（仮）",
    en: "Design document checker (sample)",
  }),
  summary: sample({
    ja: "複数の設計書を見比べ、食い違いと未決定の項目を一覧にするという架空の開発です。",
    en: "A fictional tool that lists conflicts between design documents.",
  }),
  status: sample("completed"),
  period: sample({ from: "2029-06", to: "2030-01" }),
  team: sample({
    size: 3,
    composition: { ja: "企画1名、開発2名", en: "One planner, two developers" },
  }),
  role: sample({ ja: "画面と照合処理の開発", en: "UI and matching logic" }),
  technologies: sample(["TypeScript", "React", "PostgreSQL"]),
  claims: [
    {
      id: "matching",
      subject: "self",
      stage: "implemented",
      text: sample({
        ja: "項目名の表記の違いをそろえ、2つの設計書を照合する処理を作った（架空）。",
      }),
      evidence: ["code"],
    },
    {
      id: "screen",
      subject: "self",
      stage: "implemented",
      text: sample({
        ja: "食い違う箇所を並べて確認できる画面を設計し、実装した（架空）。",
      }),
      evidence: ["code"],
    },
    {
      id: "own-private",
      subject: "self",
      stage: "conducted",
      text: hidden({ ja: "PRIVATE-TEST-own-claim" }),
      evidence: ["customer"],
    },
    {
      id: "release",
      subject: "team",
      stage: "verified",
      text: sample({
        ja: "架空の設計書12組で、人が見つけた食い違い30件のうち24件を検出した。",
      }),
      evidence: ["slides"],
    },
    {
      id: "award",
      subject: "team",
      stage: "conducted",
      text: sample({ ja: "架空の発表会で試作品を展示した。" }),
      evidence: ["slides"],
    },
  ],
  background: sample({
    ja: "設計書が複数のファイルに分かれ、変更の反映漏れに気づきにくいという架空の課題設定です。",
  }),
  decisions: sample({
    ja: "自動で書き換えず、食い違いの提示までに留めた。どちらが正しいかは担当者にしか判断できないという想定です。",
  }),
  failures: sample({
    ja: "当初は完全に同じ項目名だけを比べ、多くを見落とした。表記をそろえる処理を加えたという架空の経緯です。",
  }),
  evaluation: sample({
    ja: "人が先に見つけた食い違いを正解とし、検出できた件数を数えたという想定です。",
  }),
  limits: sample({
    ja: "表の形が大きく異なる設計書は扱えない。検出できなかった6件の原因は一部しか分かっていない（架空）。",
  }),
  next: sample({ ja: "図の中の文字も照合の対象に加える（架空の計画）。" }),
  evidence: [
    {
      id: "code",
      audience: "public",
      title: sample({ ja: "ソースコード（仮）", en: "Source code (sample)" }),
      url: sample("https://example.com/docs/code"),
      language: "en",
    },
    {
      id: "slides",
      audience: "public",
      title: sample({ ja: "発表資料（仮）", en: "Slides (sample)" }),
      url: sample("https://example.com/docs/slides"),
      language: "ja",
    },
    {
      id: "customer",
      audience: "private",
      title: hidden({ ja: "PRIVATE-TEST-evidence-title" }),
      url: hidden("PRIVATE-TEST-evidence-url"),
      language: "ja",
    },
  ],
  checked: sample("2030-02-01"),
  note: "PRIVATE-TEST-work-note",
};
