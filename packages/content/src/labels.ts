import type { Claim, Field, Stage, Status, Text } from "./schema.ts";

export const statusLabels: Record<Status, Text> = {
  planned: { ja: "予定", en: "Planned" },
  active: { ja: "進行中", en: "In progress" },
  completed: { ja: "完了", en: "Completed" },
  paused: { ja: "休止中", en: "Paused" },
};

export const affiliationLabels: Record<Status, Text> = {
  planned: { ja: "予定", en: "Planned" },
  active: { ja: "在籍中", en: "Current" },
  completed: { ja: "修了", en: "Completed" },
  paused: { ja: "休学・休職中", en: "On leave" },
};

export const stageLabels: Record<Stage, Text> = {
  implemented: { ja: "実装", en: "Implemented" },
  conducted: { ja: "実施", en: "Conducted" },
  verified: { ja: "検証済み", en: "Verified" },
  planned: { ja: "構想", en: "Planned" },
};

export const subjectLabels: Record<Claim["subject"], Text> = {
  self: { ja: "本人の担当", en: "Own contribution" },
  team: { ja: "チームの成果", en: "Team result" },
};

export const stateLabels: Record<Field<unknown>["state"], Text> = {
  confirmed: { ja: "確認済み", en: "Confirmed" },
  sample: { ja: "仮データ", en: "Sample data" },
  private: { ja: "非公開", en: "Not public" },
  missing: { ja: "未入力", en: "Not written yet" },
  none: { ja: "該当なし", en: "Not applicable" },
};
