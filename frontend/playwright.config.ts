import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests against a running stack (API on :8000, Vite on :5173). CI starts both; see
 * .github/workflows/ci.yml (job "e2e") and docs/phase-7.md for running it locally.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  retries: 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:5173",
    trace: "off",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
