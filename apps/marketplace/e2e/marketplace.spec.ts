import { test, expect, type Page } from "@playwright/test";

const SELLER = { email: "seller@saleha.dev", password: "saleha123" };
const BUYER = { email: "buyer@saleha.dev", password: "saleha123" };
const ADMIN = { email: "admin@saleha.dev", password: "saleha123" };
const REVIEW_TITLE = "Reliable and fast";

async function login(page: Page, user: { email: string; password: string }) {
  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(user.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
}

async function buyAgent(page: Page, slug: string): Promise<"bought" | "owned"> {
  await page.goto(`/agents/${slug}`);

  const owned = page.getByRole("link", { name: /Owned .* open dashboard/ });
  const buyLink = page.getByRole("link", { name: "Buy license" });
  await expect(owned.or(buyLink).first()).toBeVisible({ timeout: 15_000 });

  if ((await owned.count()) > 0) {
    await page.goto("/dashboard/purchases");
    return "owned";
  }

  await buyLink.click();

  const pay = page.getByRole("button", { name: /Pay \$|Complete purchase/ });
  try {
    await pay.waitFor({ state: "visible", timeout: 8000 });
  } catch {
    await page.waitForURL(/\/dashboard\/purchases/);
    return "owned";
  }

  await pay.click();
  await page.waitForURL(/\/(checkout\/mock|dashboard\/purchases)/);
  if (page.url().includes("/checkout/mock/")) {
    await expect(page.getByText("Test-mode checkout")).toBeVisible();
    await page.getByRole("button", { name: "Simulate successful payment" }).click();
  }
  await page.waitForURL(/\/dashboard\/purchases/);
  return "bought";
}

test.describe("marketplace smoke", () => {
  test("public pages render", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: /marketplace for/i })).toBeVisible();

    await page.goto("/browse");
    await expect(page.getByRole("heading", { name: "Browse agents" })).toBeVisible();

    await page.goto("/agents/inbox-zero-hero");
    await expect(page.getByRole("heading", { name: "Inbox Zero Hero" })).toBeVisible();
    await expect(page.getByText("Security report")).toBeVisible();
  });

  test("skills and MCP directories render", async ({ page }) => {
    await page.goto("/skills");
    await expect(page.getByRole("heading", { name: "Skills", exact: true })).toBeVisible();
    await expect(page.getByText("SQL Query")).toBeVisible();

    await page.goto("/mcp");
    await expect(page.getByRole("heading", { name: "MCP servers" })).toBeVisible();
    await page.getByRole("link", { name: /GitHub MCP/ }).click();
    await expect(page).toHaveURL(/\/mcp\/github/);
    await expect(page.getByRole("heading", { name: "GitHub MCP" })).toBeVisible();
    await expect(page.getByText("search_code")).toBeVisible();

    await page.goto("/agents/clausehawk");
    await expect(page.getByRole("heading", { name: "ClauseHawk" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Capabilities" })).toBeVisible();
    await expect(page.getByText("PDF Extract")).toBeVisible();
  });

  test("search filters results", async ({ page }) => {
    await page.goto("/browse");
    await page.getByRole("searchbox").fill("reconcile");
    await page.getByRole("button", { name: "Search" }).click();
    await expect(page).toHaveURL(/q=reconcile/);
    await expect(page.getByRole("link", { name: /Ledger Lock/ })).toBeVisible();
  });

  test("login protects dashboard and shows user", async ({ page }) => {
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login/);

    await page.getByLabel("Email", { exact: true }).fill(SELLER.email);
    await page.getByLabel("Password", { exact: true }).fill(SELLER.password);
    await page.getByRole("button", { name: "Sign in" }).click();

    await expect(page).toHaveURL(/\/dashboard/);
    await expect(page.getByText("Welcome back, Saleha").first()).toBeVisible();
  });

  test("registry api serves agents and categories", async ({ request }) => {
    const list = await request.get("/api/agents?limit=3&q=reconcile");
    expect(list.ok()).toBeTruthy();
    const listBody = await list.json();
    expect(listBody.ok).toBe(true);
    expect(listBody.data.agents.length).toBeGreaterThan(0);
    expect(listBody.data.agents[0].slug).toBe("ledger-lock");

    const detail = await request.get(`/api/agents/${listBody.data.agents[0].slug}`);
    expect(detail.ok()).toBeTruthy();
    const detailBody = await detail.json();
    expect(detailBody.data.riskLevel).toBeTruthy();
    expect(typeof detailBody.data.manifest).toBe("object");

    const cats = await request.get("/api/categories");
    expect((await cats.json()).data.length).toBe(8);

    const missing = await request.get("/api/agents/does-not-exist");
    expect(missing.status()).toBe(404);

    const v1 = await request.get("/api/v1/agents");
    expect(v1.status()).toBe(401);
    const v1detail = await request.get("/api/v1/agents/ledger-lock");
    expect(v1detail.status()).toBe(401);
  });
});

