import { createHash } from "node:crypto";
import { prisma } from "@/lib/db";

export type AuthenticatedKey = {
  id: string;
  userId: string;
  keyPrefix: string;
  rateLimitPerMin: number;
  dailySpendCapCents: number | null;
  spentTodayCents: number;
};

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

export async function authenticateApiKey(request: Request): Promise<AuthenticatedKey | null> {
  const header = request.headers.get("authorization") ?? "";
  const match = header.match(/^Bearer\s+(\S+)$/);
  if (!match) return null;

  const keyHash = createHash("sha256").update(match[1]).digest("hex");
  const key = await prisma.apiKey.findFirst({ where: { keyHash, revokedAt: null } });
  if (!key) return null;

  const day = today();
  const rolled = key.spendDay !== day;
  const updated = await prisma.apiKey.update({
    where: { id: key.id },
    data: {
      lastUsedAt: new Date(),
      ...(rolled ? { spendDay: day, spentTodayCents: 0 } : {}),
    },
  });

  return {
    id: updated.id,
    userId: updated.userId,
    keyPrefix: updated.keyPrefix,
    rateLimitPerMin: updated.rateLimitPerMin,
    dailySpendCapCents: updated.dailySpendCapCents,
    spentTodayCents: updated.spentTodayCents,
  };
}

export function unauthorized(): Response {
  return Response.json(
    { ok: false, error: "unauthorized", message: "Provide a valid API key: Authorization: Bearer sk_saleha_…" },
    { status: 401, headers: { "WWW-Authenticate": "Bearer" } }
  );
}

export function spendCapExceeded(spentToday: number, cap: number): Response {
  return Response.json(
    {
      ok: false,
      error: "spend_cap_exceeded",
      message: `Daily spend cap reached ($${(spentToday / 100).toFixed(2)} of $${(cap / 100).toFixed(2)}). Resets at midnight UTC.`,
      spentTodayCents: spentToday,
      dailySpendCapCents: cap,
    },
    { status: 402 }
  );
}

export async function chargeApiKey(
  key: AuthenticatedKey,
  amountCents: number
): Promise<{ ok: boolean; chargedCents: number; spentTodayCents: number }> {
  const day = today();
  const current = await prisma.apiKey.findUnique({
    where: { id: key.id },
    select: { spentTodayCents: true, spendDay: true, dailySpendCapCents: true },
  });
  if (!current) return { ok: false, chargedCents: 0, spentTodayCents: 0 };

  const spentBase = current.spendDay === day ? current.spentTodayCents : 0;
  const cap = current.dailySpendCapCents;
  const remaining = cap === null ? amountCents : Math.max(0, Math.min(amountCents, cap - spentBase));
  const spent = spentBase + remaining;

  await prisma.apiKey.update({
    where: { id: key.id },
    data: { spentTodayCents: spent, spendDay: day },
  });
  return { ok: true, chargedCents: remaining, spentTodayCents: spent };
}
