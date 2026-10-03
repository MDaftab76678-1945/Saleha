import { NextRequest } from "next/server";
import { prisma } from "@/lib/db";
import { getSession } from "@/lib/auth";
import { playgroundRunsAllowed } from "@/lib/trial";
import { executeRun } from "@/lib/runner";
import { enforceRateLimit } from "@/lib/rate-limit";
import { emitRunCompleted } from "@/lib/webhooks";

export const dynamic = "force-dynamic";

const encoder = new TextEncoder();

function ndjson(payload: unknown): Uint8Array {
  return encoder.encode(`${JSON.stringify(payload)}\n`);
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

function estimateStepCents(agent: { pricing: string; priceCents: number | null }): number {
  if (agent.pricing === "FREE") return 0;
  return Math.max(1, Math.round((agent.priceCents ?? 0) * 0.01));
}

export async function POST(request: NextRequest) {
  const session = await getSession();
  if (!session) {
    return Response.json({ error: "auth_required" }, { status: 401 });
  }

  const limited = enforceRateLimit(request, `compose:${session.sub}`, 20);
  if (limited) return limited;

  const body = (await request.json().catch(() => null)) as {
    agents?: unknown;
    seed?: unknown;
    instructions?: unknown;
    mode?: unknown;
    fanIn?: unknown;
    synthesizer?: unknown;
    budgetCents?: unknown;
  } | null;
  if (!body) {
    return Response.json({ error: "invalid_json" }, { status: 400 });
  }

  const slugs = Array.isArray(body.agents)
    ? body.agents.map((slug) => String(slug)).slice(0, 5)
    : [];
  const seed = String(body.seed ?? "").trim().slice(0, 1200);
  const instructions = Array.isArray(body.instructions)
    ? body.instructions.map((item) => String(item ?? "").slice(0, 400))
    : [];
  const mode = body.mode === "parallel" ? "parallel" : "sequential";
  const fanIn = body.fanIn === true && mode === "parallel";
  const synthesizerSlug = String(body.synthesizer ?? "");
  const budgetCents =
    typeof body.budgetCents === "number" &&
    Number.isFinite(body.budgetCents) &&
    body.budgetCents > 0
      ? Math.min(1_000_000, Math.round(body.budgetCents))
      : null;

  if (slugs.length < 2) {
    return Response.json({ error: "min_two_agents" }, { status: 400 });
  }
  if (!seed) {
    return Response.json({ error: "seed_required" }, { status: 400 });
  }

  const rows = await prisma.agent.findMany({
    where: { slug: { in: slugs }, status: "PUBLISHED" },
    select: {
      id: true,
      slug: true,
      name: true,
      version: true,
      tagline: true,
      installCommand: true,
      demo: true,
      pricing: true,
      priceCents: true,
      sellerId: true,
    },
  });
  const bySlug = new Map(rows.map((row) => [row.slug, row]));
  const ordered = slugs
    .map((slug) => bySlug.get(slug))
    .filter((agent): agent is NonNullable<typeof agent> => Boolean(agent));
  if (ordered.length !== slugs.length) {
    return Response.json({ error: "agent_not_found" }, { status: 404 });
  }

  const spend =
    budgetCents !== null
      ? await prisma.spendSession.create({
          data: { budgetCents, userId: session.sub },
        })
      : null;

  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      const emit = (payload: unknown) => controller.enqueue(ndjson(payload));
      let context = seed;

      let settledCents = 0;
      let exhausted = false;

      const spendEvent = (status: "OPEN" | "SETTLED" | "EXHAUSTED") => {
        if (!spend) return;
        emit({
          type: "spend",
          sessionId: spend.id,
          budgetCents: spend.budgetCents,
          settledCents,
          status,
        });
      };

      const budgetLine = (): string =>
        `⚠ budget exhausted ($${(settledCents / 100).toFixed(2)} of $${(
          (spend?.budgetCents ?? 0) / 100
        ).toFixed(2)}) — step skipped.`;

      const budgetBlocked = (cost: number): boolean =>
        spend !== null && settledCents + cost > spend.budgetCents;

      const settleStep = async (
        index: number,
        agentSlug: string,
        cost: number
      ): Promise<void> => {
        if (!spend) return;
        settledCents += cost;
        await prisma.spendStep.create({
          data: { sessionId: spend.id, index, agentSlug, costCents: cost, status: "SETTLED" },
        });
        await prisma.spendSession
          .update({ where: { id: spend.id }, data: { settledCents } })
          .catch(() => undefined);
        spendEvent("OPEN");
      };

      const skipBudgetStep = async (
        index: number,
        agentSlug: string,
        cost: number
      ): Promise<void> => {
        if (!spend) return;
        exhausted = true;
        emit({ type: "step-line", index, line: budgetLine() });
        emit({ type: "step-done", index, durationMs: 0, skipped: true });
        await prisma.spendStep.create({
          data: { sessionId: spend.id, index, agentSlug, costCents: cost, status: "SKIPPED" },
        });
      };

      const finalizeSpend = async (): Promise<void> => {
        if (!spend) return;
        const status = exhausted ? "EXHAUSTED" : "SETTLED";
        await prisma.spendSession
          .update({ where: { id: spend.id }, data: { status, settledCents } })
          .catch(() => undefined);
        spendEvent(status);
      };

      if (spend) spendEvent("OPEN");

      try {
        if (mode === "parallel") {
          const prepared: {
            index: number;
            agent: (typeof ordered)[number];
            input: string;
          }[] = [];

          for (let index = 0; index < ordered.length; index++) {
            const agent = ordered[index];
            const instruction = instructions[index] ?? "";
            emit({ type: "step-start", index, slug: agent.slug, name: agent.name });

            const allowed = await playgroundRunsAllowed(
              agent.id,
              agent.sellerId,
              session.sub
            );
            if (!allowed) {
              emit({
                type: "step-line",
                index,
                line: "⚠ trial limit reached for this agent — step skipped (upgrade or own it to run more).",
              });
              emit({ type: "step-done", index, durationMs: 0, skipped: true });
              continue;
            }

            const parallelCost = estimateStepCents(agent);
            if (budgetBlocked(parallelCost)) {
              await skipBudgetStep(index, agent.slug, parallelCost);
              continue;
            }

            const input =
              `${seed}\n\nInstruction: ${instruction || "Run your task."}`.slice(0, 1200);
            prepared.push({ index, agent, input });
            await settleStep(index, agent.slug, parallelCost);
          }

          const outputs = await Promise.all(
            prepared.map(async (step) => ({
              ...step,
              ...(await executeRun(step.agent, step.input)),
            }))
          );

          const lineSets = outputs.map((item) => item.output.split("\n"));
          const maxLines = outputs.length
            ? Math.max(...lineSets.map((lines) => lines.length))
            : 0;
          for (let lineIndex = 0; lineIndex < maxLines; lineIndex++) {
            for (let s = 0; s < outputs.length; s++) {
              if (lineIndex < lineSets[s].length) {
                emit({ type: "step-line", index: outputs[s].index, line: lineSets[s][lineIndex] });
                await sleep(30);
              }
            }
          }

          for (const item of outputs) {
            const created = await prisma.playgroundRun.create({
              data: {
                status: "SUCCEEDED",
                input: item.input,
                output: item.output,
                durationMs: item.durationMs,
                sandboxMode: item.real ? "REAL" : "SIMULATED",
                attestation: item.attestation,
                agentId: item.agent.id,
                userId: session.sub,
              },
            });
            void emitRunCompleted({
              runId: created.id,
              agentId: item.agent.id,
              agentSlug: item.agent.slug,
              userId: session.sub,
              durationMs: item.durationMs,
              sandboxMode: item.real ? "REAL" : "SIMULATED",
            });
            emit({
              type: "step-done",
              index: item.index,
              durationMs: item.durationMs,
              skipped: false,
            });
          }

          if (fanIn && outputs.length > 0) {
            const synthesizer = ordered.find(
              (agent) => agent.slug === synthesizerSlug
            );
            if (synthesizer) {
              const index = ordered.length;
              emit({
                type: "step-start",
                index,
                slug: synthesizer.slug,
                name: `${synthesizer.name} (merge)`,
              });

              const allowed = await playgroundRunsAllowed(
                synthesizer.id,
                synthesizer.sellerId,
                session.sub
              );
              if (!allowed) {
                emit({
                  type: "step-line",
                  index,
                  line: "⚠ trial limit reached for the synthesizer — merge skipped.",
                });
                emit({ type: "step-done", index, durationMs: 0, skipped: true });
              } else {
                const mergeCost = estimateStepCents(synthesizer);
                if (budgetBlocked(mergeCost)) {
                  await skipBudgetStep(index, synthesizer.slug, mergeCost);
                } else {
                  const merged = outputs
                    .map(
                      (item) =>
                        `--- ${item.agent.name} ---\n${item.output.slice(0, 450)}`
                    )
                    .join("\n");
                  const input =
                    `Parallel results from ${outputs.length} agents:\n\n${merged}\n\nInstruction: Merge the parallel results into one coherent answer, keeping every agent's key findings.`.slice(
                      0,
                      1200
                    );

                  const { output, durationMs, real, attestation } = await executeRun(synthesizer, input);
                  for (const line of output.split("\n")) {
                    emit({ type: "step-line", index, line });
                    await sleep(35);
                  }

                  const created = await prisma.playgroundRun.create({
                    data: {
                      status: "SUCCEEDED",
                      input,
                      output,
                      durationMs,
                      sandboxMode: real ? "REAL" : "SIMULATED",
                      attestation,
                      agentId: synthesizer.id,
                      userId: session.sub,
                    },
                  });
                  void emitRunCompleted({
                    runId: created.id,
                    agentId: synthesizer.id,
                    agentSlug: synthesizer.slug,
                    userId: session.sub,
                    durationMs,
                    sandboxMode: real ? "REAL" : "SIMULATED",
                  });
                  await settleStep(index, synthesizer.slug, mergeCost);
                  emit({ type: "step-done", index, durationMs, skipped: false });
                }
              }
            }
          }

          await finalizeSpend();
          emit({ type: "done" });
          return;
        }

        for (let index = 0; index < ordered.length; index++) {
          const agent = ordered[index];
          const instruction = instructions[index] ?? "";
          emit({ type: "step-start", index, slug: agent.slug, name: agent.name });

          const allowed = await playgroundRunsAllowed(
            agent.id,
            agent.sellerId,
            session.sub
          );
          if (!allowed) {
            emit({
              type: "step-line",
              index,
              line: "⚠ trial limit reached for this agent — step skipped (upgrade or own it to run more).",
            });
            emit({ type: "step-done", index, durationMs: 0, skipped: true });
            continue;
          }

          const stepCost = estimateStepCents(agent);
          if (budgetBlocked(stepCost)) {
            await skipBudgetStep(index, agent.slug, stepCost);
            continue;
          }

          const input =
            index === 0
              ? `${seed}\n\nInstruction: ${instruction || "Run your task."}`.slice(0, 1200)
              : `Context from previous step:\n${context.slice(0, 500)}\n\nInstruction: ${instruction ||
                  "Continue from the context above."}`.slice(0, 1200);

          const { output, durationMs, real, attestation } = await executeRun(agent, input);
          for (const line of output.split("\n")) {
            emit({ type: "step-line", index, line });
            await sleep(35);
          }

          const created = await prisma.playgroundRun.create({
            data: {
              status: "SUCCEEDED",
              input,
              output,
              durationMs,
              sandboxMode: real ? "REAL" : "SIMULATED",
              attestation,
              agentId: agent.id,
              userId: session.sub,
            },
          });
          void emitRunCompleted({
            runId: created.id,
            agentId: agent.id,
            agentSlug: agent.slug,
            userId: session.sub,
            durationMs,
            sandboxMode: real ? "REAL" : "SIMULATED",
          });

          await settleStep(index, agent.slug, stepCost);
          emit({ type: "step-done", index, durationMs, skipped: false });
          context = output;
        }

        await finalizeSpend();
        emit({ type: "done" });
      } catch (error) {
        emit({
          type: "error",
          message: error instanceof Error ? error.message : "compose_failed",
        });
        await finalizeSpend().catch(() => undefined);
      } finally {
        controller.close();
      }
    },
  });

  return new Response(stream, {
    headers: {
      "content-type": "application/x-ndjson; charset=utf-8",
      "cache-control": "no-store",
    },
  });
}
