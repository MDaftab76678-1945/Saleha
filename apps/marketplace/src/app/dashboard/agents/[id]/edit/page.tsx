import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";
import { stringify } from "yaml";
import { CheckCircle2, Circle, Gauge } from "lucide-react";
import { AgentForm, type AgentInitial } from "../../AgentForm";
import { requireUser } from "@/lib/auth";
import { prisma } from "@/lib/db";
import { scoreReadiness } from "@/lib/readiness";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "Edit agent" };

export default async function EditAgentPage(props: PageProps<"/dashboard/agents/[id]/edit">) {
  const user = await requireUser("/dashboard/agents");
  const params = await props.params;

  const agent = await prisma.agent.findUnique({ where: { id: params.id } });
  if (!agent) notFound();
  if (agent.sellerId !== user.sub && user.role !== "ADMIN") redirect("/dashboard/agents");

  const categories = await prisma.category.findMany({
    orderBy: { name: "asc" },
    select: { id: true, name: true },
  });

  const manifestRaw = agent.manifest ? stringify(agent.manifest) : "";
  const readiness = scoreReadiness(agent);
  const scoreClasses =
    readiness.score >= 80
      ? "border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300"
      : readiness.score >= 50
        ? "border-amber-300 bg-amber-50 text-amber-700 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-300"
        : "border-red-300 bg-red-50 text-red-700 dark:border-red-500/40 dark:bg-red-500/15 dark:text-red-300";

  const initial: AgentInitial = {
    id: agent.id,
    name: agent.name,
    tagline: agent.tagline,
    description: agent.description,
    categoryId: agent.categoryId,
    pricing: agent.pricing,
    priceDollars: agent.priceCents != null ? (agent.priceCents / 100).toString() : "",
    pricePer1kDollars:
      agent.pricePer1kTokensCents > 0 ? (agent.pricePer1kTokensCents / 100).toString() : "",
    pricePerCallDollars:
      agent.pricePerCallCents != null ? (agent.pricePerCallCents / 100).toString() : "",
    installCommand: agent.installCommand,
    repoUrl: agent.repoUrl ?? "",
    tags: agent.tags.join(", "),
    manifestRaw,
  };

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">Edit {agent.name}</h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        Status: <strong className="capitalize">{agent.status.toLowerCase()}</strong> · updating a
        published listing re-runs risk scoring.
      </p>
      <div className="mt-6">
        <section className="rounded-xl border border-ink-200 bg-white p-4 dark:border-ink-700 dark:bg-ink-900">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-ink-900 dark:text-ink-100">
                <Gauge className="h-4 w-4 text-brand-600" /> Agent-readiness
              </h2>
              <p className="mt-0.5 text-xs text-ink-500 dark:text-ink-400">
                How complete this listing looks to buyers, crawlers and registries.
              </p>
            </div>
            <span
              className={cn(
                "rounded-full border px-3 py-1 text-sm font-semibold",
                scoreClasses
              )}
            >
              {readiness.score}/100
            </span>
          </div>
          <ul className="mt-3 grid gap-1.5 sm:grid-cols-2">
            {readiness.checks.map((check) => (
              <li key={check.id} className="flex items-start gap-2 text-xs">
                {check.passed ? (
                  <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" />
                ) : (
                  <Circle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink-300 dark:text-ink-600" />
                )}
                <span
                  className={
                    check.passed
                      ? "text-ink-600 dark:text-ink-300"
                      : "text-ink-400 dark:text-ink-500"
                  }
                >
                  {check.label} <span className="text-ink-400">(+{check.weight})</span>
                </span>
              </li>
            ))}
          </ul>
        </section>
      </div>
      <div className="mt-6">
        <AgentForm categories={categories} initial={initial} />
      </div>
    </div>
  );
}
