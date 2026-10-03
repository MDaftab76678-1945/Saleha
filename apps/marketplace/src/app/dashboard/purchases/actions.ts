"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";

export async function openDisputeAction(formData: FormData): Promise<void> {
  const purchaseId = String(formData.get("purchaseId") ?? "");
  const reason = String(formData.get("reason") ?? "").trim();
  const details = String(formData.get("details") ?? "").trim();

  const user = await requireUser("/dashboard/purchases");
  const purchase = await prisma.purchase.findUnique({
    where: { id: purchaseId },
    include: { dispute: { select: { id: true } } },
  });

  if (
    purchase &&
    purchase.buyerId === user.sub &&
    purchase.status === "COMPLETED" &&
    !purchase.dispute &&
    details.length >= 10 &&
    details.length <= 2000 &&
    reason.length >= 3 &&
    reason.length <= 80
  ) {
    await prisma.dispute.create({
      data: { reason, details, purchaseId: purchase.id },
    });
  }

  revalidatePath("/dashboard/purchases");
  redirect("/dashboard/purchases?dispute=opened");
}
