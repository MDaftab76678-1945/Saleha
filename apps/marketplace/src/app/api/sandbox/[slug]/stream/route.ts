import { NextResponse, type NextRequest } from "next/server";
import { prisma } from "@/lib/db";
import { getSession } from "@/lib/auth";
import { clientIp, rateLimit } from "@/lib/rate-limit";
import { streamRunLines, type SandboxDemo } from "@/lib/sandbox";
import { attestRun } from "@/lib/attest";
import { inputLimit } from "@/lib/sandbox-exec";
import { playgroundRunsAllowed, TRIAL_RUN_LIMIT } from "@/lib/trial";
import { logger } from "@/lib/logger";
import { emitRunCompleted } from "@/lib/webhooks";

export const dynamic = "force-dynamic";

export async function POST(request: NextRequest, ctx: { params: Promise<{ slug: string }> }) {
  const { slug } = await ctx.params;

  const limited = rateLimit(`sandbox:${clientIp(request)}`, 8, 60_000);
  if (!limited.ok) {
    return NextResponse.json({ ok: false, error: "Too many runs — try again in a minute." }, { status: 429 });
  }

  const session = await getSession();
  if (!session) {
    return NextResponse.json({ ok: false, error: "Sign in to run the sandbox." }, { status: 401 });
  }

  let input = "";
  try {
    const body = (await request.json()) as { input?: string };
    input = String(body.input ?? "").trim().slice(0, inputLimit(slug));
  } catch {
    /* empty body */
  }
  if (!input) {
    return NextResponse.json({ ok: false, error: "Input required." }, { status: 400 });
  }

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
  if (!agent || agent.status !== "PUBLISHED") {
    return NextResponse.json({ ok: false, error: "Agent not found." }, { status: 404 });
  }

  if (!(await playgroundRunsAllowed(agent.id, agent.sellerId, session.sub))) {
    return NextResponse.json(
      { ok: false, error: `Trial limit reached (${TRIAL_RUN_LIMIT} runs/day). Buy the agent or own it for unlimited runs.` },
      { status: 429 }
    );
  }

  const demo = (agent.demo ?? null) as SandboxDemo | null;
  const sandboxAgent = {
    slug: agent.slug,
    name: agent.name,
    version: agent.version,
    tagline: agent.tagline,
    installCommand: agent.installCommand,
    skills: agent.skills.map((s) => s.slug),
    mcpServers: agent.mcpServers.map((m) => m.slug),
  };

  const encoder = new TextEncoder();
  const started = Date.now();
  const state: { real: boolean; artifacts?: { name: string; content: string }[] } = {
    real: false,
  };

  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      const chunks: string[] = [];
      try {
        for await (const line of streamRunLines(sandboxAgent, demo, input, { state })) {
          chunks.push(line);
          controller.enqueue(encoder.encode(line + "\n"));
        }
        const durationMs = Date.now() - started;
        const output = chunks.join("\n");
        const attestation = state.real ? attestRun({ durationMs, output, slug: agent.slug }) : null;
        const run = await prisma.playgroundRun.create({
          data: {
            status: "SUCCEEDED",
            input,
            output,
            durationMs,
            sandboxMode: state.real ? "REAL" : "SIMULATED",
            attestation,
            agentId: agent.id,
            userId: session.sub,
          },
        });
        if (state.artifacts?.length) {
          await prisma.runArtifact.createMany({
            data: state.artifacts.map((artifact) => ({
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
          userId: session.sub,
          durationMs,
          sandboxMode: state.real ? "REAL" : "SIMULATED",
        });
        controller.enqueue(encoder.encode(`▸ saved to your run history (${durationMs}ms)\n`));
      } catch (error) {
        logger.error("sandbox.stream_failed", { slug, message: String(error) });
        controller.enqueue(encoder.encode(`▸ error: ${String(error)}\n`));
      } finally {
        controller.close();
      }
    },
  });

  return new Response(stream, {
    headers: {
      "content-type": "text/plain; charset=utf-8",
      "cache-control": "no-store",
      "x-accel-buffering": "no",
    },
  });
}
