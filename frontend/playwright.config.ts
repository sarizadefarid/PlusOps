import { defineConfig, devices } from "@playwright/test";

// End-to-end tests: real browser -> Vite dev server (:5174) -> Django with
// config.settings.e2e (:8001) -> its own seeded database. See e2e/README.md.
const isCI = !!process.env.CI;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: isCI ? 1 : 0,
  timeout: 60_000,
  expect: { timeout: 7_000 },
  reporter: isCI ? [["github"], ["html", { open: "never" }]] : [["list"], ["html", { open: "never" }]],
  globalTeardown: "./e2e/support/global-teardown.mjs",
  use: {
    baseURL: "http://localhost:5174",
    trace: "retain-on-failure",
    navigationTimeout: 45_000,
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "desktop",
      use: { ...devices["Desktop Chrome"] },
      testIgnore: /mobile\.spec\.ts/,
    },
    {
      name: "mobile",
      use: { ...devices["Pixel 7"] },
      testMatch: /mobile\.spec\.ts/,
    },
  ],
  webServer: [
    {
      command: "node e2e/support/start-backend.mjs",
      url: "http://localhost:8001/health/",
      timeout: 240_000,
      reuseExistingServer: !isCI,
      stdout: "pipe",
    },
    {
      command: "npx vite --port 5174 --strictPort",
      url: "http://localhost:5174",
      env: { DEV_API_PROXY_TARGET: "http://localhost:8001" },
      timeout: 120_000,
      reuseExistingServer: !isCI,
    },
  ],
});
