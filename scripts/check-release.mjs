// Fails while the content still has sample data or unwritten items.
import {
  contentProblems,
  releaseProblems,
} from "../packages/content/src/check.ts";
import { source } from "../packages/content/src/source.ts";

const problems = [...contentProblems(source), ...releaseProblems(source)];
if (problems.length) {
  console.error(problems.join("\n"));
  console.error(`\nNot ready for release: ${problems.length} problems`);
  process.exit(1);
}
console.log("content: ready for release");
