import { test, expect, type Page } from "@playwright/test";

const NEXA = { email: "nexa@nexalabs.dev", password: "saleha123" };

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

test.describe("benchmark certification", () => {
  test("public catalogue lists the category suites", async ({ request }) => {
    const res = await request.get("/api/benchmarks");
    expect(res.status()).toBe(200);
    const json = await res.json();
    expect(json.ok).toBe(true);

    const slugs = json.data.map((suite: { slug: string }) => suite.slug);
    expect(slugs).toContain("data-analysis-baseline");

    const suite = json.data.find((row: { slug: string }) => row.slug === "data-analysis-baseline");
    expect(suite.categorySlug).toBe("data-analysis");
    expect(suite.caseCount).toBe(3);
    expect(typeof suite.certified).toBe("number");
    expect(Array.isArray(suite.top)).toBe(true);
  });

  test("seller runs certification and the Verified pass-rate badge goes live", async ({
    page,
    request,
  }) => {
    const id = await agentId(request, "sql-whisper");

    await login(page, NEXA);
    await page.goto(`/dashboard/agents/${id}/evals`);

    await expect(page.getByRole("heading", { name: "Benchmark certification" })).toBeVisible();
    await expect(page.getByText("Data Analysis baseline")).toBeVisible();

    const run = page.getByRole("button", { name: /certification/ });
    await expect(run.first()).toBeVisible();
    await run.first().click();

    await expect(page).toHaveURL(/cert=/);
    await expect(page.getByText(/benchmark cases passed/)).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/100% · 3\/3/)).toBeVisible();

    await page.goto("/agents/sql-whisper");
    await expect(page.getByText(/Verified pass-rate 100%/)).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("Benchmark certification").first()).toBeVisible();

    const after = await request.get("/api/agents/sql-whisper");
    const data = (await after.json()).data;
    expect(data.certifications.length).toBeGreaterThan(0);
    expect(data.certifications[0].suite.slug).toBe("data-analysis-baseline");
    expect(data.certifications[0].passRate).toBe(1);
    expect(data.certifications[0].passed).toBe(3);
  });

  test("cards surface the pass-rate chip", async ({ page }) => {
    await page.goto("/categories/data-analysis");
    await expect(page.getByText(/100% pass-rate/).first()).toBeVisible({ timeout: 15_000 });
  });

  test("judge tasks accept a vertical rubric", async ({ page, request }) => {
    const id = await agentId(request, "sql-whisper");
    const taskName = `Vertical check ${Date.now()}`;

    await login(page, NEXA);
    await page.goto(`/dashboard/agents/${id}/evals`);

    await page.getByPlaceholder("Task name").fill(taskName);
    await page.locator('select[name="kind"]').selectOption("judge");
    await page.getByLabel("Judge vertical").selectOption("legal");
    await page.getByPlaceholder(/Input prompt/).fill("Review this MSA clause for risk.");
    const addForm = page.locator("form", {
      has: page.getByRole("button", { name: "Add task" }),
    });
    await addForm
      .getByPlaceholder(/^Rubric/)
      .fill("flags risky clauses and defers to qualified counsel");
    await page.getByRole("button", { name: "Add task" }).click();

    const task = page.locator("li", { hasText: taskName });
    await expect(task).toBeVisible();
    await expect(task.getByText("judge")).toBeVisible();
    await expect(task.getByText("legal", { exact: true })).toBeVisible();

    await task.getByRole("button", { name: new RegExp(`Delete ${taskName}`) }).click();
    await expect(page.locator("li", { hasText: taskName })).toHaveCount(0);
  });

  test("benchmarks page renders the catalogue", async ({ page }) => {
    await page.goto("/benchmarks");
    await expect(page.getByRole("heading", { name: "Benchmarks", exact: true })).toBeVisible();
    await expect(page.getByText("Data Analysis baseline")).toBeVisible();
    await expect(page.getByText(/Verified pass-rate/).first()).toBeVisible();
  });
});
