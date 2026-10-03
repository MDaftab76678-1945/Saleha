import { test, expect, type Page } from "@playwright/test";

const BUYER = { email: "buyer@saleha.dev", password: "saleha123" };
const SELLER = { email: "seller@saleha.dev", password: "saleha123" };

async function login(page: Page, user: { email: string; password: string }) {
  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(user.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
}

async function ensurePurchase(page: Page, slug: string) {
  await page.goto(`/agents/${slug}`);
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

async function cookieHeader(page: Page): Promise<string> {
  const cookies = await page.context().cookies();
  return cookies.map((cookie) => `${cookie.name}=${cookie.value}`).join("; ");
}

async function createApiKey(page: Page): Promise<string> {
  await page.goto("/dashboard/api-keys");
  await page.getByLabel("Key name").fill(`qa-invoke-${Date.now()}`);
  await page.getByRole("button", { name: "Generate key" }).click();
  const secret = page.locator("code").filter({ hasText: /^sk_saleha_[a-f0-9]{40,}$/ }).first();
  await expect(secret).toBeVisible({ timeout: 10_000 });
  const text = (await secret.innerText()).trim();
  expect(text).toMatch(/^sk_saleha_/);
  return text;
}

test.describe("eval harness", () => {
  test("seller runs evals and sees the pass rate", async ({ page }) => {
    await login(page, SELLER);
    await page.goto("/dashboard/agents");

    const runEvals = page.getByRole("button", { name: "Run evals" });
    await expect(runEvals.first()).toBeVisible({ timeout: 10_000 });
    await runEvals.first().click();

    await expect(page).toHaveURL(/\/dashboard\/agents\?evals=/);
    await expect(page.getByText(/Eval harness ran on/)).toBeVisible();
    await expect(page.getByText(/3\/3 tasks passed/)).toBeVisible();
  });

  test("detail page and leaderboard surface eval results", async ({ page }) => {
    await page.goto("/agents/inbox-zero-hero");
    await expect(page.getByText("Evals 100%")).toBeVisible({ timeout: 10_000 });

    await page.goto("/leaderboard");
    await expect(page.getByText(/Evals (\d+%|—)/).first()).toBeVisible();
  });
});

test.describe("real sandbox", () => {
  test("playground run executes in Docker and shows the real badge", async ({ page, request }) => {
    await login(page, BUYER);
    await ensurePurchase(page, "ledger-lock");

    await page.goto("/agents/ledger-lock/playground");
    const area = page.locator('textarea[name="input"]');
    await area.fill("Reconcile september invoices and flag duplicates");
    await page.getByRole("button", { name: "Run agent" }).click();
    await expect(page).toHaveURL(/playground\?run=.+#output/, { timeout: 30_000 });
    await expect(page.locator("#output pre")).toContainText(/sandbox exec: python/, {
      timeout: 30_000,
    });
    await expect(page.locator("#output").getByText("real · docker")).toBeVisible();
    await expect(page.locator("#output").getByText(/attested ·/)).toBeVisible();

    const artifact = page.getByRole("link", { name: /recon-report\.txt/ });
    await expect(artifact).toBeVisible();
    const artifactHref = await artifact.getAttribute("href");
    expect(artifactHref).toBeTruthy();
    const download = await page.request.get(artifactHref as string);
    expect(download.ok()).toBeTruthy();
    expect(download.headers()["content-disposition"]).toContain("attachment");

    await page.getByRole("button", { name: "Run live (streamed)" }).click();
    await expect(page.locator("pre").first()).toContainText(/sandbox exec: python/, {
      timeout: 30_000,
    });

    const res = await request.get("/api/health/sandbox");
    expect(res.ok()).toBeTruthy();
    const health = (await res.json()) as { ok: boolean; image: string; runners: number };
    expect(health.ok).toBeTruthy();
    expect(health.image).toContain("python");
    expect(health.runners).toBeGreaterThan(0);
  });
});

test.describe("a2a invoke api", () => {
  test("streams ndjson for a free agent and gates paid ones", async ({ page, request }) => {
    await login(page, BUYER);
    const secret = await createApiKey(page);

    const res = await request.post("/api/v1/agents/sql-whisper/invoke", {
      headers: { authorization: `Bearer ${secret}` },
      data: { input: "Explain why the checkout query is slow." },
    });
    expect(res.status()).toBe(200);
    expect(res.headers()["content-type"]).toContain("ndjson");
    const text = await res.text();
    expect(text).toContain('"type":"line"');
    expect(text).toMatch(/completed in \d+ms/);
    expect(text).toContain('"type":"done"');

    const anon = await request.post("/api/v1/agents/sql-whisper/invoke", {
      data: { input: "hello" },
    });
    expect(anon.status()).toBe(401);

    const paid = await request.post("/api/v1/agents/scholar-swarm/invoke", {
      headers: { authorization: `Bearer ${secret}` },
      data: { input: "survey the literature" },
    });
    expect(paid.status()).toBe(403);
    expect((await paid.json()).error).toBe("not_purchased");
  });

  test("replays identical requests via Idempotency-Key", async ({ page, request }) => {
    await login(page, BUYER);
    const secret = await createApiKey(page);

    const headers = {
      authorization: `Bearer ${secret}`,
      "idempotency-key": `qa-idem-${Date.now()}`,
    };
    const first = await request.post("/api/v1/agents/sql-whisper/invoke", {
      headers,
      data: { input: "count the rows in the orders table" },
    });
    expect(first.status()).toBe(200);
    const firstText = await first.text();
    const runId = /"runId":"([^"]+)"/.exec(firstText)?.[1];
    expect(runId).toBeTruthy();

    const second = await request.post("/api/v1/agents/sql-whisper/invoke", {
      headers,
      data: { input: "count the rows in the orders table" },
    });
    expect(second.status()).toBe(200);
    expect(second.headers()["idempotency-replayed"]).toBe("true");
    const secondText = await second.text();
    expect(secondText).toContain('"type":"done"');
    expect(/"runId":"([^"]+)"/.exec(secondText)?.[1]).toBe(runId);
  });
});

