# Mobile layout: before and after (v2.0.3)

Captured with `apps/web/tests/e2e/responsive.spec.ts` at a 320 px viewport in Playwright's desktop
Chromium, using a synthetic account (long scholarship title, long unbroken URL, provisional analysis).
**Emulation, not a real device.** The round "N" badge is the Next.js development indicator; production
builds do not show it.

| Page | Before (document width at 320 px) | After |
| --- | --- | --- |
| Dashboard | 333 px: two stat cards per row could not shrink | 320 px |
| What-If simulation | 347 px: form grid tracks were `1fr` (min-content width) | 320 px |
| Printable report | 355 px: the action row did not wrap | 320 px |

The fix is at the source: single-column grids use `minmax(0, 1fr)`, the stat cards use an auto-fit grid
and the report action row wraps. `<html>` and `<body>` keep `overflow-x: visible`; the sweep checks this.

After the fix the sweep passes for 21 pages × 10 widths (320–1920 px) in four emulated profiles:
desktop Chromium, desktop WebKit (Safari's engine), iPhone 13 (WebKit) and Pixel 7 (Chromium).
Tables and code blocks scroll inside their own container, which is intentional.
