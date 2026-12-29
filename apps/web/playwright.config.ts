import { defineConfig, devices } from "@playwright/test";
export default defineConfig({
  testDir: "tests/e2e",
  // The responsive sweep has its own config and timeout (playwright.responsive.config.ts).
  testIgnore: /responsive\.spec\.ts/,
  fullyParallel: false,
  workers: 1,
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL || "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    // The Assistant must work in every browser and on phones.
    ...[
      { name: "firefox", use: { ...devices["Desktop Firefox"] } },
      { name: "safari", use: { ...devices["Desktop Safari"] } },
      { name: "iphone", use: { ...devices["iPhone 15"] } },
      { name: "android", use: { ...devices["Pixel 7"] } },
    ].map((project) => ({ ...project, testMatch: /assistant\.spec\.ts/ })),
  ],
  reporter: [["list"], ["html", { open: "never" }]],
  timeout: 60000,
});
