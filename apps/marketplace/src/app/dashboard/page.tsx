import Link from "next/link";
import { CheckCircle2, CircleDashed } from "lucide-react";
import { getSession } from "@/lib/auth";
import { prisma } from "@/lib/db";
import { StatCounter } from "@/components/StatCounter";
import { cn } from "@/lib/utils";

export default async function DashboardOverviewPage() {
  const user = await getSession();
  if (!user) return null;

  const [agentCount, publishedCount, purchaseCount, reviewCount, recentAgents, profile, myAgents, salesCount] =
    await Promise.all([
      prisma.agent.count({ where: { sellerId: user.sub } }),
      prisma.agent.count({ where: { sellerId: user.sub, status: "PUBLISHED" } }),
      prisma.purchase.count({ where: { buyerId: user.sub, status: "COMPLETED" } }),
      prisma.review.count({ where: { buyerId: user.sub } }),
      prisma.agent.findMany({
        where: { sellerId: user.sub },
        orderBy: { updatedAt: "desc" },
        take: 5,
        select: { id: true, slug: true, name: true, status: true, downloads: true, ratingAverage: true },
      }),
      prisma.user.findUnique({
        where: { id: user.sub },
        select: { bio: true, website: true },
      }),
      prisma.agent.findMany({
        where: { sellerId: user.sub },
        select: { demo: true, skills: { select: { id: true } }, mcpServers: { select: { id: true } } },
      }),
      prisma.purchase.count({ where: { status: "COMPLETED", agent: { sellerId: user.sub } } }),
    ]);

  const checklist = [
    {
      label: "Complete your seller profile",
      hint: "Bio and website build buyer trust",
      done: Boolean(profile?.bio && profile?.website),
      href: "/dashboard/settings",
      cta: "Add profile",
    },
    {
      label: "Publish your first agent",
      hint: "Start from a manifest file",
      done: publishedCount > 0,
      href: "/dashboard/agents/new",
      cta: "Publish agent",
    },
    {
      label: "Attach a live sandbox demo",
      hint: "Buyers can try before they buy",
      done: myAgents.some((a) => a.demo != null),
      href: "/dashboard/agents",
      cta: "Edit agent",
    },
    {
      label: "Connect skills or MCP servers",
      hint: "Better discovery in search and the stack builder",
      done: myAgents.some((a) => a.skills.length > 0 || a.mcpServers.length > 0),
      href: "/dashboard/agents",
      cta: "Attach capabilities",
    },
    {
      label: "Make your first sale",
      hint: "Earnings unlock after your first completed purchase",
      done: salesCount > 0,
      href: "/dashboard/earnings",
      cta: "View earnings",
    },
  ];
  const doneCount = checklist.filter((item) => item.done).length;

  const stats = [
    { label: "Agents", value: agentCount, hint: `${publishedCount} published` },
    { label: "Purchases", value: purchaseCount, hint: "lifetime" },
    { label: "Reviews written", value: reviewCount, hint: "as a buyer" },
    { label: "Role", value: user.role.toLowerCase(), hint: user.email },
  ];

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">
        Welcome back, {user.name.split(" ")[0]}
      </h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        Everything you own, buy and publish in one place.
      </p>

      <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {stats.map((stat) => (
          <div
            key={stat.label}
            className="glass-card rounded-2xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4"
          >
            <p className="text-xs text-ink-500 dark:text-ink-400">{stat.label}</p>
            <p className="mt-1 text-2xl font-semibold capitalize text-ink-950 dark:text-white">
              {typeof stat.value === "number" ? <StatCounter value={stat.value} /> : stat.value}
            </p>
            <p className="mt-0.5 truncate text-xs text-ink-400">{stat.hint}</p>
          </div>
        ))}
      </div>

      <div className="mt-8 flex flex-wrap items-center gap-3">
        <Link
          href="/dashboard/agents/new"
          className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
        >
          Publish an agent
        </Link>
        <Link
          href="/browse"
          className="rounded-lg border border-ink-300 dark:border-ink-600 bg-white dark:bg-ink-900 px-4 py-2 text-sm font-semibold text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
        >
          Browse marketplace
        </Link>
        <Link
          href="/docs"
          className="rounded-lg border border-ink-300 dark:border-ink-600 bg-white dark:bg-ink-900 px-4 py-2 text-sm font-semibold text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
        >
          CLI &amp; API docs
        </Link>
      </div>

      <section className="mt-8 rounded-2xl border border-ink-200 bg-white p-5 dark:border-ink-700 dark:bg-ink-900">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Seller checklist</h2>
          <span className="rounded-full bg-brand-50 px-2.5 py-0.5 text-xs font-semibold text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
            {doneCount}/{checklist.length} done
          </span>
        </div>
        <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-ink-100 dark:bg-ink-800">
          <div
            className="h-full rounded-full bg-gradient-to-r from-brand-500 to-brand-700 transition-all"
            style={{ width: `${Math.round((doneCount / checklist.length) * 100)}%` }}
          />
        </div>
        <ul className="mt-4 space-y-2">
          {checklist.map((item) => (
            <li key={item.label} className="flex items-center justify-between gap-3">
              <span className="flex min-w-0 items-center gap-2.5">
                {item.done ? (
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-500" />
                ) : (
                  <CircleDashed className="h-4 w-4 shrink-0 text-ink-300 dark:text-ink-600" />
                )}
                <span className="min-w-0">
                  <span
                    className={cn(
                      "block truncate text-sm",
                      item.done
                        ? "text-ink-400 line-through"
                        : "font-medium text-ink-900 dark:text-ink-100"
                    )}
                  >
                    {item.label}
                  </span>
                  <span className="block truncate text-xs text-ink-400">{item.hint}</span>
                </span>
              </span>
              {!item.done && (
                <Link
                  href={item.href}
                  className="shrink-0 rounded-lg border border-ink-200 px-3 py-1.5 text-xs font-semibold text-ink-700 transition hover:border-brand-300 hover:text-brand-700 dark:border-ink-700 dark:text-ink-200"
                >
                  {item.cta}
                </Link>
              )}
            </li>
          ))}
        </ul>
      </section>

      <section className="mt-8">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Recent agents</h2>
          <Link href="/dashboard/agents" className="text-xs font-medium text-brand-700 hover:underline dark:text-brand-300">
            View all
          </Link>
        </div>

        {recentAgents.length === 0 ? (
          <p className="mt-3 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-4 py-8 text-center text-sm text-ink-500 dark:text-ink-400">
            You haven&apos;t published anything yet — start with a manifest file.
          </p>
        ) : (
          <ul className="mt-3 divide-y divide-ink-100 overflow-hidden rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900">
            {recentAgents.map((agent) => (
              <li key={agent.id} className="flex items-center justify-between gap-3 px-4 py-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-ink-900 dark:text-ink-100">{agent.name}</p>
                  <p className="text-xs text-ink-500 dark:text-ink-400">
                    {agent.status.toLowerCase()} · {agent.downloads} installs ·{" "}
                    {agent.ratingAverage.toFixed(1)}★
                  </p>
                </div>
                <Link
                  href={`/dashboard/agents/${agent.id}/edit`}
                  className="text-xs font-medium text-brand-700 hover:underline dark:text-brand-300"
                >
                  Edit
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
