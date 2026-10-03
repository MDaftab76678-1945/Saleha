import { prisma } from "@/lib/db";

export const TRIAL_RUN_LIMIT = 3;
const TRIAL_WINDOW_MS = 24 * 60 * 60 * 1000;

export async function playgroundRunsAllowed(
  agentId: string,
  sellerId: string,
  userId: string
): Promise<boolean> {
  if (userId === sellerId) return true;

  const purchase = await prisma.purchase.findFirst({
    where: { agentId, buyerId: userId, status: "COMPLETED" },
    select: { id: true },
  });
  if (purchase) return true;

  const used = await prisma.playgroundRun.count({
    where: { agentId, userId, createdAt: { gte: new Date(Date.now() - TRIAL_WINDOW_MS) } },
  });
  return used < TRIAL_RUN_LIMIT;
}
