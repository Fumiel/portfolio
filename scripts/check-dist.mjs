// Checks the built apps: no private assets or local paths in either, and no
// Studio or development code in the site. Run after `pnpm build`.
import { readdirSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { extname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("..", import.meta.url));
const privateFile = /\.(glb|gltf|blend\d*|webm|mp4)$/i;
const home = homedir();
const everywhere = [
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

const problems = [];
for (const app of ["studio", "site"]) {
  const dist = join(root, "apps", app, "dist");
  const files = readdirSync(dist, { recursive: true, withFileTypes: true })
    .filter((f) => f.isFile())
    .map((f) => join(f.parentPath, f.name));
  if (!files.some((f) => f.endsWith("index.html")))
    problems.push(`${dist}: index.html is missing`);
  for (const file of files) {
    if (privateFile.test(file)) problems.push(`${file}: private file type`);
    if (![".html", ".js", ".mjs", ".css", ".json"].includes(extname(file)))
      continue;
    const text = readFileSync(file, "utf8");
    for (const word of app === "site"
      ? [...everywhere, ...siteOnly]
      : everywhere)
      if (text.includes(word)) problems.push(`${file}: contains "${word}"`);
  }
  console.log(`${app}: ${files.length} files checked`);
}
if (problems.length) {
  console.error(problems.join("\n"));
  process.exit(1);
}
