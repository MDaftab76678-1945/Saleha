import { mkdir, rm } from "node:fs/promises";
import { randomUUID } from "node:crypto";
import path from "node:path";
import { buildRunHeader, fullRunOutput, type SandboxAgent, type SandboxDemo } from "@/lib/sandbox";
import {
  collectArtifacts,
  hasRunner,
  runScript,
  sandboxSpecLine,
  type RunArtifactFile,
} from "@/lib/sandbox-exec";
import { attestRun } from "@/lib/attest";

export type RunnableAgent = SandboxAgent & { slug?: string; demo?: unknown };

export type ExecuteResult = {
  output: string;
  durationMs: number;
  real: boolean;
  attestation: string | null;
  artifacts: RunArtifactFile[];
};

function simulated(agent: RunnableAgent, input: string) {
  const demo = (agent.demo ?? null) as SandboxDemo | null;
  const { lines, durationMs } = fullRunOutput(agent, demo, input);
  return { output: lines.join("\n"), durationMs };
}

/** Graded runs must have really run: the simulator's demo text passes the
 *  checks of an agent that never ran, and that would be certified as its
 *  result. Throws, before anything is graded or stored, when any did not. */
export function requireRealRuns(runs: Array<{ real: boolean }>): void {
  const notRun = runs.filter((run) => !run.real).length;
  if (notRun > 0) {
    throw new Error(
      `not_run: ${notRun} of ${runs.length} runs fell back to the simulator (no sandbox runner, or the sandbox is down); nothing was graded`
    );
  }
}

export async function executeRun(agent: RunnableAgent, input: string): Promise<ExecuteResult> {
  if (agent.slug && hasRunner(agent.slug)) {
    const startedAt = Date.now();
    const outDir = path.resolve(process.cwd(), "sandbox", "out", randomUUID());
    let body = "";
    let artifacts: RunArtifactFile[] = [];
    try {
      await mkdir(outDir, { recursive: true });
      body = await runScript(agent.slug, input, { outDir });
      artifacts = await collectArtifacts(outDir);
    } catch (error) {
      const reason = error instanceof Error ? error.message : String(error);
      const sim = simulated(agent, input);
      return {
        output: `▸ sandbox unavailable (${reason.slice(0, 80)}) → deterministic demo output\n${sim.output}`,
        durationMs: sim.durationMs,
        real: false,
        attestation: null,
        artifacts: [],
      };
    } finally {
      await rm(outDir, { recursive: true, force: true }).catch(() => undefined);
    }

    const durationMs = Date.now() - startedAt;
    const demo = (agent.demo ?? null) as SandboxDemo | null;
    const lines = buildRunHeader(agent, demo, input);
    lines.push("", sandboxSpecLine(agent.slug), ...(body ? body.split("\n") : ["(no output)"]));
    lines.push("", `✓ completed in ${durationMs}ms`);
    const output = lines.join("\n");
    return {
      output,
      durationMs,
      real: true,
      attestation: attestRun({ durationMs, output, slug: agent.slug }),
      artifacts,
    };
  }
  const sim = simulated(agent, input);
  return { ...sim, real: false, attestation: null, artifacts: [] };
}
