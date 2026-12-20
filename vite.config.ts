import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwind from "@tailwindcss/vite";
export default defineConfig({
  server: {
    fs: {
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
    },
  },
  plugins: [react(), tailwind()],
});