test.describe("compose pipeline", () => {
  test("runs two owned agents end to end", async ({ page }) => {
    await login(page, BUYER);
    await ensurePurchase(page, "inbox-zero-hero");
    await ensurePurchase(page, "ledger-lock");

    await page.goto("/compose?agents=inbox-zero-hero,ledger-lock");
    await expect(page.getByRole("heading", { name: "Compose pipeline" })).toBeVisible();
    await expect(page.getByText("1. Inbox Zero Hero")).toBeVisible();
    await expect(page.getByText("2. Ledger Lock")).toBeVisible();

    await page
      .locator("#compose-seed")
      .fill("Triage the finance inbox and close the month-end reconciliation.");
    await page.getByRole("button", { name: "Run pipeline" }).click();

    await expect(page.getByText(/completed in \d+ms/).first()).toBeVisible({
      timeout: 45_000,
    });
    await expect(page.getByText(/2\. Ledger Lock/).first()).toBeVisible({ timeout: 45_000 });
    await expect(
      page.getByRole("button", { name: "Run pipeline" })
    ).toBeEnabled({ timeout: 45_000 });
  });

  test("parallel fan-out runs every agent at once", async ({ page }) => {
    await login(page, BUYER);
    await ensurePurchase(page, "inbox-zero-hero");
    await ensurePurchase(page, "ledger-lock");

    await page.goto("/compose?agents=inbox-zero-hero,ledger-lock");
    await expect(page.getByRole("heading", { name: "Compose pipeline" })).toBeVisible();
    await page.locator("#compose-seed").fill("Summarise the month for finance.");
    await page.getByLabel(/Parallel fan-out/).check();
    await page.getByRole("button", { name: "Run pipeline" }).click();

    await expect(page.getByText(/completed in \d+ms/)).toHaveCount(2, {
      timeout: 45_000,
    });
    await expect(
      page.getByRole("button", { name: "Run pipeline" })
    ).toBeEnabled({ timeout: 45_000 });
  });

  test("fan-in merges parallel outputs in a final step", async ({ page }) => {
    await login(page, BUYER);
    await ensurePurchase(page, "inbox-zero-hero");
    await ensurePurchase(page, "ledger-lock");

    await page.goto("/compose?agents=inbox-zero-hero,ledger-lock");
    await expect(page.getByRole("heading", { name: "Compose pipeline" })).toBeVisible();
    await page.locator("#compose-seed").fill("Reconcile the month and summarise the risk.");
    await page.getByLabel(/Parallel fan-out/).check();
    await page.getByLabel(/Fan-in/).check();
    await page.getByLabel("Merge with").selectOption("ledger-lock");
    await page.getByRole("button", { name: "Run pipeline" }).click();

    await expect(page.getByText("3. Ledger Lock (merge)")).toBeVisible({
      timeout: 60_000,
    });
    await expect(page.getByText(/completed in \d+ms/)).toHaveCount(3, {
      timeout: 60_000,
    });
    await expect(
      page.getByRole("button", { name: "Run pipeline" })
    ).toBeEnabled({ timeout: 60_000 });
  });

  test("spend session settles a bounded budget across steps", async ({ page }) => {
    await login(page, BUYER);
    await ensurePurchase(page, "inbox-zero-hero");
    await ensurePurchase(page, "ledger-lock");

    await page.goto("/compose?agents=inbox-zero-hero,ledger-lock");
    await expect(page.getByRole("heading", { name: "Compose pipeline" })).toBeVisible();
    await page.locator("#compose-seed").fill("Reconcile accounts and triage the inbox.");
    await page.locator("#compose-budget").fill("5.00");
    await page.getByRole("button", { name: "Run pipeline" }).click();

    await expect(page.getByText("Tab: $0.74 of $5.00 · settled")).toBeVisible({
      timeout: 45_000,
    });
    await expect(
      page.getByRole("button", { name: "Run pipeline" })
    ).toBeEnabled({ timeout: 45_000 });
  });

  test("spend session exhausts a tiny budget and skips the rest", async ({ page }) => {
    await login(page, BUYER);
    await ensurePurchase(page, "inbox-zero-hero");
    await ensurePurchase(page, "ledger-lock");

    await page.goto("/compose?agents=inbox-zero-hero,ledger-lock");
    await expect(page.getByRole("heading", { name: "Compose pipeline" })).toBeVisible();
    await page.locator("#compose-seed").fill("Triage the inbox, then lock the ledger.");
    await page.locator("#compose-budget").fill("0.50");
    await page.getByRole("button", { name: "Run pipeline" }).click();

    await expect(page.getByText(/budget exhausted/).first()).toBeVisible({
      timeout: 45_000,
    });
    await expect(page.getByText("Tab: $0.29 of $0.50 · exhausted")).toBeVisible({
      timeout: 45_000,
    });
    await expect(page.getByText("skipped", { exact: true })).toHaveCount(1);
    await expect(
      page.getByRole("button", { name: "Run pipeline" })
    ).toBeEnabled({ timeout: 45_000 });
  });

  test("compare bar orchestrates the selected agents", async ({ page }) => {
    await page.goto("/browse");
    const toggles = page.getByRole("button", { name: /^Add .* to compare$/ });
    await toggles.nth(0).click();
    await toggles.nth(1).click();

    const orchestrate = page.getByRole("link", { name: "Orchestrate" });
    await expect(orchestrate).toBeVisible();
    await orchestrate.click();
    await expect(page).toHaveURL(/\/compose\?agents=/);
    await expect(page.getByRole("heading", { name: "Compose pipeline" })).toBeVisible();
  });
});

