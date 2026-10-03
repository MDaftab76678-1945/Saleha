import { test, expect, type Page } from "@playwright/test";

const BUYER = { email: "buyer@saleha.dev", password: "saleha123" };
const ADMIN = { email: "admin@saleha.dev", password: "saleha123" };

async function login(page: Page, user: { email: string; password: string }) {
  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(user.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
}

async function ensureLedgerPurchase(page: Page) {
  await page.goto("/agents/ledger-lock");
  const owned = page.getByRole("link", { name: /Owned .* open dashboard/ });
  const buy = page.getByRole("link", { name: "Buy license" });
  await expect(owned.or(buy).first()).toBeVisible({ timeout: 15_000 });
  if ((await owned.count()) > 0) return;

  await buy.click();

  const pay = page.getByRole("button", { name: /Pay \$|Complete purchase/ });
  try {
    await pay.waitFor({ state: "visible", timeout: 8000 });
  } catch {
    await page.waitForURL(/\/dashboard\/purchases/);
    return;
  }
  await pay.click();
  await page.waitForURL(/\/(checkout\/mock|dashboard\/purchases)/);
  if (page.url().includes("/checkout/mock/")) {
    await page.getByRole("button", { name: "Simulate successful payment" }).click();
  }
  await page.waitForURL(/\/dashboard\/purchases/);
}

test.describe("compare mode", () => {
  test("build a comparison from browse cards", async ({ page }) => {
    await page.goto("/browse");
    const toggles = page.getByRole("button", { name: /^Add .* to compare$/ });
    await toggles.nth(0).click();
    await toggles.nth(1).click();

    const bar = page.getByRole("link", { name: /Compare \(\d\)/ });
    await expect(bar).toBeVisible();
    await bar.click();

    await expect(page).toHaveURL(/\/compare\?a=/);
    await expect(page.getByRole("heading", { name: "Compare agents" })).toBeVisible();

    const headings = page.locator("table thead th:not(:first-child)");
    await expect(headings).toHaveCount(2);
    await expect(page.getByText("Trust score").first()).toBeVisible();
  });
});

test.describe("skills directory", () => {
  test("skill detail page renders from the directory", async ({ page }) => {
    await page.goto("/skills");
    await page.getByRole("link", { name: /SQL Query/ }).first().click();
    await expect(page).toHaveURL(/\/skills\/sql-query/);
    await expect(page.getByRole("heading", { level: 1 })).toContainText("SQL Query");
    await expect(page.getByText("Declare in manifest")).toBeVisible();
  });
});

test.describe("dark mode", () => {
  test("theme toggle switches html class", async ({ page }) => {
    await page.goto("/");
    const html = page.locator("html");
    const before = await html.getAttribute("class");
    await page.getByRole("button", { name: "Toggle dark mode" }).click();
    await expect(html).toHaveClass(/dark/);
    await page.getByRole("button", { name: "Toggle dark mode" }).click();
    await expect(html).not.toHaveClass(/theme-transition/);
    const after = await html.getAttribute("class");
    expect(after).toBe(before);
  });
});

test.describe("command palette", () => {
  test("ctrl+k opens palette and filters agents", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 20_000 });

    const themeToggle = page.getByRole("button", { name: "Toggle dark mode" });
    await themeToggle.click();
    await expect(page.locator("html")).toHaveClass(/dark/);
    await themeToggle.click();
    await expect(page.locator("html")).not.toHaveClass(/dark/);

    const input = page.locator('input[placeholder*="jump"]');
    await page.keyboard.press("Control+k");
    await expect(input).toBeVisible();
    await expect(input).toBeFocused();

    await input.fill("ledger");
    await expect(page.getByRole("button", { name: /Ledger Lock/ }).first()).toBeVisible({ timeout: 10_000 });

    await page.keyboard.press("Escape");
    await expect(input).toBeHidden();
  });
});

test.describe("rss feed", () => {
  test("rss.xml serves a channel", async ({ request }) => {
    const response = await request.get("/rss.xml");
    expect(response.status()).toBe(200);
    expect(response.headers()["content-type"]).toContain("application/rss+xml");
    const body = await response.text();
    expect(body).toContain("<channel>");
    expect(body).toContain("<item>");
  });
});

test.describe("stack builder", () => {
  test("selecting a skill shows matches and a matrix", async ({ page }) => {
    await page.goto("/stack");
    await expect(page.getByRole("heading", { name: "Build your stack" })).toBeVisible();
    await page.getByRole("link", { name: "SQL Query", exact: true }).click();
    await expect(page).toHaveURL(/\/stack\?skills=sql-query/);
    await expect(page.getByRole("heading", { name: "Compatibility matrix" })).toBeVisible();
    await expect(page.getByText(/matching agent/)).toBeVisible();
  });
});

