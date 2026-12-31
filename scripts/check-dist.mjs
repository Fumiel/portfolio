// Checks the built apps: no private assets or local paths in either, and no
// Studio or development code in the site. Run after `pnpm build`.
// With --release it checks only the site and also refuses sample data.
import { readdirSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { extname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { privateMarker, sampleWording } from "../packages/content/src/check.ts";

const root = fileURLToPath(new URL("..", import.meta.url));
const privateFile = /\.(glb|gltf|blend\d*|webm|mp4)$/i;
const home = homedir();
const release = process.argv.includes("--release");
const everywhere = [
  privateMarker,
  "portfolio-assets",
  home,
  home.replaceAll("\\", "/"),
  home.replaceAll("\\", "\\\\"),
];
const siteOnly = [
  "Avatar Studio",
  "studio:loaded",
  "--mint",
  "/dev/avatar",
  "portfolio-dev-model",
  "portfolio-placeholder",
];

const textFile = new Set(
  ".html .js .mjs .css .json .md .txt .xml .svg".split(" "),
);

const problems = [];
for (const app of release ? ["site"] : ["studio", "site"]) {
  const dist = join(root, "apps", app, "dist");
  const files = readdirSync(dist, { recursive: true, withFileTypes: true })
    .filter((f) => f.isFile())
    .map((f) => join(f.parentPath, f.name));
  if (!files.some((f) => f.endsWith("index.html")))
    problems.push(`${dist}: index.html is missing`);
  for (const file of files) {
    if (privateFile.test(file)) problems.push(`${file}: private file type`);
    if (release && /[\\/]dist[\\/]sample[\\/]/.test(file))
      problems.push(`${file}: sample file`);
    if (!textFile.has(extname(file))) continue;
    const text = readFileSync(file, "utf8");
    for (const word of app === "site"
      ? [...everywhere, ...siteOnly]
      : everywhere)
      if (text.includes(word)) problems.push(`${file}: contains "${word}"`);
    const wording = release && /仮データ|data-state="sample"/.exec(text);
    const found = wording || (release && sampleWording.exec(text));
    if (found) problems.push(`${file}: contains sample data ("${found[0]}")`);
  }
  console.log(`${app}: ${files.length} files checked`);
}
if (problems.length) {
  console.error(problems.join("\n"));
  process.exit(1);
}
