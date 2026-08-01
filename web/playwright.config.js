import { defineConfig } from "@playwright/test";


export default defineConfig({
  testDir: "./e2e",
  outputDir: "./test-results/playwright",
  fullyParallel: false,
  workers: 1,
  timeout: 30_000,
  expect: { timeout: 8_000 },
  reporter: "line",
  use: {
    baseURL: "http://127.0.0.1:5280",
    browserName: "chromium",
    viewport: { width: 1440, height: 900 },
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: {
    command: "python ../tests/web_e2e_server.py",
    url: "http://127.0.0.1:5280/api/v1/identity",
    reuseExistingServer: false,
    timeout: 30_000,
  },
});
