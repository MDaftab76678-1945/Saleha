import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import type { Prisma } from "@prisma/client";
import { prisma } from "@/lib/db";
import { logger } from "@/lib/logger";

const MAX_ATTEMPTS = 5;
const BACKOFF_MS = [30_000, 120_000, 600_000, 1_800_000];

export function generateWebhookSecret(): string {
  return `whsec_${randomBytes(18).toString("base64url")}`;
}

export function signWebhookPayload(secret: string, timestamp: string, body: string): string {
  return createHmac("sha256", secret).update(`${timestamp}.${body}`).digest("hex");
}

export function verifyWebhookSignature(
  secret: string,
  header: string,
  body: string
): boolean {
  const parts = Object.fromEntries(
    header.split(",").map((piece) => {
      const [k, ...rest] = piece.trim().split("=");
      return [k, rest.join("=")];
    })
  );
  if (!parts.t || !parts.v1) return false;
  const age = Math.abs(Math.floor(Date.now() / 1000) - Number(parts.t));
  if (!Number.isFinite(age) || age > 300) return false;
  const expected = signWebhookPayload(secret, parts.t, body);
  const a = Buffer.from(expected, "hex");
  const b = Buffer.from(parts.v1, "hex");
  return a.length === b.length && timingSafeEqual(a, b);
}

export type RunCompletedEvent = {
  runId: string;
  agentId: string;
  agentSlug: string;
  userId?: string | null;
  durationMs: number;
  sandboxMode: "REAL" | "SIMULATED";
};

async function queueEvent(
  event: string,
  ownerIds: string[],
  payload: Record<string, unknown>
): Promise<void> {
  if (ownerIds.length === 0) return;
  const jsonPayload = payload as Prisma.InputJsonValue;
  const endpoints = await prisma.webhookEndpoint.findMany({
    where: { enabled: true, userId: { in: ownerIds }, events: { contains: event } },
  });
  if (endpoints.length === 0) return;

  for (const endpoint of endpoints) {
    if (!/^https?:\/\//i.test(endpoint.url)) continue;
    const delivery = await prisma.webhookDelivery.create({
      data: { event, payload: jsonPayload, endpointId: endpoint.id },
    });
    const body = JSON.stringify({
      id: delivery.id,
      event,
      createdAt: delivery.createdAt.toISOString(),
      data: payload,
    });
    void attemptDelivery(delivery.id, endpoint.url, endpoint.secret, event, body).catch(
      () => undefined
    );
  }
}

export async function emitRunCompleted(run: RunCompletedEvent): Promise<void> {
  try {
    const agent = await prisma.agent.findUnique({
      where: { id: run.agentId },
      select: { sellerId: true },
    });
    await queueEvent("run.completed", agent ? [agent.sellerId] : [], {
      runId: run.runId,
      agentSlug: run.agentSlug,
      durationMs: run.durationMs,
      sandboxMode: run.sandboxMode,
      triggeredBy: run.userId ?? null,
    });
  } catch (error) {
    logger.warn("webhooks.emit_failed", {
      event: "run.completed",
      error: error instanceof Error ? error.message : "unknown",
    });
  }
}

export async function emitPurchaseCompleted(purchaseId: string): Promise<void> {
  try {
    const purchase = await prisma.purchase.findUnique({
      where: { id: purchaseId },
      include: { agent: { select: { sellerId: true, slug: true } } },
    });
    if (!purchase || purchase.status !== "COMPLETED") return;
    await queueEvent("purchase.completed", [purchase.agent.sellerId], {
      purchaseId: purchase.id,
      agentSlug: purchase.agent.slug,
      amountCents: purchase.amountCents,
      commissionCents: purchase.commissionCents,
      currency: purchase.currency,
      buyerId: purchase.buyerId,
    });
  } catch (error) {
    logger.warn("webhooks.emit_failed", {
      event: "purchase.completed",
      error: error instanceof Error ? error.message : "unknown",
    });
  }
}

async function attemptDelivery(
  deliveryId: string,
  url: string,
  secret: string,
  event: string,
  body: string
): Promise<boolean> {
  const timestamp = String(Math.floor(Date.now() / 1000));
  const signature = signWebhookPayload(secret, timestamp, body);

  let ok = false;
  let responseCode: number | null = null;
  let error: string | null = null;
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: {
        "content-type": "application/json",
        "user-agent": "Saleha-Webhooks/1.0",
        "saleha-event": event,
        "saleha-signature": `t=${timestamp},v1=${signature}`,
      },
      body,
      signal: AbortSignal.timeout(8_000),
      redirect: "manual",
    });
    responseCode = response.status;
    ok = response.ok;
    if (!ok) error = `HTTP ${response.status}`;
  } catch (cause) {
    error = cause instanceof Error ? cause.message.slice(0, 300) : "fetch_failed";
  }

  const delivery = await prisma.webhookDelivery.findUnique({
    where: { id: deliveryId },
    select: { attempts: true },
  });
  if (!delivery) return false;
  const attempts = delivery.attempts + 1;

  if (ok) {
    await prisma.webhookDelivery.update({
      where: { id: deliveryId },
      data: {
        status: "DELIVERED",
        attempts,
        responseCode,
        deliveredAt: new Date(),
        nextAttemptAt: new Date(),
        lastError: null,
      },
    });
    logger.info("webhooks.delivered", { deliveryId, event, attempts });
    return true;
  }

  const exhausted = attempts >= MAX_ATTEMPTS;
  await prisma.webhookDelivery.update({
    where: { id: deliveryId },
    data: {
      status: exhausted ? "FAILED" : "PENDING",
      attempts,
      responseCode,
      lastError: error,
      nextAttemptAt: new Date(
        Date.now() + (BACKOFF_MS[Math.min(attempts - 1, BACKOFF_MS.length - 1)] ?? 1_800_000)
      ),
    },
  });
  if (exhausted) {
    logger.warn("webhooks.dead_lettered", { deliveryId, event, attempts, error });
  }
  return false;
}

export async function deliverPendingWebhooks(): Promise<number> {
  const due = await prisma.webhookDelivery.findMany({
    where: {
      status: "PENDING",
      attempts: { lt: MAX_ATTEMPTS },
      nextAttemptAt: { lte: new Date() },
    },
    take: 10,
    include: { endpoint: { select: { url: true, secret: true } } },
    orderBy: { nextAttemptAt: "asc" },
  });

  let delivered = 0;
  for (const delivery of due) {
    const body = JSON.stringify({
      id: delivery.id,
      event: delivery.event,
      createdAt: delivery.createdAt.toISOString(),
      data: delivery.payload,
    });
    try {
      const ok = await attemptDelivery(
        delivery.id,
        delivery.endpoint.url,
        delivery.endpoint.secret,
        delivery.event,
        body
      );
      if (ok) delivered += 1;
    } catch {
      // attemptDelivery persists its own failures
    }
  }
  return delivered;
}
