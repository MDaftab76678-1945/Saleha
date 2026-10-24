import { prisma } from "@/lib/db";
import { recordAffiliateConversion } from "@/lib/commerce";
import { emitPurchaseCompleted } from "@/lib/webhooks";
import { issueCloudKeyForPurchase, type IssuedCloudKey } from "@/lib/cloud-keys";

export async function completePurchase(
  purchaseId: string
): Promise<{ cloudKey?: IssuedCloudKey }> {
  const purchase = await prisma.purchase.findUnique({ where: { id: purchaseId } });
  if (!purchase || purchase.status === "COMPLETED") return {};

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

  let cloudKey: IssuedCloudKey | undefined;
  try {
    cloudKey = await issueCloudKeyForPurchase(purchase.id, purchase.buyerId);
  } catch {
    // Non-fatal: key issuance failure does not abort the recorded purchase
  }

  return { cloudKey };
}

export async function completePurchaseBySession(
  sessionId: string
): Promise<{ cloudKey?: IssuedCloudKey }> {
  const purchase = await prisma.purchase.findUnique({ where: { stripeSessionId: sessionId } });
  if (!purchase) return {};
  return await completePurchase(purchase.id);
}

