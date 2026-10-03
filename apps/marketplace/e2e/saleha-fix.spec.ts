import { test, expect, type Page } from "@playwright/test";

// Saleha Fix runs `saleha fix` for real in the saleha-fix image
// (sandbox/images/saleha-fix.Dockerfile); these tests need that image built.
const BUYER = { email: "buyer@saleha.dev", password: "saleha123" };

async function login(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill(BUYER.email);
  await page.getByLabel("Password", { exact: true }).fill(BUYER.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
}

async function ensureOwned(page: Page) {
  await page.goto("/agents/saleha-fix");
  const owned = page.getByRole("link", { name: /Owned .* open dashboard/ });
  const get = page.getByRole("link", { name: "Get started free" });
  await expect(owned.or(get).first()).toBeVisible({ timeout: 15_000 });
  if ((await owned.count()) > 0) return;
  await get.click();
  await page.getByRole("button", { name: "Add to library" }).click();
  await page.waitForURL(/\/dashboard\/purchases/);
}

// Over 1200 chars before the test file starts: cut at the old fixed limit,
// the run would have no tests at all and could not come back FIXED.
const padding = Array.from({ length: 30 }, (_, i) => `# note ${i}: the sum of two numbers, kept short.`).join("\n");
const LONG_CALC = `=== calc.py
${padding}
def add(a, b):
    return a - b
=== test_calc.py
from calc import add

def test_add():
    assert add(2, 3) == 5
`;

const UNPROVABLE = `=== fizz.py
def fizz(n):
    if n % 3 == 0:
        return "Fizz"
    return str(n)
=== test_fizz.py
from fizz import fizz

def test_buzz():
    assert fizz(5) == "Buzz"
`;

test.describe("saleha fix", () => {
  test("listing says what runs and what is out of reach", async ({ page }) => {
    await page.goto("/agents/saleha-fix");
    await expect(page.getByRole("heading", { name: "Saleha Fix" }).first()).toBeVisible();
    await expect(page.getByText(/No model runs here/).first()).toBeVisible();
  });

  test("fixes pasted code in the real sandbox and the run is attested", async ({ page }) => {
    expect(LONG_CALC.indexOf("=== test_calc.py")).toBeGreaterThan(1200);
    await login(page);
    await ensureOwned(page);

    await page.goto("/agents/saleha-fix/playground");
    // Filled before React hydrates it, the textarea gets its default text
    // back and the fill lands in front of it (seen on the dev server).
    await page.waitForFunction(() => {
      const area = document.querySelector('textarea[name="input"]');
      return !!area && Object.keys(area).some((key) => key.startsWith("__reactFiber"));
    });
    await page.locator('textarea[name="input"]').fill(LONG_CALC);
    await expect(page.locator('textarea[name="input"]')).toHaveValue(LONG_CALC);
    await page.getByRole("button", { name: "Run agent" }).click();
    await expect(page).toHaveURL(/playground\?run=.+#output/, { timeout: 120_000 });

    const output = page.locator("#output pre");
    await expect(output).toContainText("sandbox exec: saleha-fix:local");
    await expect(output).toContainText("Verdict: FIXED");
    await expect(output).toContainText("+    return a + b");
    await expect(output).toContainText("# Proof receipt: PROVEN");
    await expect(page.locator("#output").getByText("real · docker")).toBeVisible();
    await expect(page.getByRole("link", { name: /fix\.diff/ })).toBeVisible();

    const runId = new URL(page.url()).searchParams.get("run");
    const attest = await page.request.get(`/api/runs/${runId}/attest`);
    const body = (await attest.json()) as { attested: boolean; valid: boolean };
    expect(body.attested).toBe(true);
    expect(body.valid).toBe(true);
  });

  test("code it cannot prove a fix for comes back unchanged", async ({ page }) => {
    await login(page);
    await ensureOwned(page);
    const res = await page.request.post("/api/sandbox/saleha-fix/stream", {
      data: { input: UNPROVABLE },
      timeout: 120_000,
    });
    expect(res.status()).toBe(200);
    const text = await res.text();
    expect(text).toContain("sandbox exec: saleha-fix:local");
    expect(text).toContain("Verdict: NOT_FIXED");
    expect(text).toContain("No proven fix: your code is unchanged.");
    expect(text).not.toContain("deterministic demo output");
  });
});
