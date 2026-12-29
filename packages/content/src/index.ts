import { contentProblems } from "./check.ts";
import { source } from "./source.ts";
import { experienceContent, publicContent } from "./view.ts";

const problems = contentProblems(source);
if (problems.length)
  throw new Error("packages/content:\n" + problems.join("\n"));

/** Everything that may be published, for the Index, details and exports. */
export const content = publicContent(source);
/** The same items, reduced to what the Experience shows. */
export const experience = experienceContent(content);

export * from "./labels.ts";
export { claimsBy, inLocale } from "./view.ts";
export type {
  ExperienceContent,
  PublicClaim,
  PublicContent,
  PublicEvidence,
  PublicProfile,
  PublicWork,
  Shown,
} from "./view.ts";
export type { Locale, Period, Status, Text } from "./schema.ts";
