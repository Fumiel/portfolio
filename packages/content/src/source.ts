// The unfiltered data. Only checks and tests may import this file; pages use
// the package entry, which has already removed everything private.
import { profile } from "./data/profile.ts";
import { sampleAgentStudy } from "./data/sample-agent-study.ts";
import { sampleDocs } from "./data/sample-docs.ts";
import { sampleHidden } from "./data/sample-hidden.ts";
import { sampleRobot } from "./data/sample-robot.ts";
import type { Content } from "./schema.ts";

export const source: Content = {
  profile,
  works: [sampleAgentStudy, sampleDocs, sampleRobot, sampleHidden],
};
