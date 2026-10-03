import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { Award, FlaskConical, Plus, Trash2 } from "lucide-react";
import { requireUser } from "@/lib/auth";
import { prisma } from "@/lib/db";
import { formatDate } from "@/lib/utils";
import {
  addEvalTaskAction,
  deleteEvalTaskAction,
  gradePlaygroundAction,
  runCertificationAction,
  runEvalsOnPageAction,
} from "../../actions";

export const metadata: Metadata = { title: "Eval harness" };

export default async function AgentEvalsPage(
  props: PageProps<"/dashboard/agents/[id]/evals">
) {
  const user = await requireUser("/dashboard/agents");
  const params = await props.params;
  const searchParams = await props.searchParams;

  const agent = await prisma.agent.findUnique({
    where: { id: params.id },
    include: { category: { select: { slug: true, name: true } } },
  });
  if (!agent) notFound();
  if (agent.sellerId !== user.sub && user.role !== "ADMIN") redirect("/dashboard/agents");

  const [tasks, history, suites, certifications] = await Promise.all([
    prisma.evalTask.findMany({
      where: { agentId: agent.id },
      orderBy: { order: "asc" },
    }),
    prisma.evalRun.findMany({
      where: { agentId: agent.id },
      orderBy: { createdAt: "desc" },
      take: 10,
    }),
    prisma.benchmarkSuite.findMany({
      where: { categorySlug: agent.category.slug },
      orderBy: { createdAt: "asc" },
      include: { _count: { select: { cases: true } } },
    }),
    prisma.benchmarkResult.findMany({
      where: { agentId: agent.id },
      orderBy: { ranAt: "desc" },
      include: { suite: { select: { slug: true, name: true } } },
    }),
  ]);

  const certificationBySuite = new Map(certifications.map((row) => [row.suiteId, row]));

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">
            Eval harness — {agent.name}
          </h1>
          <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
            Pattern tasks match output against a regex. Judge tasks grade against a rubric —
            LLM judge when <code className="font-mono text-xs">OPENAI_API_KEY</code> is set,
            deterministic heuristic otherwise. Nightly canary (
            <code className="font-mono text-xs">/api/cron/canary</code>) auto-quarantines
            regressing agents.
          </p>
        </div>
        <form action={runEvalsOnPageAction}>
          <input type="hidden" name="agentId" value={agent.id} />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-lg border border-brand-300 bg-brand-50 px-3 py-2 text-sm font-medium text-brand-700 hover:bg-brand-100 dark:bg-brand-500/15 dark:text-brand-300"
          >
            <FlaskConical className="h-4 w-4" /> Run {tasks.length} task
            {tasks.length === 1 ? "" : "s"}
          </button>
        </form>
      </div>

      {typeof searchParams.passed === "string" && (
        <div
          className={
            "mt-4 rounded-lg border px-4 py-3 text-sm " +
            (searchParams.regression === "1"
              ? "border-amber-300 bg-amber-50 text-amber-900"
              : "border-emerald-200 bg-emerald-50 text-emerald-800")
          }
        >
          {searchParams.regression === "1" ? (
            <>
              <strong>Regression detected</strong> — {searchParams.passed}/
              {searchParams.total} passed and the rate dropped 10+ points. A canary sweep will
              quarantine this listing if it persists.
            </>
          ) : (
            <>
              Passed <strong>{searchParams.passed}/{searchParams.total}</strong> tasks — trust
              score updated.
            </>
          )}
        </div>
      )}

      {typeof searchParams.cert === "string" && (
        <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          Certification run complete —{" "}
          <strong>
            {searchParams.cert}/{searchParams.certTotal}
          </strong>{" "}
          benchmark cases passed. The Verified pass-rate badge is live on your listing.
        </div>
      )}
      {searchParams.error === "no_suite" && (
        <div className="mt-4 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          That benchmark suite could not be run — check it still exists and try again.
        </div>
      )}
      {searchParams.error === "no_playground_input" && (
        <div className="mt-4 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Paste both an output and a rubric to grade them in the playground.
        </div>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <section>
          <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Tasks</h2>
          {tasks.length === 0 ? (
            <p className="mt-3 rounded-xl border border-dashed border-ink-300 px-4 py-8 text-center text-sm text-ink-500">
              No tasks yet — add one below.
            </p>
          ) : (
            <ul className="mt-3 space-y-3">
              {tasks.map((task) => (
                <li
                  key={task.id}
                  className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-ink-900 dark:text-ink-100">
                        {task.name}
                      </p>
                      <p className="mt-0.5 text-xs text-ink-500 dark:text-ink-400">
                        input: “{task.input}”
                      </p>
                      <p className="mt-1 break-words font-mono text-[11px] text-ink-400">
                        {task.kind === "judge"
                          ? `rubric: ${task.rubric ?? ""}`
                          : `pattern: /${task.expectPattern}/i`}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <span
                        className={
                          "rounded-full border px-2 py-0.5 text-[11px] font-medium " +
                          (task.kind === "judge"
                            ? "border-brand-200 bg-brand-50 text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300"
                            : "border-ink-200 bg-ink-50 text-ink-600")
                        }
                      >
                        {task.kind}
                      </span>
                      {task.kind === "judge" && task.vertical !== "general" && (
                        <span className="rounded-full border border-ink-200 bg-ink-50 px-2 py-0.5 text-[11px] font-medium capitalize text-ink-600 dark:border-ink-700 dark:bg-ink-800 dark:text-ink-300">
                          {task.vertical}
                        </span>
                      )}
                      <form action={deleteEvalTaskAction}>
                        <input type="hidden" name="agentId" value={agent.id} />
                        <input type="hidden" name="taskId" value={task.id} />
                        <button
                          type="submit"
                          aria-label={`Delete ${task.name}`}
                          className="rounded-lg border border-ink-300 p-1.5 text-red-500 hover:bg-red-50"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </form>
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}

          <form
            action={addEvalTaskAction}
            className="mt-4 space-y-3 rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4"
          >
            <input type="hidden" name="agentId" value={agent.id} />
            <p className="flex items-center gap-1.5 text-sm font-semibold text-ink-900 dark:text-ink-100">
              <Plus className="h-4 w-4 text-brand-600" /> Add task
            </p>
            <div className="grid gap-3 sm:grid-cols-2">
              <input
                name="name"
                required
                placeholder="Task name"
                className="rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500"
              />
              <select
                name="kind"
                defaultValue="pattern"
                className="rounded-lg border border-ink-300 dark:border-ink-600 bg-white dark:bg-ink-900 px-3 py-2 text-sm outline-none focus:border-brand-500"
              >
                <option value="pattern">Pattern (regex)</option>
                <option value="judge">Judge (rubric)</option>
              </select>
              <select
                name="vertical"
                defaultValue="general"
                aria-label="Judge vertical"
                className="rounded-lg border border-ink-300 dark:border-ink-600 bg-white dark:bg-ink-900 px-3 py-2 text-sm outline-none focus:border-brand-500"
              >
                <option value="general">Vertical: general</option>
                <option value="legal">Vertical: legal</option>
                <option value="healthcare">Vertical: healthcare</option>
                <option value="insurance">Vertical: insurance</option>
                <option value="ecommerce">Vertical: ecommerce</option>
              </select>
            </div>
            <textarea
              name="input"
              required
              rows={2}
              placeholder="Input prompt for the agent"
              className="w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500"
            />
            <input
              name="expectPattern"
              placeholder="Expected pattern, e.g. Processed \d+ threads (pattern tasks)"
              className="w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 font-mono text-sm outline-none focus:border-brand-500"
            />
            <textarea
              name="rubric"
              rows={2}
              placeholder="Rubric, e.g. output must summarise urgency and list concrete next steps (judge tasks)"
              className="w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500"
            />
            <button
              type="submit"
              className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
            >
              Add task
            </button>
          </form>
        </section>

        <section>
          <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">
            History {agent.evalPassRate != null && `· ${Math.round(agent.evalPassRate * 100)}%`}
          </h2>
          {history.length === 0 ? (
            <p className="mt-3 rounded-xl border border-dashed border-ink-300 px-4 py-8 text-center text-sm text-ink-500">
              No eval runs yet.
            </p>
          ) : (
            <ul className="mt-3 divide-y divide-ink-100 overflow-hidden rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900">
              {history.map((run) => (
                <li
                  key={run.id}
                  className="flex items-center justify-between gap-3 px-4 py-3 text-sm"
                >
                  <div className="flex items-center gap-2">
                    <span
                      className={
                        "rounded-full border px-2 py-0.5 text-[11px] font-medium " +
                        (run.regressed
                          ? "border-amber-300 bg-amber-50 text-amber-800"
                          : "border-emerald-200 bg-emerald-50 text-emerald-700")
                      }
                    >
                      {Math.round((run.passed / Math.max(1, run.total)) * 100)}%
                    </span>
                    <span className="text-xs text-ink-400">
                      {run.passed}/{run.total} · {run.trigger}
                    </span>
                  </div>
                  <span className="text-xs text-ink-400">
                    {run.durationMs}ms · {formatDate(run.createdAt)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <section className="mt-8">
        <h2 className="flex items-center gap-1.5 text-sm font-semibold text-ink-900 dark:text-ink-100">
          <FlaskConical className="h-4 w-4 text-brand-600" /> Rubric playground
        </h2>
        <p className="mt-1 text-xs leading-5 text-ink-500 dark:text-ink-400">
          Try a rubric before wiring it into a task — paste an output, pick a vertical and
          grade it with the deterministic heuristic judge. Typed-decision style: a score, the
          per-criterion hits and misses, and a confidence margin. Low confidence? Keep a
          human in the loop.
        </p>
        {searchParams.play === "1" && (
          <div className="mt-3 rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span
                className={
                  "rounded-full border px-2.5 py-0.5 text-xs font-semibold " +
                  (searchParams.playPassed === "1"
                    ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                    : "border-red-200 bg-red-50 text-red-700")
                }
              >
                {searchParams.playPassed === "1" ? "PASS" : "FAIL"} · score{" "}
                {typeof searchParams.playScore === "string" ? searchParams.playScore : "—"}
              </span>
              <span className="text-xs text-ink-400">
                by {typeof searchParams.playBy === "string" ? searchParams.playBy : "judge"} ·
                confidence{" "}
                {typeof searchParams.playConf === "string" ? searchParams.playConf : "—"}
              </span>
            </div>
            {typeof searchParams.playConf === "string" &&
              Number(searchParams.playConf) < 0.4 && (
                <p className="mt-2 text-xs font-medium text-amber-700">
                  Low confidence — route this one to human review instead of auto-approving.
                </p>
              )}
            <div className="mt-3 flex flex-wrap gap-1.5">
              {typeof searchParams.playHits === "string" &&
                searchParams.playHits
                  .split(",")
                  .filter(Boolean)
                  .map((hit) => (
                    <span
                      key={`hit-${hit}`}
                      className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 font-mono text-[11px] text-emerald-700"
                    >
                      ✓ {hit}
                    </span>
                  ))}
              {typeof searchParams.playMisses === "string" &&
                searchParams.playMisses
                  .split(",")
                  .filter(Boolean)
                  .map((miss) => (
                    <span
                      key={`miss-${miss}`}
                      className="rounded-full border border-ink-200 bg-ink-50 px-2 py-0.5 font-mono text-[11px] text-ink-500"
                    >
                      ✗ {miss}
                    </span>
                  ))}
            </div>
          </div>
        )}
        <form
          action={gradePlaygroundAction}
          className="mt-3 grid gap-3 rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4 lg:grid-cols-2"
        >
          <input type="hidden" name="agentId" value={agent.id} />
          <textarea
            name="output"
            required
            rows={4}
            aria-label="Playground output"
            placeholder="Paste an agent output to grade…"
            className="rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500"
          />
          <div className="space-y-3">
            <textarea
              name="rubric"
              required
              rows={2}
              aria-label="Playground rubric"
              placeholder="Rubric, e.g. output must summarise urgency and list next steps"
              className="w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500"
            />
            <div className="flex gap-3">
              <select
                name="vertical"
                defaultValue="general"
                aria-label="Playground vertical"
                className="rounded-lg border border-ink-300 dark:border-ink-600 bg-white dark:bg-ink-900 px-3 py-2 text-sm outline-none focus:border-brand-500"
              >
                <option value="general">Vertical: general</option>
                <option value="legal">Vertical: legal</option>
                <option value="healthcare">Vertical: healthcare</option>
                <option value="insurance">Vertical: insurance</option>
                <option value="ecommerce">Vertical: ecommerce</option>
              </select>
              <button
                type="submit"
                className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
              >
                Grade output
              </button>
            </div>
          </div>
        </form>
      </section>

      <section className="mt-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-1.5 text-sm font-semibold text-ink-900 dark:text-ink-100">
              <Award className="h-4 w-4 text-emerald-600" /> Benchmark certification
            </h2>
            <p className="mt-1 text-xs leading-5 text-ink-500 dark:text-ink-400">
              Public suites for {agent.category.name} — a pass mints the Verified pass-rate badge
              on your listing. The nightly canary refreshes stale results.
            </p>
          </div>
          <Link
            href="/benchmarks"
            className="text-xs font-medium text-brand-700 hover:underline dark:text-brand-300"
          >
            About benchmarks
          </Link>
        </div>
        {suites.length === 0 ? (
          <p className="mt-3 rounded-xl border border-dashed border-ink-300 px-4 py-8 text-center text-sm text-ink-500">
            No benchmark suite for this category yet.
          </p>
        ) : (
          <ul className="mt-3 space-y-3">
            {suites.map((suite) => {
              const result = certificationBySuite.get(suite.id);
              return (
                <li
                  key={suite.id}
                  className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-ink-200 bg-white p-4 dark:border-ink-700 dark:bg-ink-900"
                >
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-ink-900 dark:text-ink-100">
                      {suite.name}
                    </p>
                    <p className="mt-0.5 text-xs text-ink-500 dark:text-ink-400">
                      {suite.description}
                    </p>
                    <p className="mt-1 text-[11px] text-ink-400">
                      {suite._count.cases} cases · slug {suite.slug}
                    </p>
                  </div>
                  <div className="flex shrink-0 flex-col items-end gap-2">
                    {result ? (
                      <>
                        <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300">
                          {Math.round(result.passRate * 100)}% · {result.passed}/{result.total} ·{" "}
                          {result.trigger}
                        </span>
                        <span className="text-[11px] text-ink-400">
                          Last run {formatDate(result.ranAt)}
                        </span>
                      </>
                    ) : (
                      <span className="rounded-full border border-ink-200 bg-ink-50 px-2.5 py-1 text-xs font-medium text-ink-500 dark:border-ink-700 dark:bg-ink-800 dark:text-ink-300">
                        Not certified yet
                      </span>
                    )}
                    <form action={runCertificationAction}>
                      <input type="hidden" name="agentId" value={agent.id} />
                      <input type="hidden" name="suiteId" value={suite.id} />
                      <button
                        type="submit"
                        className="rounded-lg border border-brand-300 bg-brand-50 px-3 py-1.5 text-xs font-medium text-brand-700 hover:bg-brand-100 dark:bg-brand-500/15 dark:text-brand-300"
                      >
                        {result ? "Re-run certification" : "Run certification"}
                      </button>
                    </form>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