test.describe("scheduled jobs", () => {
  test("fleet page creates a job and runs it now", async ({ page }) => {
    await login(page, BUYER);
    await ensurePurchase(page, "ledger-lock");

    await page.goto("/dashboard/fleet");
    await expect(page.getByRole("heading", { name: /Fleet/ })).toBeVisible();

    const ledgerCard = page
      .locator("div.rounded-2xl")
      .filter({ has: page.locator('form input[name="agentId"]') })
      .filter({ hasText: "Ledger Lock" })
      .first();
    await expect(ledgerCard).toBeVisible();

    const label = `qa-job-${Date.now()}`;
    await ledgerCard.locator('input[name="label"]').fill(label);
    await ledgerCard.locator('select[name="schedule"]').selectOption("hourly");
    await ledgerCard.locator('textarea[name="prompt"]').fill(
      "Run the month-end reconciliation digest."
    );
    await ledgerCard.getByRole("button", { name: "Add job" }).click();

    await expect(page).toHaveURL(/\/dashboard\/fleet\?created=1/);
    const row = page.locator("tbody tr", { hasText: label }).first();
    await expect(row).toBeVisible();

    await row.getByRole("button", { name: "Run now" }).click();
    await expect(row.getByText("SUCCEEDED")).toBeVisible({ timeout: 20_000 });

    await expect(page.getByText("Daily ledger digest")).toBeVisible();
  });

  test("cron tick honors the shared secret", async ({ request }) => {
    const denied = await request.get("/api/cron/tick", {
      headers: { "x-cron-secret": "nope" },
    });
    expect(denied.status()).toBe(401);

    const ok = await request.get("/api/cron/tick", {
      headers: { "x-cron-secret": "saleha-dev" },
    });
    expect(ok.status()).toBe(200);
    const json = await ok.json();
    expect(json.ok).toBe(true);
    expect(typeof json.ran).toBe("number");
  });

  test("canary cron honors the secret and reports a dry sweep", async ({ request }) => {
    const denied = await request.get("/api/cron/canary", {
      headers: { "x-cron-secret": "nope" },
    });
    expect(denied.status()).toBe(401);

    const ok = await request.get("/api/cron/canary?limit=0", {
      headers: { "x-cron-secret": "saleha-dev" },
    });
    expect(ok.status()).toBe(200);
    const json = await ok.json();
    expect(json.ok).toBe(true);
    expect(json.swept).toBe(0);
    expect(Array.isArray(json.quarantined)).toBe(true);
  });
});

