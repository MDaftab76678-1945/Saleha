import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { AlertCircle, History, Play, Terminal } from "lucide-react";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { formatDate } from "@/lib/utils";
import { diffLines } from "@/lib/diff";
import { inputLimit } from "@/lib/sandbox-exec";
import { runPlaygroundAction } from "./actions";
import { SandboxStream } from "./SandboxStream";
import { PlaygroundTools } from "./PlaygroundTools";
import { OutputBlock } from "./OutputBlock";

export const metadata: Metadata = { title: "Sandbox playground" };

type Demo = { input?: string };

export default async function PlaygroundPage(props: PageProps<"/agents/[slug]/playground">) {
  const params = await props.params;
  const searchParams = await props.searchParams;

  const agent = await prisma.agent.findUnique({
    where: { slug: params.slug },
    select: {
      id: true,
      slug: true,
      name: true,
      tagline: true,
      version: true,
      status: true,
      demo: true,
      installCommand: true,
      seller: { select: { name: true } },
    },
  });
  if (!agent || agent.status !== "PUBLISHED") notFound();
  const maxInput = inputLimit(agent.slug);

  const user = await requireUser(`/agents/${agent.slug}/playground`);

  const requestedRunId = typeof searchParams.run === "string" ? searchParams.run : null;
  const diffRunId = typeof searchParams.diff === "string" ? searchParams.diff : null;
  const [requestedRun, latestRun, diffRun, history] = await Promise.all([
    requestedRunId
      ? prisma.playgroundRun.findUnique({
          where: { id: requestedRunId },
          include: { artifacts: { select: { id: true, name: true } } },
        })
      : Promise.resolve(null),
    prisma.playgroundRun.findFirst({
      where: { agentId: agent.id, userId: user.sub },
      orderBy: { createdAt: "desc" },
      include: { artifacts: { select: { id: true, name: true } } },
    }),
    diffRunId
      ? prisma.playgroundRun.findUnique({ where: { id: diffRunId } })
      : Promise.resolve(null),
    prisma.playgroundRun.findMany({
      where: { agentId: agent.id, userId: user.sub },
      orderBy: { createdAt: "desc" },
      take: 10,
      select: { id: true, input: true, status: true, durationMs: true, createdAt: true },
    }),
  ]);

  const run =
    requestedRun && requestedRun.userId === user.sub ? requestedRun : latestRun;
  const diffPartner = diffRun && diffRun.userId === user.sub ? diffRun : null;
  const diff =
    run && diffPartner && run.output && diffPartner.output && run.id !== diffPartner.id
      ? diffLines(diffPartner.output, run.output)
      : null;
  const demo = (agent.demo ?? null) as Demo | null;
  const error = typeof searchParams.error === "string" ? searchParams.error : null;

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:px-8">
      <nav className="flex items-center gap-2 text-sm text-ink-500 dark:text-ink-400">
        <Link href="/browse" className="hover:text-ink-900 dark:hover:text-ink-50">
          Browse
        </Link>
        <span aria-hidden>/</span>
        <Link href={`/agents/${agent.slug}`} className="hover:text-ink-900 dark:hover:text-ink-50">
          {agent.name}
        </Link>
        <span aria-hidden>/</span>
        <span className="text-ink-800 dark:text-ink-200">Playground</span>
      </nav>

      <div className="mt-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">
            {agent.name} — sandbox playground
          </h1>
          <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
            Run the demo agent with your own input. v{agent.version} · by {agent.seller.name}
          </p>
        </div>
        <Link
          href={`/agents/${agent.slug}`}
          className="rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm font-medium text-ink-600 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
        >
          ← Back to listing
        </Link>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="space-y-5">
          <form
            id="run"
            action={runPlaygroundAction}
            className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5"
          >
            <input type="hidden" name="slug" value={agent.slug} />
            <label className="block text-sm">
              <span className="mb-1 block text-xs font-medium text-ink-500 dark:text-ink-400">
                Input prompt (max {maxInput.toLocaleString("en-US")} chars)
              </span>
              <textarea
                name="input"
                required
                rows={4}
                maxLength={maxInput}
                defaultValue={demo?.input ?? ""}
                placeholder="Describe the task for this agent…"
                className="w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2.5 text-sm text-ink-800 dark:text-ink-200 placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100"
              />
            </label>
            <PlaygroundTools lastOutput={run?.output ?? ""} />
            <div className="mt-3 flex items-center justify-between gap-3">
              <p className="flex items-center gap-1.5 text-xs text-ink-400">
                <Terminal className="h-3.5 w-3.5" /> Runs are sandboxed and deterministic — no
                network or host access.
              </p>
              <button
                type="submit"
                className="flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700"
              >
                <Play className="h-4 w-4" />
                Run agent
              </button>
            </div>
          </form>

          {error === "empty" && (
            <div className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300">
              <AlertCircle className="h-4 w-4" /> Enter an input before running the agent.
            </div>
          )}
          {error === "trial" && (
            <div className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300">
              <AlertCircle className="h-4 w-4" /> Free trial limit reached (3 runs per day).
              Purchase this agent or run it from your own library for unlimited runs.
            </div>
          )}

          <SandboxStream slug={agent.slug} maxInput={maxInput} />

          {diff && (
            <div className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">
                  Diff vs run {formatDate(diffPartner!.createdAt)}
                </h2>
                <span className="text-xs text-ink-400">
                  {diff.filter((l) => l.type === "left").length} removed ·{" "}
                  {diff.filter((l) => l.type === "right").length} added
                </span>
              </div>
              <pre className="mt-3 max-h-[320px] overflow-auto whitespace-pre-wrap rounded-lg bg-ink-50 dark:bg-ink-950 p-3 font-mono text-[12px] leading-5">
                {diff.map((line, index) => (
                  <span
                    key={index}
                    className={
                      line.type === "left"
                        ? "block bg-red-50 text-red-800 dark:bg-red-500/10 dark:text-red-300"
                        : line.type === "right"
                          ? "block bg-emerald-50 text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-300"
                          : "block text-ink-500 dark:text-ink-400"
                    }
                  >
                    {line.type === "left" ? "- " : line.type === "right" ? "+ " : "  "}
                    {line.text}
                  </span>
                ))}
              </pre>
            </div>
          )}

          <div id="output" className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Output</h2>
              {run && (
                <span className="flex flex-wrap items-center gap-2 text-xs text-ink-400">
                  <span
                    className={
                      run.sandboxMode === "REAL"
                        ? "rounded-full bg-emerald-100 px-2 py-0.5 font-medium text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300"
                        : "rounded-full bg-amber-100 px-2 py-0.5 font-medium text-amber-800 dark:bg-amber-500/15 dark:text-amber-300"
                    }
                  >
                    {run.sandboxMode === "REAL" ? "real · docker" : "simulated"}
                  </span>
                  {run.attestation && (
                    <span
                      title={`HMAC-SHA256 attestation — verify: GET /api/runs/${run.id}/attest`}
                      className="rounded-full bg-ink-100 px-2 py-0.5 font-mono font-medium text-ink-700 dark:bg-ink-800 dark:text-ink-300"
                    >
                      attested · {run.attestation.slice(0, 12)}…
                    </span>
                  )}
                  {run.status.toLowerCase()} · {run.durationMs ?? 0}ms ·{" "}
                  {formatDate(run.createdAt)}
                </span>
              )}
            </div>
            {run?.output ? (
              <OutputBlock output={run.output} />
            ) : (
              <p className="mt-3 rounded-lg border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-4 py-8 text-center text-sm text-ink-500 dark:text-ink-400">
                No runs yet — submit an input to see the sandbox transcript here.
              </p>
            )}
            {run && run.artifacts.length > 0 && (
              <div className="mt-3">
                <h3 className="text-xs font-medium text-ink-500 dark:text-ink-400">
                  Artifacts ({run.artifacts.length})
                </h3>
                <ul className="mt-1.5 flex flex-wrap gap-2">
                  {run.artifacts.map((artifact) => (
                    <li key={artifact.id}>
                      <a
                        href={`/api/runs/${run.id}/artifacts/${encodeURIComponent(artifact.name)}`}
                        download
                        className="inline-flex items-center gap-1.5 rounded-lg border border-ink-200 dark:border-ink-700 px-2.5 py-1.5 font-mono text-xs text-ink-700 dark:text-ink-300 hover:border-brand-400 hover:text-brand-700 dark:hover:text-brand-300"
                      >
                        ⬇ {artifact.name}
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>

        <aside className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-ink-900 dark:text-ink-100">
            <History className="h-4 w-4 text-ink-400" /> Your recent runs
          </h2>
          {history.length === 0 ? (
            <p className="mt-3 text-sm text-ink-500 dark:text-ink-400">Nothing here yet.</p>
          ) : (
            <ul className="mt-3 space-y-3">
              {history.map((entry) => (
                <li key={entry.id}>
                  <Link
                    href={`/agents/${agent.slug}/playground?run=${entry.id}#output`}
                    className="block rounded-lg border border-ink-100 dark:border-ink-800 p-3 transition hover:border-brand-300"
                  >
                    <p className="truncate text-xs font-medium text-ink-800 dark:text-ink-200">{entry.input}</p>
                    <p className="mt-1 text-[11px] text-ink-400">
                      {entry.status.toLowerCase()} · {entry.durationMs ?? 0}ms ·{" "}
                      {formatDate(entry.createdAt)}
                    </p>
                  </Link>
                  {run && run.id !== entry.id && (
                    <p className="mt-1 pr-3 text-right">
                      <Link
                        href={`/agents/${agent.slug}/playground?run=${run.id}&diff=${entry.id}#output`}
                        className="text-[11px] font-medium text-brand-600 hover:text-brand-700 dark:text-brand-400"
                      >
                        diff vs shown ↻
                      </Link>
                    </p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </aside>
      </div>
    </div>
  );
}
