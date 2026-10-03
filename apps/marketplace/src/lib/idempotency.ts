import { Prisma } from "@prisma/client";
import { prisma } from "@/lib/db";

export type IdempotencyOutcome =
  | { kind: "replay"; response: unknown }
  | { kind: "in_progress" }
  | { kind: "begin"; recordId: string };

const STALE_MS = 60_000;

export async function beginIdempotency(
  userId: string,
  scope: string,
  idemKey: string
): Promise<IdempotencyOutcome> {
  const existing = await prisma.idempotencyKey.findUnique({
    where: { userId_scope_idemKey: { userId, scope, idemKey } },
  });

  if (existing) {
    if (existing.status === "COMPLETED") {
      return { kind: "replay", response: existing.response };
    }
    const stale = Date.now() - existing.createdAt.getTime() > STALE_MS;
    if (!stale) return { kind: "in_progress" };
    await prisma.idempotencyKey.update({
      where: { id: existing.id },
      data: { status: "PROCESSING", createdAt: new Date(), response: Prisma.DbNull },
    });
    return { kind: "begin", recordId: existing.id };
  }

  try {
    const record = await prisma.idempotencyKey.create({
      data: { userId, scope, idemKey, status: "PROCESSING" },
    });
    return { kind: "begin", recordId: record.id };
  } catch {
    return { kind: "in_progress" };
  }
}

export async function completeIdempotency(recordId: string, response: unknown): Promise<void> {
  await prisma.idempotencyKey.update({
    where: { id: recordId },
    data: { status: "COMPLETED", response: response as Prisma.InputJsonValue, completedAt: new Date() },
  });
}

export async function failIdempotency(recordId: string): Promise<void> {
  await prisma.idempotencyKey.deleteMany({ where: { id: recordId, status: "PROCESSING" } });
}

export function idempotencyConflict(): Response {
  return Response.json(
    {
      ok: false,
      error: "idempotency_conflict",
      message: "A request with this Idempotency-Key is still in flight. Retry shortly.",
    },
    { status: 409 }
  );
}
