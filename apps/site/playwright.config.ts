import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  workers: 1,
  timeout: 60000,
  outputDir: "test-results",
  use: { viewport: { width: 1360, height: 850 } },
  webServer: [
    {
      command: "pnpm dev",
      url: "http://127.0.0.1:4321",
      reuseExistingServer: true,
    },
    {
      // Always the current build: an old preview would hide a regression.
      command: "pnpm exec astro build && pnpm preview",
      url: "http://127.0.0.1:4322",
      env: { ASTRO_TELEMETRY_DISABLED: "1" },
      reuseExistingServer: false,
    },
  ],
});
