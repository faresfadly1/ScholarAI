import { test, expect, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

/**
 * Responsive layout sweep: every major page at widths from 320 to 1920 px must fit the viewport
 * (document scrollWidth <= viewport width) without hiding overflow on <html> or <body>. Tables and
 * code blocks may scroll inside their own container; that is intentional and allowed.
 *
 * Synthetic data only: a throwaway account, a scholarship with a very long title, a long unbroken
 * URL in the requirement text and a provisional analysis.
 */
const WIDTHS = [320, 360, 375, 390, 414, 768, 1024, 1280, 1440, 1920];
const SHOTS = new Set([320, 768, 1440]);
const LONG_URL =
  "https://www.example-university-with-a-very-long-domain-name.edu/scholarships/2027/eligibility-requirements-for-international-applicants-call-for-applications.pdf";
const outDir = process.env.RESPONSIVE_SHOTS || "test-results/responsive";

let ids: { scholarship: string; analysis: string };
const baseURL = () => test.info().project.use.baseURL as string;
/** Contexts are created by hand here, so pass on the project's headers (e.g. a preview bypass). */
const headers = () => test.info().project.use.extraHTTPHeaders;

test.describe.configure({ mode: "serial" });

test.beforeAll(async ({ browser }) => {
  const context = await browser.newContext({ baseURL: baseURL(), extraHTTPHeaders: headers() });
  const page = await context.newPage();
  ids = await seed(page);
  await context.storageState({ path: path.join(outDir, "state.json") });
  await context.close();
});

/** Remove the throwaway account (and its data) so a run against a shared deployment leaves nothing. */
test.afterAll(async ({ browser }) => {
  const context = await browser.newContext({
    baseURL: baseURL(),
    extraHTTPHeaders: headers(),
    storageState: path.join(outDir, "state.json"),
  });
  const me = await context.request.get("/api/auth/me");
  if (me.ok()) {
    const csrf = (await me.json()).csrf_token;
    const gone = await context.request.delete("/api/account", {
      headers: { "x-csrf-token": csrf },
    });
    expect(gone.status()).toBe(200);
  }
  await context.close();
});

async function seed(page: Page) {
  fs.mkdirSync(outDir, { recursive: true });
  await page.goto("/login");
  const register = await page.request.post("/api/auth/register", {
    data: {
      name: "Responsive Check",
      email: `responsive-${Date.now()}@example.com`,
      password: `Responsive!${Date.now()}x`,
    },
  });
  expect(register.status()).toBe(201);
  const csrf = { "x-csrf-token": (await register.json()).csrf_token };
  await page.request.put("/api/profile", {
    headers: csrf,
    data: {
      full_name: "Responsive Check",
      degree: "Bachelor",
      field_of_study: "Computer Science",
      gpa: 3.4,
      gpa_scale: 4,
      skills: ["Python"],
    },
  });
  const scholarship = await (
    await page.request.post("/api/scholarships/manual", {
      headers: csrf,
      data: {
        name: "Synthetic International Excellence Master Scholarship for Sustainable Engineering and Applied Computer Science Programmes",
        country: "Germany",
        deadline: "2027-03-31",
        text: `Eligibility requirements:\n- Minimum GPA of 3.0 on a 4.0 scale\n- IELTS 6.5 or TOEFL iBT 90\n- At least two years of professional experience\n- Applicants must hold a Bachelor's degree in Computer Science or a related field (see ${LONG_URL})\nRequired documents:\n- Transcript\n- Two recommendation letters\n`,
      },
    })
  ).json();
  for (let i = 0; i < 30; i++) {
    const s = await (await page.request.get(`/api/scholarships/${scholarship.id}`)).json();
    if (s.status !== "Processing") break;
    await page.waitForTimeout(1000);
  }
  let analysis = await (
    await page.request.post("/api/analyses", {
      headers: csrf,
      data: { scholarship_id: scholarship.id },
    })
  ).json();
  for (let i = 0; i < 30 && analysis.status === "Processing"; i++) {
    await page.waitForTimeout(1000);
    analysis = await (await page.request.get(`/api/analyses/${analysis.id}`)).json();
  }
  expect(analysis.status).toBe("Completed");
  return { scholarship: scholarship.id as string, analysis: analysis.id as string };
}

const PUBLIC = ["/", "/login", "/register", "/forgot-password"];
const PRIVATE = () => [
  "/dashboard",
  "/scholarships",
  "/scholarships/new",
  `/scholarships/${ids.scholarship}`,
  "/analyses",
  `/analysis/${ids.analysis}`,
  `/analysis/${ids.analysis}/simulate`,
  `/analysis/${ids.analysis}/report`,
  `/roadmap/${ids.analysis}`,
  "/roadmap",
  "/compare",
  "/documents",
  "/profile",
  "/assistant",
  "/discover",
  "/tracker",
  "/settings",
];

/** Pages poll their APIs, so "network idle" never comes; wait for the content instead. */
async function settle(page: Page) {
  await page.waitForLoadState("load");
  await page
    .waitForFunction(() => !document.querySelector('.state[role="status"]'), null, {
      timeout: 8000,
    })
    .catch(() => undefined);
  await page.waitForTimeout(300);
}

async function measure(page: Page) {
  return page.evaluate(() => {
    const vw = document.documentElement.clientWidth;
    const scrollable = (el: Element | null) => {
      for (let p = el?.parentElement; p; p = p.parentElement) {
        const o = getComputedStyle(p).overflowX;
        if (o === "auto" || o === "scroll") return true;
      }
      return false;
    };
    const offenders = [...document.querySelectorAll("body *")]
      .filter((el) => {
        const r = el.getBoundingClientRect();
        return r.width > 0 && r.right > vw + 1 && !scrollable(el);
      })
      .slice(0, 5)
      .map((el) => `${el.tagName.toLowerCase()}.${[...el.classList].join(".")}`);
    return {
      vw,
      sw: document.documentElement.scrollWidth,
      html: getComputedStyle(document.documentElement).overflowX,
      body: getComputedStyle(document.body).overflowX,
      offenders,
    };
  });
}

async function sweep(page: Page, routes: string[], label: string) {
  const failures: string[] = [];
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 });
    for (const route of routes) {
      await page.goto(route);
      await settle(page);
      const m = await measure(page);
      expect(m.html, "no global overflow hiding on <html>").not.toBe("hidden");
      expect(m.body, "no global overflow hiding on <body>").not.toBe("hidden");
      if (m.sw > m.vw)
        failures.push(
          `${route} @${width}: scrollWidth ${m.sw} > ${m.vw} (${m.offenders.join(", ")})`,
        );
      if (SHOTS.has(width)) {
        const name = `${test.info().project.name}-${label}-${width}-${route.replace(/\//g, "_").replace(/[0-9a-f-]{36}/g, "id") || "_home"}.png`;
        await page.screenshot({ path: path.join(outDir, name), fullPage: true });
      }
    }
  }
  expect(failures, failures.join("\n")).toEqual([]);
}

