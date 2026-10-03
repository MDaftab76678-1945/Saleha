import { prisma } from "@/lib/db";

export async function audit(
  actorId: string | null | undefined,
  action: string,
  meta?: Record<string, unknown>
): Promise<void> {
  await prisma.auditLog
    .create({
      data: {
        actorId: actorId ?? null,
        action,
        meta: meta as never,
      },
    })
    .catch(() => undefined);
}
