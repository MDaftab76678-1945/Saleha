"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { prisma } from "@/lib/db";
import { requireUser, getSession } from "@/lib/auth";

export async function submitReviewAction(formData: FormData): Promise<void> {
  const agentId = String(formData.get("agentId") ?? "");
  const rating = Number(formData.get("rating"));
  const title = String(formData.get("title") ?? "").trim();
  const body = String(formData.get("body") ?? "").trim();

  const agent = await prisma.agent.findUnique({ where: { id: agentId } });
  if (!agent || agent.status !== "PUBLISHED") redirect("/browse");

  const fail = (reason: string) => redirect(`/agents/${agent.slug}?review=${reason}#reviews`);

  const user = await requireUser(`/agents/${agent.slug}`);
  if (user.sub === agent.sellerId) fail("forbidden");

  const purchase = await prisma.purchase.findFirst({
    where: { agentId: agent.id, buyerId: user.sub, status: "COMPLETED" },
  });
  if (!purchase) fail("unverified");

  if (!Number.isInteger(rating) || rating < 1 || rating > 5) fail("error");
  if (title.length < 3 || title.length > 120) fail("error");
  if (body.length < 10 || body.length > 2000) fail("error");

  await prisma.review.upsert({
    where: { buyerId_agentId: { buyerId: user.sub, agentId: agent.id } },
    update: { rating, title, body, status: "PENDING" },
    create: { rating, title, body, status: "PENDING", buyerId: user.sub, agentId: agent.id },
  });

  revalidatePath(`/agents/${agent.slug}`);
  redirect(`/agents/${agent.slug}?review=submitted#reviews`);
}

export async function askQuestionAction(formData: FormData): Promise<void> {
  const agentId = String(formData.get("agentId") ?? "");
  const question = String(formData.get("question") ?? "").trim();

  const agent = await prisma.agent.findUnique({ where: { id: agentId } });
  if (!agent || agent.status !== "PUBLISHED") redirect("/browse");

  const user = await requireUser(`/agents/${agent.slug}`);
  if (user.sub !== agent.sellerId && question.length >= 10 && question.length <= 500) {
    await prisma.agentQuestion.create({
      data: { question, authorId: user.sub, agentId: agent.id, status: "PENDING" },
    });
  }

  revalidatePath(`/agents/${agent.slug}`);
  redirect(`/agents/${agent.slug}?ask=submitted#qa`);
}

export async function answerQuestionAction(formData: FormData): Promise<void> {
  const questionId = String(formData.get("questionId") ?? "");
  const answer = String(formData.get("answer") ?? "").trim();

  const session = await getSession();
  const target = await prisma.agentQuestion.findUnique({
    where: { id: questionId },
    include: { agent: { select: { id: true, slug: true, sellerId: true } } },
  });
  if (!session || !target) redirect("/browse");

  const allowed = session.sub === target.agent.sellerId || session.role === "ADMIN";
  if (allowed && answer.length >= 5 && answer.length <= 2000) {
    await prisma.agentQuestion.update({
      where: { id: questionId },
      data: { answer, status: "PUBLISHED", answeredAt: new Date() },
    });
  }

  revalidatePath(`/agents/${target.agent.slug}`);
  redirect(`/agents/${target.agent.slug}#qa`);
}
