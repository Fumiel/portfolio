// The shape of everything the site says about a person and their work.
// Node runs these files directly, so only erasable TypeScript is allowed.

export type Locale = "ja" | "en";

/** Japanese comes first. English is added to the same item, never as a copy. */
export type Text = { ja: string; en?: string };

/** YYYY-MM */
export type Month = string;
/** YYYY-MM-DD */
export type Day = string;

export type Field<T> =
  /** Checked by the person it describes and cleared for publication. */
  | { state: "confirmed"; value: T }
  /** Invented for development. Blocks a release. */
  | { state: "sample"; value: T }
  /** Exists but is not published. A value never leaves this package. */
  | { state: "private"; value?: T }
  /** Not written yet. Never means "there is none". Blocks a release. */
  | { state: "missing" }
  /** Checked, and there is nothing to state. */
  | { state: "none" };

export const confirmed = <T>(value: T): Field<T> => ({
  state: "confirmed",
  value,
});
export const sample = <T>(value: T): Field<T> => ({ state: "sample", value });
export const hidden = <T>(value?: T): Field<T> => ({ state: "private", value });
export const missing: Field<never> = { state: "missing" };
export const none: Field<never> = { state: "none" };

/** A private item disappears completely, including the fact that it exists. */
export type Audience = "public" | "private";

export type Period = { from: Month; to: Month | "ongoing" };

export type Status = "planned" | "active" | "completed" | "paused";

/** What kind of statement a claim is, so that plans never read as results. */
export type Stage = "implemented" | "conducted" | "verified" | "planned";

export type Claim = {
  id: string;
  /** Whose achievement this is. */
  subject: "self" | "team";
  stage: Stage;
  text: Field<Text>;
  /** IDs of evidence in the same work. */
  evidence: string[];
};

export type Evidence = {
  id: string;
  audience: Audience;
  title: Field<Text>;
  url: Field<string>;
  language: Locale;
};

export type Team = { size: number; composition: Text };

export type Work = {
  /** Shared by every language and output, and part of the URL. */
  id: string;
  kind: "research" | "project";
  audience: Audience;
  title: Field<Text>;
  summary: Field<Text>;
  status: Field<Status>;
  period: Field<Period>;
  /** `none` means the work was done alone. */
  team: Field<Team>;
  role: Field<Text>;
  technologies: Field<string[]>;
  claims: Claim[];
  background: Field<Text>;
  decisions: Field<Text>;
  failures: Field<Text>;
  evaluation: Field<Text>;
  limits: Field<Text>;
  next: Field<Text>;
  evidence: Evidence[];
  /** The day the facts were checked, not the day of the build. */
  checked: Field<Day>;
  /** For editors only. */
  note?: string;
};

export type Affiliation = {
  id: string;
  audience: Audience;
  name: Field<Text>;
  status: Field<Status>;
  period: Field<Period>;
};

export type Link = {
  id: "github" | "x" | "email" | "resume-ja" | "resume-en";
  audience: Audience;
  label: Text;
  url: Field<string>;
};

export type Profile = {
  id: string;
  name: Field<Text>;
  handle: Field<string>;
  headline: Field<Text>;
  summary: Field<Text>;
  specialities: Field<Text[]>;
  /** A photo of the person. The 3D character's photo is a separate thing. */
  portrait: Field<{ src: string; alt: Text }>;
  affiliations: Affiliation[];
  links: Link[];
  /** Work IDs in the order they are introduced. */
  featured: string[];
  checked: Field<Day>;
  note?: string;
};

export type Content = { profile: Profile; works: Work[] };
