import { test, expect } from "@playwright/test";
import { createHmac } from "node:crypto";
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

const NETWORK = "eip155:84532";
const ASSET = "0x036CbD53842c5426634e7929541eC2318f3dCF7e";
const PRICE_CENTS = 50;
const PAYER = "0x1111111111111111111111111111111111111111";

let slug = "";

function uniqueNonce(): string {
  return `n_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`;
}

function paymentHeader(options: {
  nonce: string;
  value?: string;
  from?: string;
  to?: string;
  badSignature?: boolean;
}): string {
  const from = options.from ?? PAYER;
  const to = options.to ?? (process.env.X402_PAY_TO as string);
  const value = options.value ?? String(PRICE_CENTS * 10_000);
  const validBefore = Math.floor(Date.now() / 1000) + 300;
  const message = [
    NETWORK.toLowerCase(),
    ASSET.toLowerCase(),
    from.toLowerCase(),
    to.toLowerCase(),
    value,
    options.nonce,
  ].join("|");
  let signature = createHmac("sha256", process.env.AUTH_SECRET ?? "")
    .update(message)
    .digest("hex");
  if (options.badSignature) signature = "ff".repeat(32);
  const payload = {
    x402Version: 2,
    scheme: "exact",
    network: NETWORK,
    payload: {
      signature,
      authorization: {
        from,
        to,
        value,
        validAfter: "0",
        validBefore: String(validBefore),
        nonce: options.nonce,
      },
    },
  };
  return Buffer.from(JSON.stringify(payload)).toString("base64");
}

function decodeSettlement(header: string | undefined): Record<string, unknown> {
  expect(header).toBeTruthy();
  return JSON.parse(Buffer.from(header as string, "base64").toString("utf8")) as Record<
    string,
    unknown
  >;
}

test.beforeAll(async () => {
  const agent = await prisma.agent.findFirst({
    where: { status: "PUBLISHED", pricing: { not: "FREE" } },
    orderBy: { createdAt: "asc" },
  });
  if (!agent) throw new Error("seed has no published paid agent");
  slug = agent.slug;
  await prisma.agent.update({
    where: { id: agent.id },
    data: { pricePerCallCents: PRICE_CENTS },
  });
});

test.afterAll(async () => {
  if (slug) {
    await prisma.agent.updateMany({ where: { slug }, data: { pricePerCallCents: null } });
  }
  await prisma.$disconnect();
});

test("anonymous invoke of a priced agent gets a 402 x402 challenge", async ({ request }) => {
  const res = await request.post(`/api/v1/agents/${slug}/invoke`, {
    data: { input: "hello" },
  });
  expect(res.status()).toBe(402);

  const body = await res.json();
  expect(body.ok).toBe(false);
  expect(body.error).toBe("payment_required");
  expect(body.x402Version).toBe(1);
  expect(body.accepts[0].scheme).toBe("exact");
  expect(body.accepts[0].maxAmountRequired).toBe(String(PRICE_CENTS * 10_000));
  expect(body.accepts[0].payTo).toBe(process.env.X402_PAY_TO);

  const v2 = decodeSettlement(res.headers()["payment-required"]);
  expect(v2.x402Version).toBe(2);
  const accepts = (v2 as { accepts?: Array<Record<string, unknown>> }).accepts;
  expect(accepts).toBeTruthy();
  expect(accepts![0].scheme).toBe("exact");
  expect(accepts![0].network).toBe(NETWORK);
  expect(accepts![0].asset).toBe(ASSET);
  expect(accepts![0].payTo).toBe(process.env.X402_PAY_TO);
  expect(accepts![0].amount).toBe(String(PRICE_CENTS * 10_000));
  expect((accepts![0].extra as { name: string }).name).toBe("USDC");
  const resource = (v2 as { resource?: { url?: string } }).resource;
  expect(resource?.url).toContain(`/api/v1/agents/${slug}/invoke`);
});

