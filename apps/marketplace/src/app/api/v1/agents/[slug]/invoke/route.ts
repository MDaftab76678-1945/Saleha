import { NextRequest } from "next/server";
import { inputLimit } from "@/lib/sandbox-exec";
import { Prisma } from "@prisma/client";
import {
  authenticateApiKey,
  chargeApiKey,
  spendCapExceeded,
  unauthorized,
} from "@/lib/api-auth";
import { prisma } from "@/lib/db";
import {
  beginIdempotency,
  completeIdempotency,
  failIdempotency,
  idempotencyConflict,
} from "@/lib/idempotency";
import { enforceKeyRateLimit, enforceRateLimit } from "@/lib/rate-limit";
import { executeRun } from "@/lib/runner";
import { emitRunCompleted } from "@/lib/webhooks";
import {
  paymentRequiredResponse,
  paymentResponseHeaders,
  verifyAndSettlePayment,
  getX402Config,
  type ChallengeInput,
  type VerifiedPayment,
  type X402Config,
} from "@/lib/x402";

export const dynamic = "force-dynamic";

const encoder = new TextEncoder();

function ndjson(payload: unknown): Uint8Array {
  return encoder.encode(`${JSON.stringify(payload)}\n`);
}

function estimateTokens(text: string): number {
  return Math.ceil(text.length / 4);
}

type StoredInvoke = { runId: string; output: string; durationMs: number; agent: string };

function replayStream(stored: StoredInvoke): Response {
  let body = "";
  for (const line of stored.output.split("\n")) {
    body += `${JSON.stringify({ type: "line", line })}\n`;
  }
  body += `${JSON.stringify({ type: "done", runId: stored.runId, durationMs: stored.durationMs, agent: stored.agent })}\n`;
  return new Response(body, {
    headers: {
      "content-type": "application/x-ndjson; charset=utf-8",
      "cache-control": "no-store",
      "idempotency-replayed": "true",
    },
  });
}

type InvokeAgent = {
  id: string;
  slug: string;
  name: string;
  pricing: string;
  pricePerCallCents: number | null;
  sellerId: string;
};

async function settlePaymentForAgent(
  agent: InvokeAgent,
  paymentRaw: string,
  config: X402Config,
  input: ChallengeInput
): Promise<{ payment: VerifiedPayment; paymentId: string } | { failure: string }> {
  const result = await verifyAndSettlePayment({ config, raw: paymentRaw, input });
  if (!result.ok) return { failure: result.reason };

  try {
    const row = await prisma.x402Payment.create({
      data: {
        network: result.payment.network,
        scheme: "exact",
        payer: result.payment.payer,
        nonce: result.payment.nonce,
        amount: result.payment.amount,
        amountCents: result.payment.amountCents,
        asset: result.payment.asset,
        payTo: config.payTo,
        txHash: result.payment.txHash,
        testMode: result.payment.testMode,
        status: "SETTLED",
        agentId: agent.id,
      },
    });
    return { payment: result.payment, paymentId: row.id };
  } catch (error) {
    if (
      error instanceof Prisma.PrismaClientKnownRequestError &&
      error.code === "P2002"
    ) {
      return { failure: "nonce_already_used" };
    }
    throw error;
  }
}

