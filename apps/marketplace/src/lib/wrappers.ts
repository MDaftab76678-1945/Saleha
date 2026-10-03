import {
  authenticateApiKey,
  chargeApiKey,
  spendCapExceeded,
  unauthorized,
  type AuthenticatedKey,
} from "@/lib/api-auth";
import { prisma } from "@/lib/db";
import { enforceKeyRateLimit, enforceRateLimit } from "@/lib/rate-limit";
import { executeRun } from "@/lib/runner";
import { emitRunCompleted } from "@/lib/webhooks";

export type WrappedAgent = {
  id: string;
  slug: string;
  name: string;
  version: string;
  tagline: string;
  installCommand: string;
  pricing: string;
  priceCents: number | null;
  pricePer1kTokensCents: number;
  sellerId: string;
  status: string;
  demo: unknown;
};

const wrappedAgentSelect = {
  id: true,
  slug: true,
  name: true,
  version: true,
  tagline: true,
  installCommand: true,
  pricing: true,
  priceCents: true,
  pricePer1kTokensCents: true,
  sellerId: true,
  status: true,
  demo: true,
} as const;

export type WrappedAuthz =
  | { ok: false; response: Response }
  | { ok: true; agent: WrappedAgent; key: AuthenticatedKey | null };

/**
 * Shared gate for the auto-wrapping transports (MCP endpoint, A2A endpoint).
 * Free agents: anonymous callers allowed behind an IP bucket. Paid agents:
 * Bearer API key (401) plus a completed license (403 not_purchased) unless the
 * key belongs to the seller. Unpublished/unknown slugs are 404.
 */
export async function authorizeWrappedRun(
  request: Request,
  slug: string,
  bucket: "mcp" | "a2a"
): Promise<WrappedAuthz> {
  const authHeader = request.headers.get("authorization");
  const key = await authenticateApiKey(request);
  if (authHeader && !key) return { ok: false, response: unauthorized() };

  if (key) {
    const limited = enforceKeyRateLimit(request, `${bucket}:${key.id}`, key.rateLimitPerMin);
    if (limited) return { ok: false, response: limited };
  } else {
    const limited = enforceRateLimit(request, `${bucket}:anon`, 60);
    if (limited) return { ok: false, response: limited };
  }

  const agent = await prisma.agent.findUnique({ where: { slug }, select: wrappedAgentSelect });
  if (!agent || agent.status !== "PUBLISHED") {
    return {
      ok: false,
      response: Response.json({ ok: false, error: "not_found" }, { status: 404 }),
    };
  }

  if (agent.pricing !== "FREE" && agent.sellerId !== key?.userId) {
    if (!key) return { ok: false, response: unauthorized() };
    const purchase = await prisma.purchase.findFirst({
      where: { agentId: agent.id, buyerId: key.userId, status: "COMPLETED" },
      select: { id: true },
    });
    if (!purchase) {
      return {
        ok: false,
        response: Response.json(
          {
            ok: false,
            error: "not_purchased",
            message: "Purchase this agent before calling it.",
          },
          { status: 403 }
        ),
      };
    }
  }

  return { ok: true, agent, key };
}

function estimateTokens(text: string): number {
  return Math.ceil(text.length / 4);
}

function baseCentsFor(agent: WrappedAgent): number {
  return agent.pricing === "SUBSCRIPTION"
    ? Math.max(1, Math.round((agent.priceCents ?? 0) * 0.01))
    : 0;
}

/** Daily-spend-cap gate mirroring /api/v1/agents/{slug}/invoke. */
export function checkWrappedSpendCap(
  agent: WrappedAgent,
  input: string,
  key: AuthenticatedKey | null
): Response | null {
  if (!key || key.dailySpendCapCents === null) return null;
  const estimatedTokenCents =
    agent.pricePer1kTokensCents > 0
      ? Math.round((estimateTokens(input) * agent.pricePer1kTokensCents) / 1000)
      : 0;
  const projected = key.spentTodayCents + baseCentsFor(agent) + estimatedTokenCents;
  if (projected > key.dailySpendCapCents) {
    return spendCapExceeded(key.spentTodayCents, key.dailySpendCapCents);
  }
  return null;
}

export type WrappedRunResult = {
  runId: string;
  output: string;
  durationMs: number;
  real: boolean;
};

/**
 * Execute one run for a wrapped transport: PlaygroundRun lifecycle, key
 * billing (charge + usage record) and the run.completed webhook — the same
 * contract invoke enforces, without NDJSON/idempotency/x402 layers.
 */
export async function performWrappedRun(
  agent: WrappedAgent,
  input: string,
  key: AuthenticatedKey | null
): Promise<WrappedRunResult> {
  const run = await prisma.playgroundRun.create({
    data: { status: "QUEUED", input, agentId: agent.id, userId: key?.userId ?? null },
  });

  try {
    const { output, durationMs, real, attestation } = await executeRun(agent, input);
    await prisma.playgroundRun.update({
      where: { id: run.id },
      data: {
        status: "SUCCEEDED",
        output,
        durationMs,
        sandboxMode: real ? "REAL" : "SIMULATED",
        attestation,
      },
    });

    if (key) {
      const inputTokens = estimateTokens(input);
      const outputTokens = estimateTokens(output);
      const tokenCents =
        agent.pricePer1kTokensCents > 0
          ? Math.round(((inputTokens + outputTokens) * agent.pricePer1kTokensCents) / 1000)
          : 0;
      const charge = await chargeApiKey(key, baseCentsFor(agent) + tokenCents);
      await prisma.usageRecord.create({
        data: {
          quantity: 1,
          amountCents: charge.chargedCents,
          inputTokens,
          outputTokens,
          agentId: agent.id,
          userId: key.userId,
        },
      });
    }

    void emitRunCompleted({
      runId: run.id,
      agentId: agent.id,
      agentSlug: agent.slug,
      userId: key?.userId ?? null,
      durationMs,
      sandboxMode: real ? "REAL" : "SIMULATED",
    });

    return { runId: run.id, output, durationMs, real };
  } catch (error) {
    const message = error instanceof Error ? error.message : "run_failed";
    await prisma.playgroundRun
      .update({ where: { id: run.id }, data: { status: "FAILED", error: message } })
      .catch(() => undefined);
    throw error;
  }
}
