"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { nextRunAt, normalizeSchedule, runScheduledJob } from "@/lib/scheduler";

export async function createJobAction(formData: FormData): Promise<void> {
  const user = await requireUser("/dashboard/fleet");
  const agentId = String(formData.get("agentId") ?? "");
  const label = String(formData.get("label") ?? "").trim().slice(0, 80);
  const schedule = normalizeSchedule(String(formData.get("schedule") ?? "daily"));
  const prompt = String(formData.get("prompt") ?? "").trim().slice(0, 1200);

  if (!prompt) redirect("/dashboard/fleet?error=empty");

  const purchase = await prisma.purchase.findFirst({
    where: { agentId, buyerId: user.sub, status: "COMPLETED" },
    select: { id: true },
  });
  if (!purchase) redirect("/dashboard/fleet?error=not_owned");

  await prisma.scheduledJob.create({
    data: {
      label: label || "Scheduled run",
      schedule,
      prompt,
      ownerId: user.sub,
      agentId,
      nextRunAt: nextRunAt(schedule),
    },
  });

  revalidatePath("/dashboard/fleet");
  redirect("/dashboard/fleet?created=1");
}

export async function toggleJobAction(formData: FormData): Promise<void> {
  const user = await requireUser("/dashboard/fleet");
  const jobId = String(formData.get("jobId") ?? "");
  const job = await prisma.scheduledJob.findUnique({
    where: { id: jobId },
    select: { id: true, ownerId: true, enabled: true },
  });
  if (!job || job.ownerId !== user.sub) return;

  await prisma.scheduledJob.update({
    where: { id: job.id },
    data: { enabled: !job.enabled },
  });
  revalidatePath("/dashboard/fleet");
}

export async function runJobNowAction(formData: FormData): Promise<void> {
  const user = await requireUser("/dashboard/fleet");
  const jobId = String(formData.get("jobId") ?? "");
  const job = await prisma.scheduledJob.findUnique({ where: { id: jobId } });
  if (!job || job.ownerId !== user.sub) return;

  await runScheduledJob(job);
  revalidatePath("/dashboard/fleet");
}
