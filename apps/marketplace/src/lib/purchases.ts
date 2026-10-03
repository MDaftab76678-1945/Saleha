import { prisma } from "@/lib/db";
import { recordAffiliateConversion } from "@/lib/commerce";
import { emitPurchaseCompleted } from "@/lib/webhooks";

export async function completePurchase(purchaseId: string): Promise<void> {
  const purchase = await prisma.purchase.findUnique({ where: { id: purchaseId } });
  if (!purchase || purchase.status === "COMPLETED") return;

  await prisma.$transaction([
    prisma.purchase.update({
      where: { id: purchaseId },
      data: { status: "COMPLETED" },
    }),
    prisma.agent.update({
      where: { id: purchase.agentId },
      data: { downloads: { increment: 1 } },
    }),
    prisma.agentEvent.create({
      data: { agentId: purchase.agentId, type: "sold", metadata: { purchaseId } },
    }),
  ]);

  await recordAffiliateConversion(purchase.affiliateCode);
  void emitPurchaseCompleted(purchase.id);
}

export async function completePurchaseBySession(sessionId: string): Promise<void> {
  const purchase = await prisma.purchase.findUnique({ where: { stripeSessionId: sessionId } });
  if (!purchase) return;
  await completePurchase(purchase.id);
}
