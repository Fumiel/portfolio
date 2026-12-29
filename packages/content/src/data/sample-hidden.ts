import { hidden, none, type Work } from "../schema.ts";

/** Must not appear anywhere: tests and check:dist look for these values. */
export const sampleHidden: Work = {
  id: "sample-hidden",
  kind: "project",
  audience: "private",
  title: hidden({ ja: "PRIVATE-TEST-work-title" }),
  summary: hidden({ ja: "PRIVATE-TEST-work-summary" }),
  status: hidden(),
  period: hidden(),
  team: none,
  role: hidden({ ja: "PRIVATE-TEST-work-role" }),
  technologies: hidden(["PRIVATE-TEST-work-technology"]),
  claims: [
    {
      id: "claim",
      subject: "self",
      stage: "implemented",
      text: hidden({ ja: "PRIVATE-TEST-work-claim" }),
      evidence: [],
    },
  ],
  background: hidden(),
  decisions: hidden(),
  failures: hidden(),
  evaluation: hidden(),
  limits: hidden(),
  next: hidden(),
  evidence: [],
  checked: hidden(),
};
