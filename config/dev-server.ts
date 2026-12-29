import { fileURLToPath } from "node:url";

const root = (path: string) =>
  fileURLToPath(new URL("../" + path, import.meta.url));

// Shared by both dev servers. Only the app itself and the code it uses are
// served, and private models, renders and recordings are refused inside them.
export const fsGuard = (app: "studio" | "site") => ({
  allow: [root("apps/" + app), root("packages"), root("node_modules")],
  deny: [
    ".env",
    ".env.*",
    "*.{crt,pem,glb,blend,blend1,webm,mp4}",
    "**/.git/**",
    "**/test-results/**",
    "**/.local/**",
    "**/assets/raw/**",
    "**/assets/analysis/**",
  ],
});

// Both apps and packages/avatar must share one copy of each of these.
export const singletons = ["react", "react-dom", "three", "@react-three/fiber"];
