import type { Metadata } from "next";
import Link from "next/link";
import { Eye, Pencil, Plus, Send, FlaskConical } from "lucide-react";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { formatPrice, cn } from "@/lib/utils";
import { submitForReviewAction, withdrawAgentAction, runEvalsAction } from "./actions";

export const metadata: Metadata = { title: "My agents" };

const statusStyles: Record<string, string> = {
  DRAFT: "bg-ink-100 dark:bg-ink-800 text-ink-600 dark:text-ink-300 border-ink-200 dark:border-ink-700",
  PENDING: "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30",
  PUBLISHED: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
  SUSPENDED: "bg-red-50 text-red-700 border-red-200 dark:bg-red-500/15 dark:text-red-300 dark:border-red-500/30",
  QUARANTINED: "bg-orange-50 text-orange-700 border-orange-200 dark:bg-orange-500/15 dark:text-orange-300 dark:border-orange-500/30",
};

export default async function MyAgentsPage(props: PageProps<"/dashboard/agents">) {
  const user = await requireUser("/dashboard/agents");
  const searchParams = await props.searchParams;

  const agents = await prisma.agent.findMany({
    where: { sellerId: user.sub },
    orderBy: { updatedAt: "desc" },
    include: {
      category: { select: { name: true } },
      _count: { select: { evalTasks: true } },
    },
  });

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">My agents</h1>
          <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
            {agents.length} listing{agents.length === 1 ? "" : "s"} · keep manifests in sync with
            your repo using the CLI.
          </p>
        </div>
        <Link
          href="/dashboard/agents/new"
          className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
        >
          <Plus className="h-4 w-4" /> New agent
        </Link>
      </div>

      {typeof searchParams.created === "string" && (
        <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          Draft <strong>{searchParams.created}</strong> created. Submit it for review when ready.
        </div>
      )}
      {searchParams.saved === "1" && (
        <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          Changes saved.
        </div>
      )}
      {typeof searchParams.evals === "string" && (
        <div className="mt-4 rounded-lg border border-brand-200 bg-brand-50 px-4 py-3 text-sm text-brand-800 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
          Eval harness ran on <strong>{searchParams.evals}</strong>:{" "}
          <strong>
            {searchParams.passed ?? "?"}/{searchParams.total ?? "?"}
          </strong>{" "}
          tasks passed — trust score updated.
        </div>
      )}
      {searchParams.regression === "1" && (
        <div className="mt-3 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <strong>Regression detected</strong> — pass rate dropped by 10+ points versus the previous
          run. Review the latest changes before publishing this version.
        </div>
      )}

      {agents.length === 0 ? (
        <div className="mt-8 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-6 py-14 text-center">
          <h2 className="text-base font-semibold text-ink-900 dark:text-ink-100">No agents yet</h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-ink-500 dark:text-ink-400">
            Publish your first agent from a manifest file or the form — validation and risk
            scoring run automatically.
          </p>
          <Link
            href="/dashboard/agents/new"
            className="mt-5 inline-block rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
          >
            Publish your first agent
          </Link>
        </div>
      ) : (
        <div className="mt-6 space-y-3">
          {agents.map((agent) => (
            <div
              key={agent.id}
              className="flex flex-col gap-4 rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5 sm:flex-row sm:items-center"
            >
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    href={`/agents/${agent.slug}`}
                    className="text-sm font-semibold text-ink-950 dark:text-white hover:text-brand-700"
                  >
                    {agent.name}
                  </Link>
                  <span
                    className={cn(
                      "rounded-full border px-2 py-0.5 text-[11px] font-medium",
                      statusStyles[agent.status]
                    )}
                  >
                    {agent.status.toLowerCase()}
                  </span>
                  {agent.verified && (
                    <span className="rounded-full border border-brand-200 bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
                      verified
                    </span>
                  )}
                </div>
                <p className="mt-1 truncate text-xs text-ink-500 dark:text-ink-400">
                  {agent.category.name} · v{agent.version} ·{" "}
                  {formatPrice(agent.pricing, agent.priceCents, agent.currency)} ·{" "}
                  {agent.downloads} installs · {agent.ratingAverage.toFixed(1)}★ (
                  {agent.ratingCount})
                  {agent.evalPassRate != null && (
                    <span className="ml-1 text-brand-700 dark:text-brand-300">
                      · evals {Math.round(agent.evalPassRate * 100)}%
                    </span>
                  )}
                </p>
                {agent.status === "PENDING" && (
                  <p className="mt-1 text-xs text-amber-700">
                    In review — an admin will approve this listing.
                  </p>
                )}
                {agent.status === "QUARANTINED" && (
                  <p className="mt-1 text-xs text-orange-700">
                    Auto-quarantined by canary evals — the pass rate regressed. Fix the agent,
                    run evals again, then resubmit for review.
                  </p>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {agent.status === "DRAFT" ||
                agent.status === "SUSPENDED" ||
                agent.status === "QUARANTINED" ? (
                  <form action={submitForReviewAction}>
                    <input type="hidden" name="agentId" value={agent.id} />
                    <button
                      type="submit"
                      className="inline-flex items-center gap-1.5 rounded-lg bg-ink-950 px-3 py-1.5 text-xs font-semibold text-white hover:bg-ink-800"
                    >
                      <Send className="h-3.5 w-3.5" /> Submit for review
                    </button>
                  </form>
                ) : null}

                {agent.status === "PENDING" ? (
                  <form action={withdrawAgentAction}>
                    <input type="hidden" name="agentId" value={agent.id} />
                    <button
                      type="submit"
                      className="rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-1.5 text-xs font-medium text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
                    >
                      Withdraw
                    </button>
                  </form>
                ) : null}

                {agent.status === "PUBLISHED" && (
                  <Link
                    href={`/agents/${agent.slug}`}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-1.5 text-xs font-medium text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
                  >
                    <Eye className="h-3.5 w-3.5" /> View
                  </Link>
                )}

                {agent._count.evalTasks > 0 && (
                  <form action={runEvalsAction}>
                    <input type="hidden" name="agentId" value={agent.id} />
                    <button
                      type="submit"
                      title={`Run ${agent._count.evalTasks} eval task${agent._count.evalTasks === 1 ? "" : "s"}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-brand-300 bg-brand-50 px-3 py-1.5 text-xs font-medium text-brand-700 hover:bg-brand-100 dark:bg-brand-500/15 dark:text-brand-300"
                    >
                      <FlaskConical className="h-3.5 w-3.5" /> Run evals
                    </button>
                  </form>
                )}

                <Link
                  href={`/dashboard/agents/${agent.id}/evals`}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-1.5 text-xs font-medium text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
                >
                  <FlaskConical className="h-3.5 w-3.5" /> Eval tasks
                  <span className="text-ink-400">({agent._count.evalTasks})</span>
                </Link>

                <Link
                  href={`/dashboard/agents/${agent.id}/edit`}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-1.5 text-xs font-medium text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
                >
                  <Pencil className="h-3.5 w-3.5" /> Edit
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