test.describe("seller flow", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Email", { exact: true }).fill(SELLER.email);
    await page.getByLabel("Password", { exact: true }).fill(SELLER.password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/dashboard/);
  });

  test("manifest validate autofills and creates draft", async ({ page }) => {
    await page.goto("/dashboard/agents/new");

    const uniqueName = `E2E Agent ${Date.now()}`;
    const manifest = [
      `name: ${uniqueName}`,
      "version: 0.1.0",
      "description: An agent created by the end to end test suite for validation.",
      "author: Playwright",
      "runtime: node",
      "capabilities: [testing, e2e]",
      "tools:",
      "  - name: run_checks",
      "    permissions: [process.exec]",
      "install:",
      "  command: npx e2e-test-agent",
    ].join("\n");

    await page.locator('textarea[name="manifestRaw"]').fill(manifest);
    await page.getByRole("button", { name: "Validate & autofill" }).click();
    await expect(page.getByText("Valid manifest — form autofilled.")).toBeVisible();

    const nameInput = page.getByLabel("Agent name");
    await expect(nameInput).toHaveValue(uniqueName);

    await page.getByLabel("Category").selectOption({ label: "DevTools" });
    await page.getByLabel("Tagline").fill("Created by the automated test suite");
    await page
      .getByLabel("Description")
      .fill("This agent exists to prove the publish pipeline works end to end, including risk scoring.");
    await page.getByLabel("Install command").fill("npx e2e-test-agent");

    await page.getByRole("button", { name: "Save as draft" }).click();

    await expect(page).toHaveURL(/\/dashboard\/agents\?created=/);
    await expect(page.getByText(/Draft .* created/)).toBeVisible();

    const row = page
      .locator("div.rounded-xl")
      .filter({ has: page.getByRole("link", { name: uniqueName }) })
      .first();
    await expect(row).toBeVisible();
    await row.getByRole("button", { name: "Submit for review" }).click();
    await expect(row.getByText(/In review/)).toBeVisible();
  });

  test("seller analytics page renders", async ({ page }) => {
    await page.goto("/dashboard/analytics");
    await expect(page.getByRole("heading", { name: "Analytics" })).toBeVisible();
  });
});

test.describe("buyer flow", () => {
  test("buy a paid agent through test checkout", async ({ page }) => {
    await login(page, BUYER);

    await buyAgent(page, "ledger-lock");

    await expect(page).toHaveURL(/\/dashboard\/purchases/);
    await expect(page.getByRole("link", { name: "Ledger Lock" })).toBeVisible();
    await expect(page.getByText(/install/).first()).toBeVisible();
  });

  test("sandbox playground runs the demo agent", async ({ page }) => {
    await login(page, BUYER);

    await page.goto("/agents/ledger-lock/playground");
    await expect(
      page.getByRole("heading", { name: /sandbox playground/ })
    ).toBeVisible();

    const area = page.locator('textarea[name="input"]');
    if (((await area.inputValue()) ?? "").trim() === "") {
      await area.fill("Reconcile september invoices and flag duplicates");
    }

    await page.getByRole("button", { name: "Run agent" }).click();
    await expect(page).toHaveURL(/playground\?run=.+#output/);
    await expect(page.getByText(/completed in \d+ms/)).toBeVisible();
    await expect(page.getByText("Your recent runs")).toBeVisible();
  });

  test("buyer submits a review on a purchased agent", async ({ page }) => {
    await login(page, BUYER);

    await buyAgent(page, "ledger-lock");
    await page.goto("/agents/ledger-lock");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 15_000 });

    const form = page.locator("form#write-review");
    if ((await form.count()) > 0) {
      await form.locator('select[name="rating"]').selectOption("5");
      await form.locator('input[name="title"]').fill(REVIEW_TITLE);
      await form
        .locator('textarea[name="body"]')
        .fill("Triage accuracy has been solid and the install was painless.");
      await form.getByRole("button", { name: "Submit review" }).click();
      await expect(
        page.getByText(/review has been submitted and is awaiting moderation/)
      ).toBeVisible();
      return;
    }

    const pending = page.getByText(/Your review is awaiting moderation/);
    if ((await pending.count()) > 0) {
      await expect(pending).toBeVisible();
      return;
    }

    await expect(page.getByText(REVIEW_TITLE)).toBeVisible();
  });
});

test.describe("admin flow", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Email", { exact: true }).fill(ADMIN.email);
    await page.getByLabel("Password", { exact: true }).fill(ADMIN.password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/dashboard/);
  });

  test("admin console moderates listings and reviews", async ({ page }) => {
    await page.goto("/admin");
    await expect(page.getByRole("heading", { name: "Admin overview" })).toBeVisible();

    await page.goto("/admin/listings");
    const approve = page.getByRole("button", { name: "Approve & publish" }).first();
    if ((await approve.count()) > 0) {
      await approve.click();
      await expect(page.getByText(/approved and published/)).toBeVisible();
    } else {
      await expect(page.getByText("Queue is clear")).toBeVisible();
    }

    await page.goto("/admin/reviews");
    const publish = page.getByRole("button", { name: "Publish" }).first();
    if ((await publish.count()) > 0) {
      await publish.click();
      await expect(page.getByText(/Review published/)).toBeVisible();
    } else {
      await expect(page.getByText("Queue is clear")).toBeVisible();
    }

    await page.goto("/admin/users");
    await expect(page.getByRole("heading", { name: "Users" })).toBeVisible();
    await expect(page.getByText(BUYER.email)).toBeVisible();
  });
});

test.describe("access control", () => {
  test("non-admin users cannot open the admin console", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Email", { exact: true }).fill(BUYER.email);
    await page.getByLabel("Password", { exact: true }).fill(BUYER.password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/dashboard/);

    await page.goto("/admin");
    await expect(page).toHaveURL(/\/dashboard/);
  });
});