test.describe("gateway channels", () => {
  test("webhook runs an agent and the dashboard logs traffic", async ({ page, request }) => {
    const res = await request.post("/api/gateway/saleha-demo-channel", {
      data: { message: "run inbox-zero-hero triage the inbox" },
    });
    expect(res.status()).toBe(200);
    const json = await res.json();
    expect(json.ok).toBe(true);
    expect(json.reply).toMatch(/completed in \d+ms/);

    const list = await request.post("/api/gateway/saleha-demo-channel", {
      data: { message: "list" },
    });
    expect((await list.json()).reply).toMatch(/• [a-z]+-[a-z]+/);

    const help = await request.post("/api/gateway/saleha-demo-channel", {
      data: { message: "help" },
    });
    expect((await help.json()).reply).toContain("gateway commands");

    const unknown = await request.post("/api/gateway/saleha-demo-channel", {
      data: { message: "jump" },
    });
    expect((await unknown.json()).status).toBe("error");

    const badToken = await request.post("/api/gateway/not-a-real-token", {
      data: { message: "help" },
    });
    expect(badToken.status()).toBe(404);

    await login(page, BUYER);
    await page.goto("/dashboard/gateway");
    await expect(page.getByRole("heading", { name: "Gateway" })).toBeVisible();
    await expect(page.getByText(/\/api\/gateway\/saleha-demo-channel/)).toBeVisible();
    await expect(
      page.getByText("run inbox-zero-hero triage the inbox").first()
    ).toBeVisible();
  });
});

test.describe("outbound webhooks", () => {
  test("endpoint receives a signed delivery", async ({ page, request }) => {
    await login(page, SELLER);
    await page.goto("/dashboard/webhooks");
    await expect(page.getByRole("heading", { name: "Outbound webhooks" })).toBeVisible();

    const origin = new URL(page.url()).origin;
    const runId = `run-${Date.now()}`;
    const sinkUrl = `${origin}/api/webhooks/sink?${runId}`;

    await page.getByLabel("Endpoint URL").fill(sinkUrl);
    await page.getByRole("button", { name: "Add endpoint" }).click();
    await expect(page).toHaveURL(/\/dashboard\/webhooks\?created=1/);

    const baseline = await request.get("/api/webhooks/sink");
    const before = (await baseline.json()) as { receivedAt?: string } | null;

    const endpointCard = page.locator("li").filter({ hasText: sinkUrl }).first();
    await expect(endpointCard).toBeVisible();
    await endpointCard.getByRole("button", { name: "Test" }).click();

    await expect
      .poll(
        async () => {
          const res = await request.get("/api/webhooks/sink");
          const json = (await res.json()) as {
            signature?: string | null;
            receivedAt?: string;
            body?: string;
          } | null;
          if (!json || json.receivedAt === before?.receivedAt) return "waiting";
          const signed = Boolean(json.signature?.startsWith("t="));
          const payload = Boolean(json.body?.includes('"test":true'));
          return signed && payload ? "signed" : "unsigned";
        },
        { timeout: 15_000 }
      )
      .toBe("signed");

    const deliveryRow = page.locator("tbody tr", { hasText: runId }).first();
    await expect(deliveryRow).toBeVisible();
    await expect(deliveryRow).toContainText("DELIVERED");
  });
});

test.describe("payout statements", () => {
  test("serves an authenticated monthly PDF statement", async ({ page, request }) => {
    const now = new Date();
    const month = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;

    const anon = await request.get(`/api/payouts/statement?month=${month}`);
    expect(anon.status()).toBe(401);

    await login(page, SELLER);
    const cookie = await cookieHeader(page);

    const bad = await request.get("/api/payouts/statement?month=2020-99", {
      headers: { cookie },
    });
    expect(bad.status()).toBe(400);

    const res = await request.get(`/api/payouts/statement?month=${month}`, {
      headers: { cookie },
    });
    expect(res.status()).toBe(200);
    expect(res.headers()["content-type"]).toContain("application/pdf");
    expect(res.headers()["content-disposition"]).toContain(`saleha-statement-${month}.pdf`);
    const bytes = await res.body();
    expect(Buffer.from(bytes.slice(0, 5)).toString("latin1")).toBe("%PDF-");
  });
});

test.describe("search modes", () => {
  test("browse exposes a search mode toggle", async ({ page }) => {
    await page.goto("/browse?q=ledger");
    await expect(page.getByText("Search mode:")).toBeVisible({ timeout: 15_000 });

    await page.getByRole("link", { name: "Keyword", exact: true }).click();
    await expect(page).toHaveURL(/mode=keyword/);
    await expect(page.getByText("Search mode:")).toBeVisible();

    await page.getByRole("link", { name: "Hybrid", exact: true }).click();
    await expect(page).toHaveURL(/\/browse\?q=ledger$/);
  });
});
