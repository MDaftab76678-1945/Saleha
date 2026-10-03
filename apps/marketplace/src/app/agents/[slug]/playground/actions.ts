"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { playgroundRunsAllowed } from "@/lib/trial";
import { executeRun } from "@/lib/runner";
import { inputLimit } from "@/lib/sandbox-exec";
import { emitRunCompleted } from "@/lib/webhooks";

export async function runPlaygroundAction(formData: FormData): Promise<void> {
  const slug = String(formData.get("slug") ?? "");
  const back = `/agents/${slug}/playground`;
  const user = await requireUser(back);

  const agent = await prisma.agent.findUnique({
    where: { slug },
    select: {
      id: true,
      slug: true,
      name: true,
      version: true,
      tagline: true,
      installCommand: true,
      status: true,
      demo: true,
      sellerId: true,
      skills: { select: { slug: true } },
      mcpServers: { select: { slug: true } },
    },
  });
  if (!agent || agent.status !== "PUBLISHED") redirect("/browse");

  if (!(await playgroundRunsAllowed(agent.id, agent.sellerId, user.sub))) {
    redirect(`${back}?error=trial#run`);
  }

  const input = String(formData.get("input") ?? "").trim().slice(0, inputLimit(agent.slug));
  if (!input) redirect(`${back}?error=empty#run`);

  const { output, durationMs, real, attestation, artifacts } = await executeRun(
    {
      slug: agent.slug,
      name: agent.name,
      version: agent.version,
      tagline: agent.tagline,
      installCommand: agent.installCommand,
      skills: agent.skills.map((skill) => skill.slug),
      mcpServers: agent.mcpServers.map((server) => server.slug),
      demo: agent.demo,
    },
    input
  );

  const run = await prisma.playgroundRun.create({
    data: {
      status: "SUCCEEDED",
      input,
      output,
      durationMs,
      sandboxMode: real ? "REAL" : "SIMULATED",
      attestation,
      agentId: agent.id,
      userId: user.sub,
    },
  });
  if (artifacts.length) {
    await prisma.runArtifact.createMany({
      data: artifacts.map((artifact) => ({
        runId: run.id,
        name: artifact.name,
        content: artifact.content,
      })),
    });
  }

  void emitRunCompleted({
    runId: run.id,
    agentId: agent.id,
    agentSlug: agent.slug,
    userId: user.sub,
    durationMs,
    sandboxMode: real ? "REAL" : "SIMULATED",
  });

  revalidatePath(back);
  redirect(`${back}?run=${run.id}#output`);
}
