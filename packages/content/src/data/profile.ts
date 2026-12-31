import { hidden, none, sample, type Profile } from "../schema.ts";

// Everything here is invented. See packages/content/README.md before
// replacing any of it with real information.
export const profile: Profile = {
  id: "person",
  name: sample({ ja: "見本 太郎", en: "Taro Mihon" }),
  handle: sample("mihon-taro（仮）"),
  headline: sample({
    ja: "架空のソフトウェア開発者・研究者",
    en: "Fictional software developer and researcher",
  }),
  summary: sample({
    ja: "表示を確認するための架空の人物です。文書を読み比べる道具と、人の指示を受けて動くプログラムに関心があるという設定です。",
    en: "A fictional person used to check the layout.",
  }),
  specialities: sample([
    { ja: "Webアプリケーション（仮）", en: "Web applications (sample)" },
    { ja: "ソフトウェアの評価（仮）", en: "Software evaluation (sample)" },
    { ja: "ロボット制御（仮）" },
  ]),
  portrait: sample({
    src: "/sample/portrait.svg",
    alt: { ja: "顔写真の代替画像", en: "Placeholder for a photo" },
  }),
  affiliations: [
    {
      id: "graduate-school",
      audience: "public",
      name: sample({
        ja: "架空大学大学院 見本研究科",
        en: "Graduate School of Samples, Fictional University",
      }),
      status: sample("planned"),
      period: sample({ from: "2031-04", to: "2033-03" }),
    },
    {
      id: "university",
      audience: "public",
      name: sample({
        ja: "架空大学 見本情報学部 情報システム見本学科 仮研究室",
        en: "Sample Laboratory, Department of Information, Fictional University",
      }),
      status: sample("active"),
      period: sample({ from: "2027-04", to: "2031-03" }),
    },
    {
      id: "private-affiliation",
      audience: "private",
      name: hidden({ ja: "PRIVATE-TEST-affiliation" }),
      status: none,
      period: none,
    },
  ],
  links: [
    {
      id: "github",
      audience: "public",
      label: { ja: "GitHub" },
      url: sample("https://example.com/github"),
    },
    {
      id: "x",
      audience: "public",
      label: { ja: "X" },
      url: sample("https://example.com/x"),
    },
    {
      id: "email",
      audience: "public",
      label: { ja: "メール", en: "Email" },
      url: sample("mailto:contact@example.com"),
    },
    {
      id: "resume-ja",
      audience: "public",
      label: { ja: "履歴書（日本語）", en: "Resume (Japanese)" },
      url: sample("/sample/resume-ja/"),
    },
    {
      id: "resume-en",
      audience: "public",
      label: { ja: "英文CV", en: "CV (English)" },
      url: hidden("PRIVATE-TEST-resume-en"),
    },
  ],
  featured: ["sample-agent-study", "sample-docs", "sample-robot"],
  checked: sample("2030-01-15"),
  note: "PRIVATE-TEST-profile-note",
};
