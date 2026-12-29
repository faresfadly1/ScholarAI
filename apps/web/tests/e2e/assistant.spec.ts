// The Assistant page answers without an AI model, on every device.
import { type BrowserContext, expect, type Page, test } from "@playwright/test";

// One account for the file: the API allows five registrations a minute.
test.describe.configure({ mode: "serial" });
let session: Awaited<ReturnType<BrowserContext["storageState"]>>;
test.beforeAll(async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL });
  const register = () =>
    context.request.post("/api/auth/register", {
      data: {
        name: "Assistant Student",
        email: `assistant-${crypto.randomUUID()}@example.com`,
        password: "TestingScholarAI!2027",
      },
    });
  let made = await register();
  if (made.status() === 429) {
    // Several browsers run one after the other: wait for the next minute of the sign-up limit.
    test.setTimeout(120_000);
    await new Promise((done) => setTimeout(done, 61_000));
    made = await register();
  }
  expect(made.status()).toBe(201);
  session = await context.storageState();
  await context.close();
});
test.beforeEach(({ context }) => context.addCookies(session.cookies));
const answers = (page: Page) => page.locator(".ask-answer");

test("answers with sources, follow-ups, history and no model download", async ({ page }) => {
  const outside: string[] = [];
  page.on("request", (r) => {
    if (/huggingface|raw\.githubusercontent/.test(r.url())) outside.push(r.url());
  });
  await page.goto("/assistant");
  await page
    .getByLabel("Your question")
    .fill("When is the Stipendium Hungaricum master's deadline?");
  await page.keyboard.press("Enter");
  await expect(answers(page).first()).toContainText("Taken from the sources, not written by AI");
  await expect(answers(page).first().locator(".prose")).toContainText(/\d{4}/);

  // A reference opens its source.
  await answers(page).first().getByRole("button", { name: "Source 1" }).first().click();
  const source = answers(page).first().locator('[data-source="1"]');
  await expect(source).toBeVisible();
  await expect(source).toBeFocused();
  await expect(source.getByRole("link")).toHaveAttribute("href", /^https:\/\//);

  // The follow-up keeps the scholarship.
  await page.locator(".ask .suggestions button").first().click();
  await expect(answers(page).nth(1).locator(".prose")).toContainText("Stipendium Hungaricum");

  // "Try again" replaces the answer instead of adding one.
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("button", { name: "Try again" })).toBeEnabled();
  await expect(answers(page)).toHaveCount(2);

  // History survives a reload and can be deleted.
  await page.reload();
  await page.getByRole("button", { name: "History" }).click();
  await page
    .getByRole("button", { name: /Stipendium Hungaricum master/ })
    .first()
    .click();
  await expect(answers(page)).toHaveCount(2);
  await page.getByRole("button", { name: "History" }).click();
  await page.getByRole("button", { name: /^Delete “/ }).click();
  await expect(page.getByText("Your conversations will appear here.")).toBeVisible();
  expect(outside).toEqual([]);
});

test("says plainly what it does not know", async ({ page }) => {
  await page.goto("/assistant?q=" + encodeURIComponent("What are my chances of winning GKS?"));
  await expect(answers(page).first()).toContainText("Nobody can promise or predict selection");
  await page.getByLabel("Your question").fill("What is the capital of France?");
  await page.keyboard.press("Enter");
  await expect(answers(page).nth(1)).toContainText("only answer questions about scholarships");
});

test("a question can be stopped and a failed one repeated", async ({ page }) => {
  await page.goto("/assistant");
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/api/assistant/chat", async (route) => {
    await held;
    await route.abort().catch(() => undefined);
  });
  await page.getByLabel("Your question").fill("KTH deadline?");
  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "Stop" }).click();
  await expect(answers(page).first()).toContainText("Stopped.");
  release();
  await page.unroute("**/api/assistant/chat");

  await page.route("**/api/assistant/chat", (route) => route.abort());
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.locator(".ask").getByRole("alert")).toHaveText(
    "The connection was interrupted. Please try again.",
  );
  await page.unroute("**/api/assistant/chat");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(answers(page).first()).toContainText("Taken from the sources");
  await expect(answers(page)).toHaveCount(1);
});

test("AI wording is optional and shows its size before any download", async ({ page }) => {
  await page.addInitScript(() => Object.defineProperty(navigator, "gpu", { value: undefined }));
  await page.goto("/assistant");
  await page.getByRole("button", { name: /AI wording: off/ }).click();
  const dialog = page.getByRole("dialog", { name: "AI wording" });
  await expect(dialog).toContainText("cannot run the AI model");
  await expect(dialog).toContainText("Your answers are complete without it");
  await expect(dialog.getByRole("button", { name: /Download/ })).toHaveCount(0);
});
