import { NextRequest } from "next/server";
import { prisma } from "@/lib/db";
import { playgroundRunsAllowed } from "@/lib/trial";
import { executeRun } from "@/lib/runner";
import { enforceRateLimit } from "@/lib/rate-limit";
import { emitRunCompleted } from "@/lib/webhooks";

export const dynamic = "force-dynamic";

export async function POST(
  request: NextRequest,
  ctx: { params: Promise<{ token: string }> }
) {
  const { token } = await ctx.params;
  const channel = await prisma.gatewayChannel.findUnique({ where: { token } });
  if (!channel) {
    return Response.json({ ok: false, error: "unknown_channel" }, { status: 404 });
  }

  const limited = enforceRateLimit(request, `gateway:${channel.id}`, 30);
  if (limited) return limited;

  const body = (await request.json().catch(() => ({}))) as { message?: unknown };
  const message = String(body.message ?? "").trim().slice(0, 1000);
  if (!message) {
    return Response.json({ ok: false, error: "empty_message" }, { status: 400 });
  }

  await prisma.gatewayMessage.create({
    data: { direction: "in", body: message, channelId: channel.id },
  });

  const parts = message.split(/\s+/);
  const command = parts[0].toLowerCase();
  let reply: string;
  let agentSlug: string | null = null;
  let runId: string | null = null;
  let status = "ok";

  if (command === "help") {
    reply = [
      "Saleha gateway commands:",
      "run <slug> <task> — run a published agent",
      "list — top installed agents",
      "help — this message",
    ].join("\n");
  } else if (command === "list") {
    const agents = await prisma.agent.findMany({
      where: { status: "PUBLISHED" },
      orderBy: [{ downloads: "desc" }],
      select: { slug: true, name: true },
      take: 5,
    });
    reply =
      agents.length === 0
        ? "No published agents yet."
        : agents.map((agent) => `• ${agent.slug} — ${agent.name}`).join("\n");
  } else if (command === "run") {
    const slug = parts[1] ?? "";
    const task = parts.slice(2).join(" ").trim();
    if (!slug || !task) {
      reply = "Usage: run <slug> <task>";
      status = "error";
    } else {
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
        },
      });
      if (!agent || agent.status !== "PUBLISHED") {
        reply = `Unknown agent: ${slug}`;
        status = "error";
      } else {
        const allowed = await playgroundRunsAllowed(
          agent.id,
          agent.sellerId,
          channel.userId
        );
        if (!allowed) {
          reply = `Trial limit reached for ${agent.slug} — buy it from the marketplace for unlimited runs.`;
          status = "blocked";
        } else {
          const input = task.slice(0, 1200);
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
              userId: channel.userId,
            },
          });
          agentSlug = agent.slug;
          runId = run.id;
          void emitRunCompleted({
            runId: run.id,
            agentId: agent.id,
            agentSlug: agent.slug,
            userId: channel.userId,
            durationMs,
            sandboxMode: real ? "REAL" : "SIMULATED",
          });
          const outputLines = output.split("\n");
          reply =
            outputLines.length > 8
              ? `${outputLines.slice(-8).join("\n")}`
              : output;
        }
      }
    }
  } else {
    reply = `Unknown command: ${command}. Try "help".`;
    status = "error";
  }

  await prisma.gatewayMessage.create({
    data: {
      direction: "out",
      body: reply,
      agentSlug,
      runId,
      status,
      channelId: channel.id,
    },
  });

  return Response.json({ ok: status !== "error", reply, agent: agentSlug, runId, status });
}
