import { test, expect, type Page } from "@playwright/test";
import { createHash, randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import path from "node:path";
import { PrismaClient } from "@prisma/client";

const envPath = path.join(process.cwd(), ".env");
for (const line of readFileSync(envPath, "utf8").split(/\r?\n/)) {
  const match = line.match(/^([A-Za-z0-9_]+)=(.*)$/);
  if (match && !process.env[match[1]]) {
    process.env[match[1]] = match[2].replace(/^"(.*)"$/, "$1");
  }
}

const prisma = new PrismaClient();

const ADMIN = { email: "admin@saleha.dev", password: "saleha123" };

async function login(page: Page, user: { email: string; password: string }) {
  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(user.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
}

let freeSlug = "";
let paidSlug = "";
let apiKey = "";
let userId = "";

test.beforeAll(async () => {
  const free = await prisma.agent.findFirst({
    where: { status: "PUBLISHED", pricing: "FREE" },
    orderBy: { createdAt: "asc" },
    select: { slug: true },
  });
  const paid = await prisma.agent.findFirst({
    where: { status: "PUBLISHED", pricing: { not: "FREE" } },
    orderBy: { createdAt: "asc" },
    select: { slug: true },
  });
  if (!free || !paid) throw new Error("seed has no published free + paid agents");
  freeSlug = free.slug;
  paidSlug = paid.slug;

  apiKey = `sk_saleha_${randomBytes(24).toString("hex")}`;
  const email = `federation-qa-${Date.now()}@saleha.dev`;
  const user = await prisma.user.create({
    data: { email, passwordHash: "e2e-not-a-login", name: "Federation QA" },
  });
  userId = user.id;
  await prisma.apiKey.create({
    data: {
      name: "federation-qa",
      keyPrefix: apiKey.slice(0, 18),
      keyHash: createHash("sha256").update(apiKey).digest("hex"),
      userId: user.id,
    },
  });
});

test.afterAll(async () => {
  await prisma.registryItem.deleteMany({ where: { externalId: "qa-expense-auditor" } });
  if (userId) await prisma.user.delete({ where: { id: userId } }).catch(() => undefined);
  await prisma.$disconnect();
});

test("A2A agent card is served from both well-known paths", async ({ request }) => {
  for (const file of ["agent.json", "agent-card.json"]) {
    const res = await request.get(`/agents/${freeSlug}/.well-known/${file}`);
    expect(res.status(), file).toBe(200);
    expect(res.headers()["content-type"]).toContain("a2a+json");

    const card = await res.json();
    expect(card.name).toBeTruthy();
    expect(card.version).toBeTruthy();
    expect(card.url).toContain(`/api/a2a/${freeSlug}`);
    expect(card.capabilities.streaming).toBe(false);
    expect(card.defaultInputModes).toContain("text");
    expect(card.defaultOutputModes).toContain("text");
    expect(Array.isArray(card.skills)).toBe(true);
    expect(card.skills[0].id).toBe(freeSlug);
    expect(card.supportsAuthenticatedExtendedCard).toBe(false);
    expect(card["x-saleha"].slug).toBe(freeSlug);
    expect(card["x-saleha"].mcpEndpoint).toContain(`/api/mcp/${freeSlug}`);
    expect(card["x-saleha"].invokeUrl).toContain(`/api/v1/agents/${freeSlug}/invoke`);
    expect(typeof card["x-saleha"].trustScore).toBe("number");
    expect(card.authentication).toBeUndefined();
  }
});

test("A2A card for a paid agent advertises auth, unknown slugs stay 404", async ({ request }) => {
  const paid = await request.get(`/agents/${paidSlug}/.well-known/agent.json`);
  expect(paid.status()).toBe(200);
  const card = await paid.json();
  expect(card.authentication.schemes).toContain("Bearer");
  expect(card.securitySchemes.BearerAuth.scheme).toBe("bearer");
  expect(Array.isArray(card.security)).toBe(true);

  const missing = await request.get("/agents/no-such-agent-xyz/.well-known/agent.json");
  expect(missing.status()).toBe(404);
});

test("MCP wrapper initializes, lists run_agent and runs a free agent", async ({ request }) => {
  const init = await request.post(`/api/mcp/${freeSlug}`, {
    data: {
      jsonrpc: "2.0",
      id: 1,
      method: "initialize",
      params: { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "e2e", version: "0" } },
    },
  });
  expect(init.status()).toBe(200);
  const initBody = await init.json();
  expect(initBody.jsonrpc).toBe("2.0");
  expect(initBody.result.protocolVersion).toBe("2025-06-18");
  expect(initBody.result.serverInfo.name).toContain(freeSlug);
  expect(initBody.result.capabilities.tools).toBeTruthy();

  const notified = await request.post(`/api/mcp/${freeSlug}`, {
    data: { jsonrpc: "2.0", method: "notifications/initialized" },
  });
  expect(notified.status()).toBe(202);

  const list = await request.post(`/api/mcp/${freeSlug}`, {
    data: { jsonrpc: "2.0", id: 2, method: "tools/list" },
  });
  const listBody = await list.json();
  expect(listBody.result.tools).toHaveLength(1);
  expect(listBody.result.tools[0].name).toBe("run_agent");
  expect(listBody.result.tools[0].inputSchema.required).toContain("input");

  const ping = await request.post(`/api/mcp/${freeSlug}`, {
    data: { jsonrpc: "2.0", id: 3, method: "ping" },
  });
  expect((await ping.json()).result).toEqual({});

  const call = await request.post(`/api/mcp/${freeSlug}`, {
    data: {
      jsonrpc: "2.0",
      id: 4,
      method: "tools/call",
      params: { name: "run_agent", arguments: { input: "Summarise the inbox" } },
    },
  });
  expect(call.status()).toBe(200);
  const callBody = await call.json();
  expect(callBody.result.isError).toBe(false);
  expect(callBody.result.content[0].type).toBe("text");
  expect(callBody.result.content[0].text.length).toBeGreaterThan(10);

  const run = await prisma.playgroundRun.findFirst({
    where: { agent: { slug: freeSlug } },
    orderBy: { createdAt: "desc" },
    select: { status: true, input: true },
  });
  expect(run?.status).toBe("SUCCEEDED");
  expect(run?.input).toBe("Summarise the inbox");
});

test("MCP wrapper reports protocol errors as JSON-RPC", async ({ request }) => {
  const unknown = await request.post(`/api/mcp/${freeSlug}`, {
    data: { jsonrpc: "2.0", id: 1, method: "bogus/method" },
  });
  expect(unknown.status()).toBe(200);
  expect((await unknown.json()).error.code).toBe(-32601);

  const badTool = await request.post(`/api/mcp/${freeSlug}`, {
    data: { jsonrpc: "2.0", id: 2, method: "tools/call", params: { name: "nope", arguments: {} } },
  });
  expect((await badTool.json()).error.code).toBe(-32602);

  const noInput = await request.post(`/api/mcp/${freeSlug}`, {
    data: { jsonrpc: "2.0", id: 3, method: "tools/call", params: { name: "run_agent", arguments: {} } },
  });
  expect((await noInput.json()).error.code).toBe(-32602);

  const parse = await request.post(`/api/mcp/${freeSlug}`, {
    data: Buffer.from("{not json"),
    headers: { "content-type": "application/json" },
  });
  expect(parse.status()).toBe(400);
  expect((await parse.json()).error.code).toBe(-32700);

  const get = await request.get(`/api/mcp/${freeSlug}`);
  expect(get.status()).toBe(405);
});

test("MCP wrapper gates paid agents behind key + license", async ({ request }) => {
  const anon = await request.post(`/api/mcp/${paidSlug}`, {
    data: { jsonrpc: "2.0", id: 1, method: "tools/list" },
  });
  expect(anon.status()).toBe(401);
  expect((await anon.json()).error).toBe("unauthorized");

  const keyed = await request.post(`/api/mcp/${paidSlug}`, {
    data: { jsonrpc: "2.0", id: 2, method: "tools/list" },
    headers: { authorization: `Bearer ${apiKey}` },
  });
  expect(keyed.status()).toBe(403);
  expect((await keyed.json()).error).toBe("not_purchased");

  const missing = await request.post("/api/mcp/no-such-agent-xyz", {
    data: { jsonrpc: "2.0", id: 3, method: "tools/list" },
  });
  expect(missing.status()).toBe(404);
});

test("A2A message/send runs a free agent into a completed task", async ({ request }) => {
  const res = await request.post(`/api/a2a/${freeSlug}`, {
    data: {
      jsonrpc: "2.0",
      id: 1,
      method: "message/send",
      params: {
        message: {
          messageId: "msg_e2e_1",
          role: "user",
          parts: [{ type: "text", text: "Run a quick expense audit" }],
        },
      },
    },
  });
  expect(res.status()).toBe(200);
  const body = await res.json();
  expect(body.result.kind).toBe("task");
  expect(body.result.id).toMatch(/^task_/);
  expect(body.result.status.state).toBe("completed");
  expect(body.result.artifacts[0].parts[0].type).toBe("text");
  expect(body.result.artifacts[0].parts[0].text.length).toBeGreaterThan(10);
  expect(typeof body.result.metadata.durationMs).toBe("number");
});

test("A2A endpoint validates methods and gates paid agents", async ({ request }) => {
  const unknown = await request.post(`/api/a2a/${freeSlug}`, {
    data: { jsonrpc: "2.0", id: 1, method: "tasks/get" },
  });
  expect(unknown.status()).toBe(200);
  expect((await unknown.json()).error.code).toBe(-32601);

  const noText = await request.post(`/api/a2a/${freeSlug}`, {
    data: {
      jsonrpc: "2.0",
      id: 2,
      method: "message/send",
      params: { message: { messageId: "msg_e2e_2", role: "user", parts: [{ type: "image", src: "x" }] } },
    },
  });
  expect((await noText.json()).error.code).toBe(-32602);

  const anon = await request.post(`/api/a2a/${paidSlug}`, {
    data: {
      jsonrpc: "2.0",
      id: 3,
      method: "message/send",
      params: { message: { messageId: "m", role: "user", parts: [{ type: "text", text: "hi" }] } },
    },
  });
  expect(anon.status()).toBe(401);

  const get = await request.get(`/api/a2a/${freeSlug}`);
  expect(get.status()).toBe(405);
});

test("admin imports registry items; federated search and browse surface them", async ({ page, request }) => {
  await login(page, ADMIN);
  await page.goto("/admin/fedex");
  await expect(page.getByRole("heading", { name: "Federated registries" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Refresh feeds" })).toBeVisible();

  const payload = JSON.stringify([
    {
      externalId: "qa-expense-auditor",
      name: "Expense Auditor Pro",
      description: "Audits expense reports for fraud signals across every registry",
      url: "https://example.com/expense-auditor",
      tags: ["finance", "audit"],
    },
  ]);
  await page.locator('textarea[name="items"]').fill(payload);
  await page.getByRole("button", { name: "Import items" }).click();
  await expect(page).toHaveURL(/imported=1/);
  await expect(page.getByText("Expense Auditor Pro")).toBeVisible();

  const federated = await request.get("/api/v1/search?q=expense%20audit&scope=federated", {
    headers: { authorization: `Bearer ${apiKey}` },
  });
  expect(federated.status()).toBe(200);
  const fedBody = await federated.json();
  expect(fedBody.ok).toBe(true);
  expect(fedBody.data.scope).toBe("federated");
  const hit = fedBody.data.items.find((item: { name: string }) => item.name === "Expense Auditor Pro");
  expect(hit).toBeTruthy();
  expect(hit.source).toBe("import");
  expect(hit.trustScore).toBeGreaterThanOrEqual(40);
  expect(hit.trustScore).toBeLessThanOrEqual(100);
  expect(typeof hit.similarity).toBe("number");
  expect(typeof hit.trust.label).toBe("string");

  const market = await request.get("/api/v1/search?q=expense%20audit", {
    headers: { authorization: `Bearer ${apiKey}` },
  });
  const marketBody = await market.json();
  expect(marketBody.data.scope).toBe("marketplace");
  expect(Array.isArray(marketBody.data.agents)).toBe(true);
  expect(marketBody.data.items).toEqual([]);
  expect(typeof marketBody.data.pagination.total).toBe("number");

  const anon = await request.get("/api/v1/search?q=anything");
  expect(anon.status()).toBe(401);

  const browseScoped = await request.get("/browse?scope=all&q=expense%20audit");
  const scopedHtml = await browseScoped.text();
  expect(scopedHtml).toContain("Registry results");
  expect(scopedHtml).toContain("Expense Auditor Pro");

  const browseDefault = await request.get("/browse?q=expense%20audit");
  expect(await browseDefault.text()).not.toContain("Registry results");
});
