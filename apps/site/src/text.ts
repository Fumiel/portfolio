// Turns structured facts into text while keeping their state.
import {
  affiliationLabels,
  statusLabels,
  type Period,
  type Shown,
  type Status,
  type Text,
} from "@portfolio/content";

const map = <T>(field: Shown<T>, text: (value: T) => string): Shown<Text> =>
  "value" in field
    ? { state: field.state, value: { ja: text(field.value) } }
    : field;

const month = (value: string) => {
  const [year, number] = value.split("-");
  return `${year}年${Number(number)}月`;
};

export const plainText = (field: Shown<string>) => map(field, (v) => v);
export const listText = (field: Shown<string[]>) =>
  map(field, (v) => v.join("、"));
export const statusText = (field: Shown<Status>) =>
  map(field, (v) => statusLabels[v].ja);
export const affiliationText = (field: Shown<Status>) =>
  map(field, (v) => affiliationLabels[v].ja);
export const periodText = (field: Shown<Period>) =>
  map(
    field,
    ({ from, to }) =>
      `${month(from)}〜${to === "ongoing" ? "継続中" : month(to)}`,
  );
export const teamText = (field: Shown<{ size: number; composition: Text }>) =>
  map(field, (v) => `${v.size}名（${v.composition.ja}）`);

/** For places without markup, such as the page title. */
export const bare = (field: Shown<Text>, fallback = "") =>
  "value" in field ? field.value.ja : fallback;
