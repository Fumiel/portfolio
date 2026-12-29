import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  workers: 1,
  timeout: 90000,
  outputDir: "test-results",
  use: {
    baseURL: "http://127.0.0.1:5173",
    viewport: { width: 1360, height: 850 },
  },
  webServer: {
    command: "pnpm dev",
    url: "http://127.0.0.1:5173",
    reuseExistingServer: true,
  },
});
