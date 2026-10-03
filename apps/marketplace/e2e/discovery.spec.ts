import { test, expect, type Page } from "@playwright/test";

const SELLER = { email: "seller@saleha.dev", password: "saleha123" };
const ADMIN = { email: "admin@saleha.dev", password: "saleha123" };

async function login(page: Page, user: { email: string; password: string }) {
  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(user.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
}

test.describe("agentic discovery", () => {
  test("llms.txt serves a markdown index", async ({ request }) => {
    const res = await request.get("/llms.txt");
    expect(res.status()).toBe(200);
    expect(res.headers()["content-type"]).toContain("text/markdown");
    const body = await res.text();
    expect(body.startsWith("# Saleha")).toBe(true);
    expect(body).toContain("## Documentation");
    expect(body).toContain("## Featured agents");
    expect(body).toContain("## APIs");
    expect(body).toMatch(/\]\(https?:\/\//);
  });

  test("robots.txt allows AI crawlers and records discovery files", async ({ request }) => {
    const res = await request.get("/robots.txt");
    expect(res.status()).toBe(200);
    expect(res.headers()["content-type"]).toContain("text/plain");
    const body = await res.text();
    expect(body).toContain("User-agent: GPTBot");
    expect(body).toContain("User-agent: OAI-SearchBot");
    expect(body).toContain("User-agent: SemrushBot");
    expect(body).toContain("Disallow: /dashboard");
    expect(body).toContain("Sitemap:");
    expect(body).toContain("LLM-Context:");
    expect(body).toContain("Agentmap:");
  });

  test("agents.txt and agents.json announce capabilities", async ({ request }) => {
    const txt = await request.get("/agents.txt");
    expect(txt.status()).toBe(200);
    expect(txt.headers()["content-type"]).toContain("text/plain");
    expect(txt.headers()["access-control-allow-origin"]).toBe("*");
    const body = await txt.text();
    expect(body).toContain("# Standard: https://agents-txt.com");
    expect(body).toContain("Authorization: x-api-key");

    const json = await request.get("/agents.json");
    expect(json.status()).toBe(200);
    expect(json.headers()["content-type"]).toContain("application/json");
    expect(json.headers()["access-control-allow-origin"]).toBe("*");
    const parsed = await json.json();
    expect(parsed.version).toBe("1.0");
    expect(parsed.site.name).toBe("Saleha");
    expect(parsed.authorization.protocols).toContain("x-api-key");
  });

  test("AI catalog exposes entries at both well-known paths", async ({ request }) => {
    for (const path of ["/.well-known/ai-catalog.json", "/.well-known/ard.json"]) {
      const res = await request.get(path);
      expect(res.status(), path).toBe(200);
      const parsed = await res.json();
      expect(parsed.specVersion, path).toBeTruthy();
      expect(Array.isArray(parsed.entries), path).toBe(true);
      expect(parsed.entries.length, path).toBeGreaterThanOrEqual(3);
      const first = parsed.entries[0];
      expect(first.identifier).toContain("urn:saleha:");
      expect(first.mediaType).toBe(first.type);
      expect(first.url).toMatch(/^https?:\/\//);
      expect(first.representativeQueries.length).toBeGreaterThanOrEqual(2);
    }
  });

  test("listings serve markdown mirrors", async ({ request }) => {
    const res = await request.get("/md/agents/inbox-zero-hero");
    expect(res.status()).toBe(200);
    expect(res.headers()["content-type"]).toContain("text/markdown");
    const body = await res.text();
    expect(body.startsWith("# ")).toBe(true);
    expect(body).toContain("## Links");

    const missing = await request.get("/md/agents/does-not-exist");
    expect(missing.status()).toBe(404);
    const bad = await request.get("/md/unknown/something");
    expect(bad.status()).toBe(404);
  });

  test("structured data is present on listings and home", async ({ page }) => {
    await page.goto("/");
    const homeHtml = await page.content();
    expect(homeHtml).toContain('"@type":"WebSite"');
    expect(homeHtml).toContain("SearchAction");

    await page.goto("/agents/inbox-zero-hero");
    const agentHtml = await page.content();
    expect(agentHtml).toContain('"@type":"SoftwareApplication"');
    expect(agentHtml).toMatch(/"url":"https?:\/\/[^"]+\/agents\/inbox-zero-hero"/);
  });

  test("sitemap includes documentation routes", async ({ request }) => {
    const res = await request.get("/sitemap.xml");
    expect(res.status()).toBe(200);
    const body = await res.text();
    expect(body).toContain("/docs");
    expect(body).toContain("/docs/registry-runbook");
    expect(body).toContain("/security");
  });

  test("admin duplicate detection page works", async ({ page }) => {
    await login(page, ADMIN);
    await page.goto("/admin/duplicates");
    await expect(page.getByRole("heading", { name: "Duplicate detection" })).toBeVisible();
    await expect(
      page.getByText("No near-duplicates found").or(page.getByText("% similar")).first()
    ).toBeVisible();
  });

  test("seller sees the agent-readiness score on edit", async ({ page }) => {
    await login(page, SELLER);
    await page.goto("/dashboard/agents");
    await page.getByRole("link", { name: "Edit" }).first().click();
    await expect(page.getByText("Agent-readiness")).toBeVisible();
    await expect(page.getByText(/\/100/).first()).toBeVisible();
  });
});
