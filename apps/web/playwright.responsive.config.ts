import { defineConfig, devices } from "@playwright/test";
// Optional: reuse browsers already on this machine instead of downloading the pinned builds.
const chromiumPath = process.env.PW_CHROMIUM_PATH;
const webkitPath = process.env.PW_WEBKIT_PATH;
const chromium = chromiumPath ? { launchOptions: { executablePath: chromiumPath } } : {};
const webkit = webkitPath ? { launchOptions: { executablePath: webkitPath } } : {};
// A protected Vercel preview needs its automation bypass header; read from the environment only.
const bypass = process.env.VERCEL_AUTOMATION_BYPASS_SECRET;
/** Responsive sweep in Chromium and WebKit (Safari's engine), desktop and mobile emulation.
 * Emulation is not a real device: it reproduces layout, not every mobile-browser quirk. */
export default defineConfig({
  testDir: "tests/e2e",
  testMatch: /responsive\.spec\.ts/,
  fullyParallel: false,
  workers: 1,
  timeout: 600000,
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL || "http://127.0.0.1:3300",
    ...(bypass ? { extraHTTPHeaders: { "x-vercel-protection-bypass": bypass } } : {}),
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"], ...chromium } },
    { name: "webkit", use: { ...devices["Desktop Safari"], ...webkit } },
    { name: "iphone-webkit", use: { ...devices["iPhone 13"], ...webkit } },
    { name: "android-chromium", use: { ...devices["Pixel 7"], ...chromium } },
  ],
  reporter: [["list"]],
});
