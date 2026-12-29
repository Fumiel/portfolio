import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwind from "@tailwindcss/vite";
import { fsGuard, singletons } from "../../config/dev-server.ts";
export default defineConfig({
  resolve: { dedupe: singletons },
  server: { fs: fsGuard("studio") },
  plugins: [react(), tailwind()],
});
