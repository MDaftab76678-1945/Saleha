import type { Prisma } from "@prisma/client";
import { prisma } from "@/lib/db";
import { executeRun, requireRealRuns } from "@/lib/runner";
import { verticalInstructions, verticalKeywords } from "@/lib/rubrics";

export type EvalTaskResult = { name: string; passed: boolean; by: string };

type JudgeOutput = { passed: boolean; by: string };

/** Jev/Laya-style decision breakdown: score, per-criterion hits and a confidence margin. */
export type GradeBreakdown = {
  passed: boolean;
  by: string;
  score: number;
  hits: string[];
  misses: string[];
  confidence: number;
};

export type GradeableTask = {
  kind: string;
  expectPattern: string;
  rubric?: string | null;
  vertical?: string | null;
};

function rubricKeywords(rubric: string, vertical: string): string[] {
  return [
    ...rubric
      .toLowerCase()
      .split(/[^a-z0-9]+/)
      .filter((word) => word.length > 3),
    ...verticalKeywords(vertical),
  ];
}

export function breakdownHeuristic(
  output: string,
  rubric: string,
  vertical: string
): GradeBreakdown {
  const keywords = rubricKeywords(rubric, vertical);
  const haystack = output.toLowerCase();
  if (keywords.length === 0) {
    const passed = output.trim().length >= 40;
    return { passed, by: "judge-heuristic", score: passed ? 1 : 0, hits: [], misses: [], confidence: 1 };
  }
  const hits = keywords.filter((word) => haystack.includes(word));
  const misses = keywords.filter((word) => !haystack.includes(word));
  const score = Math.round((hits.length / keywords.length) * 100) / 100;
  return {
    passed: score >= 0.5,
    by: "judge-heuristic",
    score,
    hits,
    misses,
    confidence: Math.round(Math.abs(score - 0.5) * 2 * 100) / 100,
  };
}

function heuristicJudge(output: string, rubric: string, vertical: string): JudgeOutput {
  const breakdown = breakdownHeuristic(output, rubric, vertical);
  return { passed: breakdown.passed, by: breakdown.by };
}

async function llmJudge(
  output: string,
  rubric: string,
  vertical: string
): Promise<JudgeOutput | null> {
  const apiKey = process.env.OPENAI_API_KEY;
  if (!apiKey) return null;
  try {
    const response = await fetch("https://api.openai.com/v1/chat/completions", {
      method: "POST",
      headers: {
        "content-type": "application/json",
        authorization: `Bearer ${apiKey}`,
      },
      body: JSON.stringify({
        model: process.env.JUDGE_MODEL ?? "gpt-4o-mini",
        temperature: 0,
        max_tokens: 5,
        messages: [
          {
            role: "system",
            content:
              "You grade agent outputs against a rubric. Reply with exactly PASS or FAIL.",
          },
          {
            role: "user",
            content: `Rubric: ${rubric}${verticalInstructions(
              vertical
            )}\n\nOutput:\n${output.slice(0, 4000)}`,
          },
        ],
      }),
      signal: AbortSignal.timeout(15_000),
    });
    if (!response.ok) return null;
    const json = (await response.json()) as {
      choices?: Array<{ message?: { content?: string } }>;
    };
    const text = (json.choices?.[0]?.message?.content ?? "").toUpperCase();
    if (!text.includes("PASS") && !text.includes("FAIL")) return null;
    return { passed: text.includes("PASS") && !text.includes("FAIL"), by: "judge-llm" };
  } catch {
    return null;
  }
}

export async function gradeTask(
  output: string,
  task: GradeableTask
): Promise<{ passed: boolean; by: string }> {
  if (task.kind === "judge") {
    const rubric = task.rubric ?? task.expectPattern ?? "";
    const vertical = task.vertical ?? "general";
    const judged =
      (await llmJudge(output, rubric, vertical)) ?? heuristicJudge(output, rubric, vertical);
    return { passed: judged.passed, by: judged.by };
  }

  let passed = false;
  try {
    passed = new RegExp(task.expectPattern, "i").test(output);
  } catch {
    passed = false;
  }
  return { passed, by: "pattern" };
}

export async function runAgentEvals(
  agentId: string,
  ranByUserId?: string,
  trigger: string = "manual"
) {
  const agent = await prisma.agent.findUnique({
    where: { id: agentId },
    include: { evalTasks: { orderBy: { order: "asc" } } },
  });
  if (!agent || agent.evalTasks.length === 0) return null;

  const started = Date.now();

  const runs = await Promise.all(
    agent.evalTasks.map(async (task) => {
      const run = await executeRun(
        {
          slug: agent.slug,
          name: agent.name,
          version: agent.version,
          tagline: agent.tagline,
          installCommand: agent.installCommand,
          demo: agent.demo,
        },
        task.input
      );
      return { task, ...run };
    })
  );
  requireRealRuns(runs);
  const results: EvalTaskResult[] = await Promise.all(
    runs.map(async ({ task, output }) => {
      const judged = await gradeTask(output, task);
      return { name: task.name, passed: judged.passed, by: judged.by };
    })
  );

  const durationMs = Date.now() - started;
  const passed = results.filter((result) => result.passed).length;
  const total = results.length;
  const passRate = passed / total;
  const previousRate = agent.evalPassRate;
  const regression = previousRate !== null && passRate <= previousRate - 0.1;

  await prisma.$transaction([
    prisma.evalRun.create({
      data: {
        passed,
        total,
        durationMs,
        results: results as unknown as Prisma.InputJsonValue,
        trigger,
        regressed: regression,
        ranByUserId,
        agentId,
      },
    }),
    prisma.agent.update({
      where: { id: agentId },
      data: { evalPassRate: passRate, evalRanAt: new Date() },
    }),
  ]);

  return {
    passed,
    total,
    durationMs,
    passRate,
    results,
    previousRate,
    regression,
  };
}
