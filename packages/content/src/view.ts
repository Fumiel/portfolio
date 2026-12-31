// The only way from the source data to a page or file. Every public property
// is copied by name, so anything added to the source stays in until listed.
import type {
  Affiliation,
  Claim,
  Content,
  Evidence,
  Field,
  Link,
  Locale,
  Profile,
  Text,
  Work,
} from "./schema.ts";

export type Shown<T> =
  | { state: "confirmed" | "sample"; value: T }
  | { state: "private" | "missing" | "none" };

type Public<T> = {
  [K in keyof T]: T[K] extends Field<infer V> ? Shown<V> : T[K];
};

export type PublicEvidence = Public<Omit<Evidence, "audience">>;
export type PublicClaim = Public<Claim>;
export type PublicWork = Public<
  Omit<Work, "audience" | "note" | "claims" | "evidence">
> & { path: string; claims: PublicClaim[]; evidence: PublicEvidence[] };
export type PublicProfile = Public<
  Omit<Profile, "note" | "affiliations" | "links" | "featured">
> & {
  affiliations: Public<Omit<Affiliation, "audience">>[];
  links: Public<Omit<Link, "audience">>[];
};
export type PublicContent = {
  profile: PublicProfile;
  /** Featured works first, in the order chosen in the profile. */
  works: PublicWork[];
};

function show<T>(field: Field<T>): Shown<T> {
  return field.state === "confirmed" || field.state === "sample"
    ? { state: field.state, value: field.value }
    : { state: field.state };
}

/** Checks use this too, so that they judge what is really published. */
export const isPublic = (item: { audience: string }) =>
  item.audience === "public";

export const workPath = (work: Pick<Work, "id" | "kind">) =>
  `/${work.kind === "research" ? "research" : "projects"}/${work.id}/`;

function publicWork(work: Work): PublicWork {
  const evidence = work.evidence.filter(isPublic);
  const known = new Set(evidence.map((e) => e.id));
  return {
    id: work.id,
    kind: work.kind,
    path: workPath(work),
    title: show(work.title),
    summary: show(work.summary),
    status: show(work.status),
    period: show(work.period),
    team: show(work.team),
    role: show(work.role),
    technologies: show(work.technologies),
    claims: work.claims.map((c) => ({
      id: c.id,
      subject: c.subject,
      stage: c.stage,
      text: show(c.text),
      evidence: c.evidence.filter((id) => known.has(id)),
    })),
    background: show(work.background),
    decisions: show(work.decisions),
    failures: show(work.failures),
    evaluation: show(work.evaluation),
    limits: show(work.limits),
    next: show(work.next),
    evidence: evidence.map((e) => ({
      id: e.id,
      title: show(e.title),
      url: show(e.url),
      language: e.language,
    })),
    checked: show(work.checked),
  };
}

export function publicContent({ profile, works }: Content): PublicContent {
  const rank = (work: Work) => {
    const index = profile.featured.indexOf(work.id);
    return index < 0 ? profile.featured.length : index;
  };
  return {
    profile: {
      id: profile.id,
      name: show(profile.name),
      handle: show(profile.handle),
      headline: show(profile.headline),
      summary: show(profile.summary),
      specialities: show(profile.specialities),
      portrait: show(profile.portrait),
      affiliations: profile.affiliations.filter(isPublic).map((a) => ({
        id: a.id,
        name: show(a.name),
        status: show(a.status),
        period: show(a.period),
      })),
      links: profile.links.filter(isPublic).map((l) => ({
        id: l.id,
        label: l.label,
        url: show(l.url),
      })),
      checked: show(profile.checked),
    },
    works: works
      .filter(isPublic)
      .sort((a, b) => rank(a) - rank(b))
      .map(publicWork),
  };
}

export const claimsBy = (work: PublicWork, subject: Claim["subject"]) =>
  work.claims.filter((c) => c.subject === subject);

/** The part the Experience needs. IDs and paths match the Index. */
export const experienceContent = ({ profile, works }: PublicContent) => ({
  name: profile.name,
  headline: profile.headline,
  summary: profile.summary,
  specialities: profile.specialities,
  portrait: profile.portrait,
  links: profile.links,
  works: works.map((work) => ({
    id: work.id,
    kind: work.kind,
    path: work.path,
    title: work.title,
    summary: work.summary,
    own: claimsBy(work, "self"),
    team: claimsBy(work, "team"),
  })),
});
export type ExperienceContent = ReturnType<typeof experienceContent>;

/** Falls back to Japanese and says so, so that a page can set `lang`. */
export const inLocale = (text: Text, locale: Locale) =>
  locale === "en" && text.en
    ? { lang: "en" as const, value: text.en }
    : { lang: "ja" as const, value: text.ja };
