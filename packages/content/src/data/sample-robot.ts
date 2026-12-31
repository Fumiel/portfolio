import { hidden, none, sample, type Work } from "../schema.ts";

export const sampleRobot: Work = {
  id: "sample-robot",
  kind: "project",
  audience: "public",
  title: sample({
    ja: "机の上を片付けるロボット（仮）",
    en: "Desk-tidying robot (sample)",
  }),
  summary: sample({
    ja: "カメラで物を見つけ、決めた場所へ運ぶロボットをチームで作ったという架空の開発です。",
  }),
  status: sample("paused"),
  period: sample({ from: "2028-09", to: "2029-03" }),
  team: sample({
    size: 5,
    composition: { ja: "認識2名、制御2名、評価1名" },
  }),
  role: sample({ ja: "評価と記録" }),
  technologies: sample(["Python", "ROS 2"]),
  claims: [
    {
      id: "test-plan",
      subject: "self",
      stage: "conducted",
      text: sample({
        ja: "成功と失敗の判定基準を決め、試行の記録をまとめた（架空）。",
      }),
      evidence: [],
    },
    {
      id: "moving",
      subject: "team",
      stage: "implemented",
      text: sample({
        ja: "3種類の物を見つけて箱へ運ぶ動作を作った（架空）。認識と制御はほかの担当者が開発した。",
      }),
      evidence: ["video"],
    },
  ],
  background: sample({
    ja: "物の置き場所が毎回変わる机の上で、同じ動作を繰り返せるかを試すという架空の課題設定です。",
  }),
  decisions: sample({
    ja: "扱う物を3種類に絞り、失敗の原因を切り分けやすくしたという想定です。",
  }),
  failures: hidden({ ja: "PRIVATE-TEST-failures" }),
  evaluation: sample({
    ja: "同じ配置で10回ずつ試し、箱に入った回数を数えたという想定です。",
  }),
  limits: sample({
    ja: "照明を変えた条件では試していない（架空）。",
  }),
  next: none,
  evidence: [
    {
      id: "video",
      audience: "public",
      title: sample({ ja: "動作の記録（仮）", en: "Recording (sample)" }),
      url: hidden("PRIVATE-TEST-video-url"),
      language: "ja",
    },
  ],
  checked: sample("2029-12-20"),
};
