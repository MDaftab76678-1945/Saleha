import { test, expect, type Page } from "@playwright/test";

const pages = [
  { path: "/", name: "home" },
  { path: "/browse", name: "browse" },
  { path: "/leaderboard", name: "leaderboard" },
  { path: "/pricing", name: "pricing" },
  { path: "/skills", name: "skills" },
  { path: "/mcp", name: "mcp" },
  { path: "/stack", name: "stack" },
  { path: "/docs", name: "docs" },
  { path: "/docs/registry-api", name: "registry-api" },
  { path: "/docs/registry-runbook", name: "registry-runbook" },
  { path: "/security", name: "security" },
];

async function settle(page: Page, path: string) {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(path, { waitUntil: "domcontentloaded" });
  await expect(page.locator("h1").first()).toBeVisible();
  await expect(page.locator("footer")).toBeVisible();
}

test.describe("visual regression", () => {
  for (const target of pages) {
    for (const scheme of ["light", "dark"] as const) {
      test(`${target.name} renders in ${scheme} mode`, async ({ page }) => {
        await page.emulateMedia({ colorScheme: scheme });
        await settle(page, target.path);

        await page.screenshot({
          path: `test-results/screenshots/${target.name}-${scheme}.png`,
          fullPage: true,
          animations: "disabled",
        });
      });
    }
  }

  test("home renders in RTL urdu locale", async ({ page }) => {
    await page.emulateMedia({ colorScheme: "light" });
    await page.goto("/");
    await page.evaluate(() => {
      document.cookie = "saleha_locale=ur; path=/; max-age=31536000";
    });
    await settle(page, "/");

    const dir = await page.locator("html").getAttribute("dir");
    expect(dir).toBe("rtl");
    await expect(page.getByText("خودمختار", { exact: false }).first()).toBeVisible();

    await page.screenshot({
      path: "test-results/screenshots/home-ur-rtl.png",
      fullPage: true,
      animations: "disabled",
    });

    await page.evaluate(() => {
      document.cookie = "saleha_locale=; path=/; max-age=0";
    });
  });
});