export async function POST(
  request: NextRequest,
  ctx: { params: Promise<{ slug: string }> }
) {
  const { slug } = await ctx.params;
  const authHeader = request.headers.get("authorization");
  const key = await authenticateApiKey(request);
  if (authHeader && !key) return unauthorized();

  const paymentRaw =
    request.headers.get("payment-signature") ?? request.headers.get("x-payment");
  const config = getX402Config();
  const resourceUrl = `${request.nextUrl.origin}/api/v1/agents/${slug}/invoke`;

  if (key) {
    const limited = enforceKeyRateLimit(
      request,
      `v1:invoke:${key.id}`,
      key.rateLimitPerMin
    );
    if (limited) return limited;
  } else {
    const limited = enforceRateLimit(request, "v1:invoke:anon", 60);
    if (limited) return limited;
  }

  if (!key && !paymentRaw) {
    if (config) {
      const probe = await prisma.agent.findUnique({
        where: { slug },
        select: {
          name: true,
          status: true,
          pricing: true,
          pricePerCallCents: true,
        },
      });
      if (
        probe &&
        probe.status === "PUBLISHED" &&
        probe.pricing !== "FREE" &&
        (probe.pricePerCallCents ?? 0) > 0
      ) {
        return paymentRequiredResponse({
          config,
          amountCents: probe.pricePerCallCents ?? 0,
          resourceUrl,
          description: `Pay-per-invoke access to ${probe.name}`,
          serviceName: probe.name,
        });
      }
    }
    return unauthorized();
  }

  const agent = await prisma.agent.findUnique({
    where: { slug },
    select: {
      id: true,
      slug: true,
      name: true,
      version: true,
      tagline: true,
      installCommand: true,
      status: true,
      demo: true,
      pricing: true,
      priceCents: true,
      pricePer1kTokensCents: true,
      pricePerCallCents: true,
      sellerId: true,
    },
  });

  if (!agent || agent.status !== "PUBLISHED") {
    return Response.json({ ok: false, error: "not_found" }, { status: 404 });
  }

  let payment: VerifiedPayment | null = null;
  let paymentId: string | null = null;

  const challengeFor = (cfg: X402Config): ChallengeInput => ({
    config: cfg,
    amountCents: agent.pricePerCallCents ?? 0,
    resourceUrl,
    description: `Pay-per-invoke access to ${agent.name}`,
    serviceName: agent.name,
  });

  if (key && agent.pricing !== "FREE" && agent.sellerId !== key.userId) {
    const purchase = await prisma.purchase.findFirst({
      where: { agentId: agent.id, buyerId: key.userId, status: "COMPLETED" },
      select: { id: true },
    });
    if (!purchase) {
      if (config && paymentRaw && (agent.pricePerCallCents ?? 0) > 0) {
        const settled = await settlePaymentForAgent(
          agent,
          paymentRaw,
          config,
          challengeFor(config)
        );
        if ("failure" in settled) {
          return paymentRequiredResponse(challengeFor(config), settled.failure);
        }
        payment = settled.payment;
        paymentId = settled.paymentId;
      } else {
        return Response.json(
          {
            ok: false,
            error: "not_purchased",
            message: "Purchase this agent before invoking it.",
          },
          { status: 403 }
        );
      }
    }
  }

  if (!key && paymentRaw) {
    if (
      !config ||
      agent.pricing === "FREE" ||
      (agent.pricePerCallCents ?? 0) <= 0
    ) {
      return unauthorized();
    }
    const settled = await settlePaymentForAgent(
      agent,
      paymentRaw,
      config,
      challengeFor(config)
    );
    if ("failure" in settled) {
      return paymentRequiredResponse(challengeFor(config), settled.failure);
    }
    payment = settled.payment;
    paymentId = settled.paymentId;
  }

  const body = (await request.json().catch(() => ({}))) as { input?: unknown };
  const input = String(body.input ?? "").trim().slice(0, inputLimit(slug));
  if (!input) {
    return Response.json({ ok: false, error: "input_required" }, { status: 400 });
  }

  const baseCents =
    agent.pricing === "SUBSCRIPTION"
      ? Math.max(1, Math.round((agent.priceCents ?? 0) * 0.01))
      : 0;
  const estimatedTokenCents =
    agent.pricePer1kTokensCents > 0
      ? Math.round((estimateTokens(input) * agent.pricePer1kTokensCents) / 1000)
      : 0;
  if (
    key &&
    key.dailySpendCapCents !== null &&
    key.spentTodayCents + baseCents + estimatedTokenCents > key.dailySpendCapCents
  ) {
    return spendCapExceeded(key.spentTodayCents, key.dailySpendCapCents);
  }

  const idemHeader = request.headers.get("idempotency-key");
  let idemRecordId: string | null = null;
  if (key && idemHeader) {
    const outcome = await beginIdempotency(
      key.userId,
      `invoke:${slug}`,
      idemHeader.slice(0, 200)
    );
    if (outcome.kind === "replay") {
      return replayStream(outcome.response as StoredInvoke);
    }
    if (outcome.kind === "in_progress") return idempotencyConflict();
    idemRecordId = outcome.recordId;
  }

  const run = await prisma.playgroundRun.create({
    data: {
      status: "QUEUED",
      input,
      agentId: agent.id,
      userId: key?.userId ?? null,
    },
  });

  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      try {
        const { output, durationMs, real, attestation } = await executeRun(agent, input);
        const lines = output.split("\n");
        for (const line of lines) {
          controller.enqueue(ndjson({ type: "line", line }));
          await new Promise((resolve) => setTimeout(resolve, 45));
        }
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

        const inputTokens = estimateTokens(input);
        const outputTokens = estimateTokens(output);

        if (key) {
          const tokenCents =
            agent.pricePer1kTokensCents > 0
              ? Math.round(
                  (((inputTokens + outputTokens) * agent.pricePer1kTokensCents) / 1000)
                )
              : 0;
          const charge = await chargeApiKey(key, baseCents + tokenCents);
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
        } else if (payment) {
          await prisma.usageRecord.create({
            data: {
              quantity: 1,
              amountCents: payment.amountCents,
              inputTokens,
              outputTokens,
              agentId: agent.id,
              userId: null,
            },
          });
          if (paymentId) {
            await prisma.x402Payment
              .update({ where: { id: paymentId }, data: { runId: run.id } })
              .catch(() => undefined);
          }
        }

        if (idemRecordId) {
          await completeIdempotency(idemRecordId, {
            runId: run.id,
            output,
            durationMs,
            agent: agent.slug,
          }).catch(() => undefined);
        }
        void emitRunCompleted({
          runId: run.id,
          agentId: agent.id,
          agentSlug: agent.slug,
          userId: key?.userId ?? null,
          durationMs,
          sandboxMode: real ? "REAL" : "SIMULATED",
        });

        controller.enqueue(
          ndjson({ type: "done", runId: run.id, durationMs, agent: agent.slug })
        );
      } catch (error) {
        const message = error instanceof Error ? error.message : "run_failed";
        await prisma.playgroundRun
          .update({ where: { id: run.id }, data: { status: "FAILED", error: message } })
          .catch(() => undefined);
        if (idemRecordId) await failIdempotency(idemRecordId).catch(() => undefined);
        controller.enqueue(ndjson({ type: "error", message }));
      } finally {
        controller.close();
      }
    },
  });

  const headers: Record<string, string> = {
    "content-type": "application/x-ndjson; charset=utf-8",
    "cache-control": "no-store",
  };
  if (payment && config) {
    Object.assign(headers, paymentResponseHeaders(config, payment));
  }

  return new Response(stream, { headers });
}
