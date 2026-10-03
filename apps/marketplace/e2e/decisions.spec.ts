import { test, expect, type Page } from "@playwright/test";

const NEXA = { email: "nexa@nexalabs.dev", password: "saleha123" };
const SELLER = { email: "seller@saleha.dev", password: "saleha123" };
const ADMIN = { email: "admin@saleha.dev", password: "saleha123" };

async function login(page: Page, user: { email: string; password: string }) {
  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(user.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
}

async function agentId(request: import("@playwright/test").APIRequestContext, slug: string) {
  const res = await request.get(`/api/agents/${slug}`);
  expect(res.status()).toBe(200);
  const json = await res.json();
  return json.data.id as string;
}

test.describe("jev/laya decisions", () => {
  test("judge playground grades a rubric with hits and confidence", async ({
    page,
    request,
  }) => {
    await login(page, NEXA);
    const id = await agentId(request, "sql-whisper");
    await page.goto(`/dashboard/agents/${id}/evals`);

    await page
      .getByLabel("Playground output")
      .fill("Here is the output. I must summarise the urgency and list the next steps for the team.");
    await page
      .getByLabel("Playground rubric")
      .fill("output must summarise urgency and list next steps");
    await page.getByLabel("Playground vertical").selectOption("general");
    await page.getByRole("button", { name: "Grade output" }).click();

    await expect(page.getByText(/PASS · score 1/)).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("✓ urgency").first()).toBeVisible();
    await expect(page.getByText(/confidence 1/)).toBeVisible();
  });

  test("listing certification shows case-by-case results", async ({ page, request }) => {
    await login(page, NEXA);
    const id = await agentId(request, "sql-whisper");
    await page.goto(`/dashboard/agents/${id}/evals`);

    const run = page.getByRole("button", { name: /certification/ });
    await expect(run.first()).toBeVisible();
    await run.first().click();
    await expect(page).toHaveURL(/cert=/);
    await expect(page.getByText(/benchmark cases passed/)).toBeVisible({ timeout: 30_000 });

    await page.goto("/agents/sql-whisper");
    await page.getByText("Case-by-case results").first().click();
    await expect(page.getByText("Query vocabulary").first()).toBeVisible();
    await expect(page.getByText("Run completes").first()).toBeVisible();
  });

  test("action center approves a pending listing", async ({ page }) => {
    const uniqueName = `E2E Action Agent ${Date.now()}`;
    await login(page, SELLER);
    await page.goto("/dashboard/agents/new");

    const manifest = [
      `name: ${uniqueName}`,
      "version: 0.1.0",
      "description: An agent created to prove the action center approves listings.",
      "author: Playwright",
      "runtime: node",
      "capabilities: [testing, e2e]",
      "tools:",
      "  - name: run_checks",
      "    permissions: [process.exec]",
      "install:",
      "  command: npx e2e-action-agent",
    ].join("\n");

    await page.locator('textarea[name="manifestRaw"]').fill(manifest);
    await page.getByRole("button", { name: "Validate & autofill" }).click();
    await expect(page.getByText("Valid manifest — form autofilled.")).toBeVisible();
    await page.getByLabel("Category").selectOption({ label: "DevTools" });
    await page.getByLabel("Tagline").fill("Created by the automated test suite");
    await page
      .getByLabel("Description")
      .fill("Proves the admin action center can approve a pending listing.");
    await page.getByLabel("Install command").fill("npx e2e-action-agent");
    await page.getByRole("button", { name: "Save as draft" }).click();
    await expect(page).toHaveURL(/\/dashboard\/agents\?created=/);

    const row = page
      .locator("div.rounded-xl")
      .filter({ has: page.getByRole("link", { name: uniqueName }) })
      .first();
    await row.getByRole("button", { name: "Submit for review" }).click();
    await expect(row.getByText(/In review/)).toBeVisible();

    await page.getByRole("button", { name: "Sign out" }).first().click();
    await page.goto("/login");
    await expect(page.getByLabel("Email", { exact: true })).toBeVisible({ timeout: 15_000 });
    await login(page, ADMIN);
    await page.goto("/admin/actions");
    await expect(page.getByRole("heading", { name: "Action center" })).toBeVisible();
    const card = page.locator("li", { hasText: uniqueName }).first();
    await expect(card).toBeVisible();
    await card.getByRole("button", { name: "Approve & publish" }).click();
    await expect(page.getByText(/approved and published/)).toBeVisible({ timeout: 15_000 });
  });
});
