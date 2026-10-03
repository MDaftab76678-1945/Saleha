import { prisma } from "@/lib/db";
import { executeRun } from "@/lib/runner";
import { emitRunCompleted } from "@/lib/webhooks";

export type ScheduleKind = "hourly" | "daily" | "weekly";

const INTERVAL_MS: Record<ScheduleKind, number> = {
  hourly: 60 * 60 * 1000,
  daily: 24 * 60 * 60 * 1000,
  weekly: 7 * 24 * 60 * 60 * 1000,
};

export function normalizeSchedule(value: string): ScheduleKind {
  return value === "hourly" || value === "weekly" ? value : "daily";
}

export function nextRunAt(schedule: string, from: Date = new Date()): Date {
  return new Date(from.getTime() + INTERVAL_MS[normalizeSchedule(schedule)]);
}

export async function runScheduledJob(
  job: {
    id: string;
    label: string;
    schedule: string;
    prompt: string;
    ownerId: string;
    agentId: string;
  }
): Promise<{ ok: boolean; runId?: string; error?: string }> {
  try {
    const agent = await prisma.agent.findUnique({
      where: { id: job.agentId },
      select: {
        id: true,
        slug: true,
        name: true,
        version: true,
        tagline: true,
        installCommand: true,
        demo: true,
      },
    });
    if (!agent) {
      await prisma.scheduledJob.update({
        where: { id: job.id },
        data: { lastRunAt: new Date(), lastRunStatus: "FAILED" },
      });
      return { ok: false, error: "agent_missing" };
    }

    const input = job.prompt.trim().slice(0, 1200) || `Run scheduled task: ${job.label}`;
    const { output, durationMs, real, attestation } = await executeRun(agent, input);

    const run = await prisma.playgroundRun.create({
      data: {
        status: "SUCCEEDED",
        input,
        output,
        durationMs,
        sandboxMode: real ? "REAL" : "SIMULATED",
        attestation,
        agentId: agent.id,
        userId: job.ownerId,
      },
    });

    void emitRunCompleted({
      runId: run.id,
      agentId: agent.id,
      agentSlug: agent.slug,
      userId: job.ownerId,
      durationMs,
      sandboxMode: real ? "REAL" : "SIMULATED",
    });

    await prisma.scheduledJob.update({
      where: { id: job.id },
      data: {
        lastRunAt: new Date(),
        lastRunStatus: "SUCCEEDED",
        lastRunId: run.id,
        nextRunAt: nextRunAt(job.schedule),
      },
    });

    return { ok: true, runId: run.id };
  } catch (error) {
    await prisma.scheduledJob
      .update({
        where: { id: job.id },
        data: { lastRunAt: new Date(), lastRunStatus: "FAILED" },
      })
      .catch(() => undefined);
    return { ok: false, error: error instanceof Error ? error.message : "run_failed" };
  }
}

export async function runDueScheduledJobs(): Promise<number> {
  const due = await prisma.scheduledJob.findMany({
    where: { enabled: true, nextRunAt: { lte: new Date() } },
    take: 10,
  });

  let ran = 0;
  for (const job of due) {
    const result = await runScheduledJob(job);
    if (result.ok) ran += 1;
  }
  return ran;
}
