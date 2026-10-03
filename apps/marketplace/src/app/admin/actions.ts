"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { prisma } from "@/lib/db";
import { requireAdmin } from "@/lib/auth";
import { audit } from "@/lib/audit";
import type { Role } from "@prisma/client";

async function recomputeRating(agentId: string): Promise<void> {
  const published = await prisma.review.findMany({
    where: { agentId, status: "PUBLISHED" },
    select: { rating: true },
  });
  const count = published.length;
  const average =
    count === 0 ? 0 : Math.round((published.reduce((s, r) => s + r.rating, 0) / count) * 100) / 100;

  await prisma.agent.update({
    where: { id: agentId },
    data: { ratingAverage: average, ratingCount: count },
  });
}

export async function approveListingAction(formData: FormData): Promise<void> {
  const admin = await requireAdmin();
  const agentId = String(formData.get("agentId") ?? "");

  const agent = await prisma.agent.findUnique({ where: { id: agentId } });
  if (!agent || agent.status !== "PENDING") redirect("/admin/listings");

  await prisma.$transaction([
    prisma.agent.update({ where: { id: agentId }, data: { status: "PUBLISHED" } }),
    prisma.agentEvent.create({ data: { agentId, type: "approved", metadata: { by: "admin" } } }),
  ]);
  await audit(admin.sub, "listing.approve", { agentId, slug: agent.slug });

  revalidatePath("/admin/listings");
  revalidatePath(`/agents/${agent.slug}`);
  redirect("/admin/listings?approved=1");
}

export async function rejectListingAction(formData: FormData): Promise<void> {
  const admin = await requireAdmin();
  const agentId = String(formData.get("agentId") ?? "");
  const note = String(formData.get("note") ?? "").trim().slice(0, 500);

  const agent = await prisma.agent.findUnique({ where: { id: agentId } });
  if (!agent || agent.status !== "PENDING") redirect("/admin/listings");

  await prisma.$transaction([
    prisma.agent.update({ where: { id: agentId }, data: { status: "DRAFT" } }),
    prisma.agentEvent.create({
      data: { agentId, type: "rejected", metadata: { note: note || "No reason given" } },
    }),
  ]);
  await audit(admin.sub, "listing.reject", { agentId, slug: agent.slug });

  revalidatePath("/admin/listings");
  redirect("/admin/listings?rejected=1");
}

export async function publishReviewAction(formData: FormData): Promise<void> {
  const admin = await requireAdmin();
  const reviewId = String(formData.get("reviewId") ?? "");

  const review = await prisma.review.findUnique({ where: { id: reviewId } });
  if (!review) redirect("/admin/reviews");

  await prisma.review.update({ where: { id: reviewId }, data: { status: "PUBLISHED" } });
  await recomputeRating(review.agentId);
  await audit(admin.sub, "review.publish", { reviewId, agentId: review.agentId });

  revalidatePath("/admin/reviews");
  revalidatePath(`/agents/${review.agentId}`);
  redirect("/admin/reviews?published=1");
}

export async function hideReviewAction(formData: FormData): Promise<void> {
  const admin = await requireAdmin();
  const reviewId = String(formData.get("reviewId") ?? "");

  const review = await prisma.review.findUnique({ where: { id: reviewId } });
  if (!review) redirect("/admin/reviews");

  await prisma.review.update({ where: { id: reviewId }, data: { status: "HIDDEN" } });
  await recomputeRating(review.agentId);
  await audit(admin.sub, "review.hide", { reviewId, agentId: review.agentId });

  revalidatePath("/admin/reviews");
  revalidatePath(`/agents/${review.agentId}`);
  redirect("/admin/reviews?hidden=1");
}

export async function setUserRoleAction(formData: FormData): Promise<void> {
  const admin = await requireAdmin();
  const userId = String(formData.get("userId") ?? "");
  const role = String(formData.get("role") ?? "");

  if (!["BUYER", "SELLER", "ADMIN"].includes(role)) redirect("/admin/users");
  if (userId === admin.sub) redirect("/admin/users");

  await prisma.user.update({ where: { id: userId }, data: { role: role as Role } });
  await audit(admin.sub, "user.role", { userId, role });

  revalidatePath("/admin/users");
  redirect("/admin/users?updated=1");
}

export async function updateAgentFlagsAction(formData: FormData): Promise<void> {
  const admin = await requireAdmin();
  const agentId = String(formData.get("agentId") ?? "");
  const flag = String(formData.get("flag") ?? "");
  const value = String(formData.get("value") ?? "") === "true";

  const agent = await prisma.agent.findUnique({ where: { id: agentId } });
  if (!agent) redirect("/admin/listings");

  if (flag === "verified") {
    await prisma.agent.update({ where: { id: agentId }, data: { verified: value } });
  } else if (flag === "featured") {
    await prisma.agent.update({ where: { id: agentId }, data: { featured: value } });
  } else if (flag === "status") {
    if (value && ["DRAFT", "PENDING", "SUSPENDED", "QUARANTINED"].includes(agent.status)) {
      await prisma.$transaction([
        prisma.agent.update({ where: { id: agentId }, data: { status: "PUBLISHED" } }),
        prisma.agentEvent.create({ data: { agentId, type: "restored" } }),
      ]);
    } else if (!value && agent.status === "PUBLISHED") {
      await prisma.$transaction([
        prisma.agent.update({ where: { id: agentId }, data: { status: "SUSPENDED" } }),
        prisma.agentEvent.create({
          data: { agentId, type: "suspended", metadata: { by: "admin" } },
        }),
      ]);
    }
  }
  await audit(admin.sub, "agent.flag", { agentId, flag, value });

  revalidatePath("/admin/listings");
  revalidatePath(`/agents/${agent.slug}`);
  redirect("/admin/listings?updated=1");
}

export async function resolveDisputeAction(formData: FormData): Promise<void> {
  const admin = await requireAdmin();
  const disputeId = String(formData.get("disputeId") ?? "");
  const resolution = String(formData.get("resolution") ?? "").trim().slice(0, 500);
  const refund = formData.get("refund") === "on";

  const dispute = await prisma.dispute.findUnique({
    where: { id: disputeId },
    include: { purchase: { select: { id: true, agentId: true, status: true } } },
  });
  if (!dispute || dispute.status !== "OPEN") redirect("/admin");

  await prisma.$transaction([
    prisma.dispute.update({
      where: { id: disputeId },
      data: {
        status: refund ? "REFUNDED" : "RESOLVED",
        resolution: resolution || (refund ? "Refunded by admin" : "Resolved by admin"),
      },
    }),
    ...(refund
      ? [
          prisma.purchase.update({
            where: { id: dispute.purchase.id },
            data: { status: "REFUNDED", refundedAt: new Date() },
          }),
          prisma.agentEvent.create({
            data: {
              agentId: dispute.purchase.agentId,
              type: "refunded",
              metadata: { purchaseId: dispute.purchase.id, disputeId },
            },
          }),
        ]
      : []),
  ]);

  await audit(admin.sub, "dispute.resolve", { disputeId, refund });

  revalidatePath("/admin");
  redirect("/admin?dispute=resolved");
}
