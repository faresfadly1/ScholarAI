// Run the same end-to-end specs against a deployed site (staging preview or production):
//   PLAYWRIGHT_BASE_URL=https://… [VERCEL_AUTOMATION_BYPASS_SECRET=…] \
//     npx playwright test -c playwright.remote.config.ts
// The bypass header (Vercel Deployment Protection, preview only) is sent only when the variable is
// set. Assertions and their timeouts are the specs' own; only the whole-test budget is larger,
// because the free API instance has 0.1 CPU and may be waking from sleep.
import { defineConfig, devices } from "@playwright/test";
import base from "./playwright.config";

const bypass = process.env.VERCEL_AUTOMATION_BYPASS_SECRET;
export default defineConfig({
  ...base,
  timeout: 600000,
  use: {
    ...base.use,
    baseURL: process.env.PLAYWRIGHT_BASE_URL,
    extraHTTPHeaders: bypass ? { "x-vercel-protection-bypass": bypass } : {},
  },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        launchOptions: process.env.PW_CHROMIUM_PATH
          ? { executablePath: process.env.PW_CHROMIUM_PATH }
          : {},
      },
    },
  ],
  reporter: [["list"]],
});
