import type { Metadata } from "next";
import Link from "next/link";
import { Clock3, FlaskConical, Play, Power, Rocket, Timer, Workflow } from "lucide-react";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { formatPrice, cn } from "@/lib/utils";
import { createJobAction, runJobNowAction, toggleJobAction } from "./actions";

export const metadata: Metadata = { title: "Fleet" };

function ago(date: Date | null | undefined): string {
  if (!date) return "never";
  const delta = Math.max(0, Date.now() - date.getTime());
  const minutes = Math.floor(delta / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

export default async function FleetPage() {
  const user = await requireUser("/dashboard/fleet");

  const [purchases, jobs] = await Promise.all([
    prisma.purchase.findMany({
      where: { buyerId: user.sub, status: "COMPLETED" },
      include: {
        agent: {
          select: {
            id: true,
            slug: true,
            name: true,
            pricing: true,
            priceCents: true,
            currency: true,
            evalPassRate: true,
            installCommand: true,
          },
        },
      },
      orderBy: { createdAt: "desc" },
    }),
    prisma.scheduledJob.findMany({
      where: { ownerId: user.sub },
      include: {
        agent: { select: { slug: true, name: true } },
      },
      orderBy: { nextRunAt: "asc" },
    }),
  ]);

  const ownedAgentIds = purchases.map((purchase) => purchase.agent.id);
  const recentRuns = ownedAgentIds.length
    ? await prisma.playgroundRun.findMany({
        where: { userId: user.sub, agentId: { in: ownedAgentIds } },
        orderBy: { createdAt: "desc" },
        take: 30,
        select: { id: true, agentId: true, status: true, createdAt: true },
      })
    : [];

  const lastRunByAgent = new Map<string, { status: string; createdAt: Date }>();
  for (const run of recentRuns) {
    if (!lastRunByAgent.has(run.agentId)) {
      lastRunByAgent.set(run.agentId, { status: run.status, createdAt: run.createdAt });
    }
  }

  const activeJobs = jobs.filter((job) => job.enabled).length;

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight text-ink-950 dark:text-white">
            <Rocket className="h-5 w-5 text-brand-600" /> Fleet
          </h1>
          <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
            Your purchased agents as a managed fleet — last runs, eval health and schedules in one
            place.
          </p>
        </div>
        <div className="flex gap-2 text-xs">
          <span className="rounded-full border border-ink-200 bg-white px-3 py-1 font-medium text-ink-600 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-300">
            {purchases.length} owned
          </span>
          <span className="rounded-full border border-brand-200 bg-brand-50 px-3 py-1 font-medium text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
            {activeJobs} active job{activeJobs === 1 ? "" : "s"}
          </span>
        </div>
      </div>

      {purchases.length === 0 ? (
        <div className="mt-8 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-6 py-14 text-center">
          <h2 className="text-base font-semibold text-ink-900 dark:text-ink-100">No agents owned yet</h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-ink-500 dark:text-ink-400">
            Buy an agent and it becomes part of your fleet — then schedule it, run it and track
            its eval score from here.
          </p>
          <Link
            href="/browse"
            className="mt-5 inline-block rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
          >
            Browse the marketplace
          </Link>
        </div>
      ) : (
        <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {purchases.map((purchase) => {
            const last = lastRunByAgent.get(purchase.agent.id);
            return (
              <div
                key={purchase.id}
                className="rounded-2xl border border-ink-200 bg-white p-5 dark:border-ink-700 dark:bg-ink-900"
              >
                <div className="flex items-start justify-between gap-2">
                  <Link
                    href={`/agents/${purchase.agent.slug}`}
                    className="text-sm font-semibold text-ink-950 hover:text-brand-700 dark:text-white"
                  >
                    {purchase.agent.name}
                  </Link>
                  <span className="text-xs font-medium text-ink-500">
                    {formatPrice(
                      purchase.agent.pricing,
                      purchase.agent.priceCents,
                      purchase.agent.currency
                    )}
                  </span>
                </div>

                <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                  {purchase.agent.evalPassRate != null && (
                    <span className="inline-flex items-center gap-1 rounded-full border border-brand-200 bg-brand-50 px-2 py-0.5 font-medium text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
                      <FlaskConical className="h-3 w-3" /> Evals{" "}
                      {Math.round(purchase.agent.evalPassRate * 100)}%
                    </span>
                  )}
                  <span className="inline-flex items-center gap-1 text-ink-500">
                    <Timer className="h-3.5 w-3.5" />
                    last run {ago(last?.createdAt)}
                    {last && (
                      <span
                        className={cn(
                          "font-medium",
                          last.status === "SUCCEEDED" ? "text-emerald-600" : "text-amber-600"
                        )}
                      >
                        · {last.status.toLowerCase()}
                      </span>
                    )}
                  </span>
                </div>

                <div className="mt-3 flex flex-wrap gap-2">
                  <Link
                    href={`/agents/${purchase.agent.slug}/playground`}
                    className="rounded-lg border border-ink-300 px-2.5 py-1.5 text-xs font-medium text-ink-700 hover:bg-ink-50 dark:border-ink-600 dark:text-ink-300 dark:hover:bg-ink-800"
                  >
                    <Play className="mr-1 inline h-3 w-3" /> Run
                  </Link>
                  <Link
                    href={`/compose?agents=${purchase.agent.slug},ledger-lock`}
                    className="rounded-lg border border-ink-300 px-2.5 py-1.5 text-xs font-medium text-ink-700 hover:bg-ink-50 dark:border-ink-600 dark:text-ink-300 dark:hover:bg-ink-800"
                  >
                    <Workflow className="mr-1 inline h-3 w-3" /> Compose
                  </Link>
                </div>

                <form action={createJobAction} className="mt-4 border-t border-ink-100 pt-3 dark:border-ink-800">
                  <input type="hidden" name="agentId" value={purchase.agent.id} />
                  <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-ink-700 dark:text-ink-200">
                    <Clock3 className="h-3.5 w-3.5 text-brand-600" /> Schedule this agent
                  </p>
                  <div className="flex gap-2">
                    <input
                      name="label"
                      placeholder="Label"
                      className="min-w-0 flex-1 rounded-lg border border-ink-200 bg-white px-2.5 py-1.5 text-xs placeholder:text-ink-400 focus:border-brand-500 focus:outline-none dark:border-ink-700 dark:bg-ink-950 dark:text-white"
                    />
                    <select
                      name="schedule"
                      defaultValue="daily"
                      className="rounded-lg border border-ink-200 bg-white px-2 py-1.5 text-xs dark:border-ink-700 dark:bg-ink-950 dark:text-white"
                    >
                      <option value="hourly">hourly</option>
                      <option value="daily">daily</option>
                      <option value="weekly">weekly</option>
                    </select>
                  </div>
                  <textarea
                    name="prompt"
                    rows={2}
                    placeholder="Task to run on schedule…"
                    className="mt-2 w-full rounded-lg border border-ink-200 bg-white px-2.5 py-1.5 text-xs placeholder:text-ink-400 focus:border-brand-500 focus:outline-none dark:border-ink-700 dark:bg-ink-950 dark:text-white"
                  />
                  <button
                    type="submit"
                    className="mt-2 w-full rounded-lg bg-ink-950 px-3 py-1.5 text-xs font-semibold text-white hover:bg-ink-800"
                  >
                    Add job
                  </button>
                </form>
              </div>
            );
          })}
        </div>
      )}

      <section className="mt-10">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-ink-950 dark:text-white">
          <Clock3 className="h-4 w-4 text-brand-600" /> Scheduled jobs
          <span className="text-sm font-normal text-ink-400">
            · cron endpoint <code className="rounded bg-ink-100 px-1.5 py-0.5 text-xs dark:bg-ink-800">/api/cron/tick</code>
          </span>
        </h2>
        {jobs.length === 0 ? (
          <p className="mt-4 rounded-xl border border-dashed border-ink-300 bg-ink-50 px-4 py-8 text-center text-sm text-ink-500 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-400">
            No jobs yet — schedule an owned agent from a card above.
          </p>
        ) : (
          <div className="mt-4 overflow-x-auto rounded-xl border border-ink-200 dark:border-ink-700">
            <table className="w-full min-w-[720px] text-sm">
              <thead>
                <tr className="border-b border-ink-200 bg-ink-50 text-left text-xs uppercase tracking-wide text-ink-500 dark:border-ink-700 dark:bg-ink-900">
                  <th className="px-4 py-3 font-semibold">Job</th>
                  <th className="px-4 py-3 font-semibold">Agent</th>
                  <th className="px-4 py-3 font-semibold">Every</th>
                  <th className="px-4 py-3 font-semibold">Next run</th>
                  <th className="px-4 py-3 font-semibold">Last run</th>
                  <th className="px-4 py-3 font-semibold">State</th>
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody>
                {jobs.map((job) => (
                  <tr
                    key={job.id}
                    className="border-b border-ink-100 last:border-0 dark:border-ink-800"
                  >
                    <td className="px-4 py-3 font-medium text-ink-900 dark:text-ink-100">
                      {job.label}
                    </td>
                    <td className="px-4 py-3 text-ink-600 dark:text-ink-300">
                      <Link
                        href={`/agents/${job.agent.slug}`}
                        className="hover:text-brand-700 hover:underline"
                      >
                        {job.agent.name}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-ink-600 dark:text-ink-300">{job.schedule}</td>
                    <td className="px-4 py-3 text-ink-600 dark:text-ink-300">
                      {job.enabled ? job.nextRunAt.toLocaleString() : "paused"}
                    </td>
                    <td className="px-4 py-3 text-xs text-ink-500 dark:text-ink-400">
                      {job.lastRunStatus ? (
                        <span
                          className={cn(
                            "font-medium",
                            job.lastRunStatus === "SUCCEEDED"
                              ? "text-emerald-600"
                              : "text-red-600"
                          )}
                        >
                          {job.lastRunStatus}
                        </span>
                      ) : (
                        "—"
                      )}{" "}
                      {ago(job.lastRunAt)}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={cn(
                          "rounded-full border px-2 py-0.5 text-[11px] font-medium",
                          job.enabled
                            ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                            : "border-ink-200 bg-ink-50 text-ink-500 dark:border-ink-700 dark:bg-ink-800"
                        )}
                      >
                        {job.enabled ? "enabled" : "disabled"}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <div className="flex justify-end gap-1.5">
                        <form action={runJobNowAction}>
                          <input type="hidden" name="jobId" value={job.id} />
                          <button
                            type="submit"
                            className="inline-flex items-center gap-1 rounded-lg border border-ink-300 px-2.5 py-1 text-xs font-medium text-ink-700 hover:bg-ink-50 dark:border-ink-600 dark:text-ink-300 dark:hover:bg-ink-800"
                          >
                            <Play className="h-3 w-3" /> Run now
                          </button>
                        </form>
                        <form action={toggleJobAction}>
                          <input type="hidden" name="jobId" value={job.id} />
                          <button
                            type="submit"
                            className="inline-flex items-center gap-1 rounded-lg border border-ink-300 px-2.5 py-1 text-xs font-medium text-ink-700 hover:bg-ink-50 dark:border-ink-600 dark:text-ink-300 dark:hover:bg-ink-800"
                          >
                            <Power className="h-3 w-3" />
                            {job.enabled ? "Pause" : "Resume"}
                          </button>
                        </form>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