test.describe("checkout coupons", () => {
  test("valid and invalid coupon codes on checkout", async ({ page }) => {
    await login(page, BUYER);

    await page.goto("/checkout/scholar-swarm?coupon=WELCOME10");
    await expect(page.getByText(/WELCOME10 applied .*you save/)).toBeVisible();

    await page.goto("/checkout/scholar-swarm?coupon=NOPE99");
    await expect(page.getByText("That code is not valid.")).toBeVisible();
  });
});

test.describe("affiliate links", () => {
  test("short link redirects and tags the referral", async ({ request }) => {
    const response = await request.get("/go/nexa", { maxRedirects: 0 });
    expect(response.status()).toBe(307);
    const location = response.headers()["location"] ?? "";
    expect(location).toContain("/agents/clausehawk");
    expect(location).toContain("ref=nexa");
  });
});

test.describe("newsletter", () => {
  test("footer subscribe form confirms", async ({ page }) => {
    await page.goto("/");
    const form = page.locator("footer form").first();
    await form.locator('input[type="email"]').fill(`qa-${Date.now()}@example.com`);
    await form.getByRole("button", { name: "Subscribe" }).click();
    await expect(page.getByText(/Subscribed — weekly marketplace digest/)).toBeVisible();
  });
});

test.describe("questions and answers", () => {
  test("buyer can ask the seller a question", async ({ page }) => {
    await login(page, BUYER);
    await page.goto("/agents/sql-whisper");

    await expect(page.getByRole("heading", { name: /Questions & answers/ })).toBeVisible();

    const textarea = page.locator('form textarea[name="question"]');
    if ((await textarea.count()) > 0) {
      await textarea.fill("Can the read-only guardrail run scheduled exports every night?");
      await page.getByRole("button", { name: "Ask question" }).click();
      await expect(page.getByText(/Your question is waiting for the seller/)).toBeVisible();
    } else {
      await expect(page.getByText(/waiting for the seller/)).toBeVisible();
    }
  });
});

test.describe("disputes and refunds", () => {
  test("buyer reports an issue on a purchase", async ({ page }) => {
    await login(page, BUYER);
    await ensureLedgerPurchase(page);
    await page.goto("/dashboard/purchases");

    const cards = page.getByRole("listitem");
    const openable = cards.filter({
      has: page.locator('form textarea[name="details"]'),
    });

    if ((await openable.count()) > 0) {
      const card = openable.first();
      await card.locator("summary").click();
      await card.locator('form textarea[name="details"]').fill(
        "The install command fails on ARM hosts with a glibc mismatch."
      );
      await card.getByRole("button", { name: "Submit issue" }).click();
      await expect(page.getByText(/Your issue has been reported/)).toBeVisible();
    } else {
      await expect(page.getByText(/Issue reported/).first()).toBeVisible();
    }
  });

  test("admin sees and resolves disputes", async ({ page }) => {
    await login(page, ADMIN);
    await page.goto("/admin");
    await expect(page.getByRole("heading", { name: /Buyer disputes/ })).toBeVisible();

    const resolve = page.getByRole("button", { name: "Resolve" });
    if ((await resolve.count()) > 0) {
      await resolve.first().click();
      await expect(page.getByText(/Dispute resolved/)).toBeVisible();
    } else {
      await expect(
        page.getByText(/No disputes reported|Resolution:/).first()
      ).toBeVisible();
    }
  });
});

test.describe("mcp health checks", () => {
  test("admin can run health checks from the registry", async ({ page }) => {
    await login(page, ADMIN);
    await page.goto("/mcp");
    const button = page.getByRole("button", { name: "Run health checks" });
    await expect(button).toBeVisible();
    await button.click();
    await expect(page).toHaveURL(/\/mcp\?checked=1/);
    await expect(page.getByText(/Health checks just ran/)).toBeVisible();
  });
});

test.describe("seller checklist and settings", () => {
  test("dashboard shows the checklist and settings saves", async ({ page }) => {
    await login(page, BUYER);
    await page.goto("/dashboard");
    await expect(page.getByRole("heading", { name: "Seller checklist" })).toBeVisible();

    await page.goto("/dashboard/settings");
    await page.getByLabel("Bio").fill("QA bot checking the profile editor end to end.");
    await page.getByRole("button", { name: "Save profile" }).click();
    await expect(page.getByText("Profile saved.")).toBeVisible();
  });
});

test.describe("trust and similar agents", () => {
  test("agent detail shows trust score and similar agents", async ({ page }) => {
    await page.goto("/agents/ledger-lock");
    await expect(page.getByTitle(/Composite trust score/).first()).toBeVisible();
    await expect(page.getByRole("heading", { name: "Similar agents" })).toBeVisible();
  });
});