test("valid test-mode payment settles and streams the run", async ({ request }) => {
  const nonce = uniqueNonce();
  const res = await request.post(`/api/v1/agents/${slug}/invoke`, {
    data: { input: "Summarize Saleha in one line" },
    headers: { "PAYMENT-SIGNATURE": paymentHeader({ nonce }) },
  });
  expect(res.status()).toBe(200);
  expect(res.headers()["content-type"]).toContain("application/x-ndjson");

  const settlement = decodeSettlement(res.headers()["payment-response"]);
  expect(settlement.success).toBe(true);
  expect(settlement.payer).toBe(PAYER);
  expect(String(settlement.transaction)).toMatch(/^0x[0-9a-f]{64}$/);
  const legacy = decodeSettlement(res.headers()["x-payment-response"]);
  expect(legacy.success).toBe(true);

  const text = await res.text();
  expect(text).toContain('"type":"done"');

  const row = await prisma.x402Payment.findUnique({ where: { nonce } });
  expect(row).not.toBeNull();
  expect(row?.amountCents).toBe(PRICE_CENTS);
  expect(row?.payer).toBe(PAYER);
  expect(row?.testMode).toBe(true);
  expect(row?.runId).toBeTruthy();

  const usage = await prisma.usageRecord.findFirst({
    where: { agent: { slug }, amountCents: PRICE_CENTS, userId: null },
    orderBy: { createdAt: "desc" },
  });
  expect(usage).not.toBeNull();
});

test("replayed nonce is rejected", async ({ request }) => {
  const nonce = uniqueNonce();
  const first = await request.post(`/api/v1/agents/${slug}/invoke`, {
    data: { input: "first use" },
    headers: { "PAYMENT-SIGNATURE": paymentHeader({ nonce }) },
  });
  expect(first.status()).toBe(200);
  await first.text();

  const replay = await request.post(`/api/v1/agents/${slug}/invoke`, {
    data: { input: "second use" },
    headers: { "PAYMENT-SIGNATURE": paymentHeader({ nonce }) },
  });
  expect(replay.status()).toBe(402);
  const body = await replay.json();
  expect(body.error).toBe("nonce_already_used");
  const settlement = decodeSettlement(replay.headers()["payment-response"]);
  expect(settlement.success).toBe(false);
  expect(settlement.error).toBe("nonce_already_used");
});

test("bad signature and insufficient amount are rejected", async ({ request }) => {
  const bad = await request.post(`/api/v1/agents/${slug}/invoke`, {
    data: { input: "hello" },
    headers: { "PAYMENT-SIGNATURE": paymentHeader({ nonce: uniqueNonce(), badSignature: true }) },
  });
  expect(bad.status()).toBe(402);
  expect((await bad.json()).error).toBe("invalid_signature");

  const cheap = await request.post(`/api/v1/agents/${slug}/invoke`, {
    data: { input: "hello" },
    headers: {
      "PAYMENT-SIGNATURE": paymentHeader({
        nonce: uniqueNonce(),
        value: String((PRICE_CENTS - 10) * 10_000),
      }),
    },
  });
  expect(cheap.status()).toBe(402);
  expect((await cheap.json()).error).toBe("insufficient_amount");
});

test("free agents still require an API key and unknown slugs stay 401", async ({ request }) => {
  const free = await prisma.agent.findFirst({
    where: { status: "PUBLISHED", pricing: "FREE" },
    orderBy: { createdAt: "asc" },
    select: { slug: true },
  });
  expect(free).not.toBeNull();

  const freeRes = await request.post(`/api/v1/agents/${free!.slug}/invoke`, {
    data: { input: "hello" },
  });
  expect(freeRes.status()).toBe(401);
  expect((await freeRes.json()).error).toBe("unauthorized");

  const missing = await request.post(`/api/v1/agents/no-such-agent-xyz/invoke`, {
    data: { input: "hello" },
  });
  expect(missing.status()).toBe(401);
});

test("discovery files advertise x402 payments", async ({ request }) => {
  const txt = await request.get("/agents.txt");
  expect(txt.status()).toBe(200);
  const body = await txt.text();
  expect(body).toContain("Payments: x402");
  expect(body).toContain(`Pay-to: ${process.env.X402_PAY_TO}`);

  const json = await request.get("/agents.json");
  expect(json.status()).toBe(200);
  const parsed = await json.json();
  expect(parsed.payments.protocols).toContain("x402");
  expect(parsed.payments.payTo).toBe(process.env.X402_PAY_TO);
  expect(parsed.payments.network).toBe(NETWORK);
});