test("public pages fit every width", async ({ browser }) => {
  const context = await browser.newContext({ baseURL: baseURL(), extraHTTPHeaders: headers() });
  await sweep(await context.newPage(), PUBLIC, "public");
  await context.close();
});

test("signed-in pages fit every width", async ({ browser }) => {
  const context = await browser.newContext({
    baseURL: baseURL(),
    extraHTTPHeaders: headers(),
    storageState: path.join(outDir, "state.json"),
  });
  await sweep(await context.newPage(), PRIVATE(), "app");
  await context.close();
});

test("provisional Fit Score is shown with range, coverage and the maths", async ({ browser }) => {
  const context = await browser.newContext({
    baseURL: baseURL(),
    extraHTTPHeaders: headers(),
    storageState: path.join(outDir, "state.json"),
  });
  const page = await context.newPage();
  await page.setViewportSize({ width: 375, height: 900 });
  await page.goto(`/analysis/${ids.analysis}`);
  await expect(page.getByText("FIT SCORE · PROVISIONAL")).toBeVisible();
  await expect(page.getByText(/possible range \d+–\d+/)).toBeVisible();
  await expect(page.getByText(/Evidence coverage \d+%/)).toBeVisible();
  await expect(page.getByText("MANDATORY ELIGIBILITY")).toBeVisible();
  // Overflow checks cannot see overlap: the parts of each category row must sit side by side.
  for (const width of [320, 375]) {
    await page.setViewportSize({ width, height: 900 });
    const overlaps = await page.$$eval(".category-row", (rows) =>
      rows.flatMap((row) => {
        const boxes = [...row.children].map((c) => {
          // Measure the rendered content, not the grid cell: text can spill out of a narrow cell.
          const range = document.createRange();
          range.selectNodeContents(c);
          const r = range.getBoundingClientRect();
          const cell = c.getBoundingClientRect();
          return { left: Math.min(r.left, cell.left), right: Math.max(r.right, cell.right) };
        });
        return boxes
          .slice(1)
          .flatMap((b, i) =>
            b.left < boxes[i].right - 0.5 ? [`${row.textContent} (part ${i + 2})`] : [],
          );
      }),
    );
    expect(overlaps, `category rows overlap at ${width}px`).toEqual([]);
  }
  await page.getByText("How this score is calculated").click();
  await expect(page.getByText(/Fit Score = \(/)).toBeVisible();
  await context.close();
});
