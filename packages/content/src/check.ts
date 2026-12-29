import type { Content, Field, Work } from "./schema.ts";

/** Fictional private values start with this. Outputs are searched for it. */
export const privateMarker = "PRIVATE-TEST-";

/** Wording that only sample data uses, in case it is marked as confirmed. */
export const sampleWording =
  /（仮）|架空|見本|example\.(com|org|net)|\/sample\//;

type Found = { path: string; field: Field<unknown> };

const states = ["confirmed", "sample", "private", "missing", "none"];
const isField = (value: object): value is Field<unknown> =>
  "state" in value && states.includes(String(value.state));

function fields(value: unknown, path: string): Found[] {
  if (typeof value !== "object" || value === null) return [];
  if (isField(value)) return [{ path, field: value }];
  return Object.entries(value).flatMap(([key, child]) => {
    const id = Array.isArray(value) && (child as { id?: unknown } | null)?.id;
    return fields(child, `${path}.${typeof id === "string" ? id : key}`);
  });
}

function strings(value: unknown): string[] {
  if (typeof value === "string") return [value];
  if (typeof value !== "object" || value === null) return [];
  return Object.values(value).flatMap(strings);
}

const valueOf = <T>(field: Field<T>) =>
  "value" in field ? field.value : undefined;

const month = /^\d{4}-(0[1-9]|1[0-2])$/;
const isDay = (day: string) =>
  /^\d{4}-\d{2}-\d{2}$/.test(day) &&
  !Number.isNaN(Date.parse(day)) &&
  new Date(day).toISOString().startsWith(day);

function repeated(ids: string[], path: string) {
  return ids
    .filter((id, i) => ids.indexOf(id) !== i)
    .map((id) => `${path}: ID "${id}" is used twice`);
}

function workProblems(work: Work): string[] {
  const problems = [
    ...repeated(
      work.claims.map((c) => c.id),
      work.id,
    ),
    ...repeated(
      work.evidence.map((e) => e.id),
      work.id,
    ),
  ];
  const say = (text: string) => problems.push(`${work.id}: ${text}`);
  if (!work.claims.some((c) => c.subject === "self"))
    say("the person's own contribution is not stated");
  for (const claim of work.claims) {
    if (claim.subject === "team" && work.team.state === "none")
      say(`${claim.id} is a team result, but the work has no team`);
    if (claim.stage === "verified" && !claim.evidence.length)
      say(`${claim.id} is verified, but has no evidence`);
    for (const id of claim.evidence)
      if (!work.evidence.some((e) => e.id === id))
        say(`${claim.id} refers to unknown evidence "${id}"`);
  }
  return problems;
}

/** Mistakes that make the data wrong at any time. Every build stops on them. */
export function contentProblems({ profile, works }: Content): string[] {
  const problems = [
    ...repeated(
      works.map((w) => w.id),
      "works",
    ),
    ...repeated(profile.featured, "featured"),
    ...works.flatMap(workProblems),
  ];
  for (const { id } of works)
    if (!/^[a-z0-9]+(-[a-z0-9]+)*$/.test(id))
      problems.push(`${id}: the ID cannot be used in a URL`);
  for (const id of profile.featured)
    if (works.find((w) => w.id === id)?.audience !== "public")
      problems.push(`featured: "${id}" is not a public work`);
  for (const { path, field } of fields({ profile, works }, "content")) {
    const value = valueOf(field);
    const texts = strings(value);
    // This repository is public, so real private values cannot be kept here.
    if (
      field.state === "private" &&
      texts.some((t) => !t.startsWith(privateMarker))
    )
      problems.push(`${path}: a private value must not be in the repository`);
    if (field.state !== "confirmed" && field.state !== "sample") continue;
    if (texts.some((t) => !t.trim())) problems.push(`${path}: is empty`);
    if (JSON.stringify(value).includes(privateMarker))
      problems.push(`${path}: a private value is marked as ${field.state}`);
    if (path.endsWith(".checked") && !isDay(String(value)))
      problems.push(`${path}: "${value}" is not a date`);
    if (path.endsWith(".period")) {
      const { from, to } = value as { from: string; to: string };
      if (!month.test(from) || (to !== "ongoing" && !month.test(to)))
        problems.push(`${path}: use YYYY-MM`);
      else if (to < from) problems.push(`${path}: ends before it starts`);
    }
    if (path.endsWith(".url")) {
      const url = String(value);
      if (!/^(https:\/\/|mailto:|\/(?!\/))/.test(url))
        problems.push(`${path}: "${url}" is not a public link`);
      // Real addresses must not hide among the sample data.
      if (
        field.state === "sample" &&
        !/^(https:\/\/example\.com\/|mailto:[^@]+@example\.com$|\/sample\/)/.test(
          url,
        )
      )
        problems.push(`${path}: sample links must use example.com or /sample/`);
    }
  }
  return problems;
}

/** What is left to do before this data may be published. */
export function releaseProblems({ profile, works }: Content): string[] {
  const visible = (item: { audience: string }) => item.audience === "public";
  const published = works
    .filter(visible)
    .map((w) => ({ ...w, evidence: w.evidence.filter(visible) }));
  const problems = published
    .filter((w) => w.id.startsWith("sample-"))
    .map((w) => `${w.id}: is a sample ID`);
  const found = fields(
    {
      profile: {
        ...profile,
        affiliations: profile.affiliations.filter(visible),
        links: profile.links.filter(visible),
      },
      works: published,
    },
    "content",
  );
  for (const { path, field } of found) {
    if (field.state === "sample") problems.push(`${path}: is sample data`);
    if (field.state === "missing") problems.push(`${path}: is not written yet`);
    if (
      field.state === "confirmed" &&
      strings(field.value).some((t) => sampleWording.test(t))
    )
      problems.push(`${path}: is confirmed, but reads like sample data`);
  }
  return problems;
}
