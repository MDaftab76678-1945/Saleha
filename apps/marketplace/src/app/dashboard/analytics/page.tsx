import type { Metadata } from "next";
import Link from "next/link";
import { Activity, BarChart3, Download, Eye, Sparkles, TrendingUp } from "lucide-react";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { formatCompactNumber, formatDate } from "@/lib/utils";

export const metadata: Metadata = { title: "Analytics" };

function last30Days(): string[] {
  const days: string[] = [];
  for (let i = 29; i >= 0; i--) {
    const d = new Date();
    d.setHours(0, 0, 0, 0);
    d.setDate(d.getDate() - i);
    days.push(d.toISOString().slice(0, 10));
  }
  return days;
}

export default async function AnalyticsPage() {
  const user = await requireUser("/dashboard/analytics");

  const agents = await prisma.agent.findMany({
    where: { sellerId: user.sub },
    select: { id: true, name: true, slug: true, downloads: true, viewCount: true, status: true, ratingAverage: true },
  });
  const agentIds = agents.map((a) => a.id);

  const [purchases, events] = await Promise.all([
    prisma.purchase.findMany({
      where: { agentId: { in: agentIds }, status: "COMPLETED" },
      select: {
        amountCents: true,
        commissionCents: true,
        createdAt: true,
        buyerId: true,
        agentId: true,
        agent: { select: { name: true, slug: true, pricing: true } },
      },
    }),
    prisma.agentEvent.findMany({
      where: { agentId: { in: agentIds } },
      orderBy: { createdAt: "desc" },
      take: 15,
      select: { type: true, createdAt: true, agent: { select: { name: true } } },
    }),
  ]);

  const totalDownloads = agents.reduce((s, a) => s + a.downloads, 0);
  const totalViews = agents.reduce((s, a) => s + a.viewCount, 0);
  const gross = purchases.reduce((s, p) => s + p.amountCents, 0);
  const earnings = purchases.reduce((s, p) => s + p.commissionCents, 0);

  const days = last30Days();
  const perDay = new Map<string, number>(days.map((d) => [d, 0]));
  for (const purchase of purchases) {
    const key = purchase.createdAt.toISOString().slice(0, 10);
    if (perDay.has(key)) perDay.set(key, (perDay.get(key) ?? 0) + purchase.amountCents);
  }
  const series = days.map((day) => ({ day, value: perDay.get(day) ?? 0 }));
  const maxValue = Math.max(1, ...series.map((d) => d.value));

  const money = (cents: number) => `$${(cents / 100).toFixed(2)}`;

  const nowMs = new Date().getTime();
  const mrrCents = purchases
    .filter(
      (purchase) =>
        purchase.agent.pricing === "SUBSCRIPTION" &&
        purchase.createdAt.getTime() >= nowMs - 30 * 86_400_000
    )
    .reduce((sum, purchase) => sum + purchase.amountCents, 0);

  const firstMonthByBuyer = new Map<string, string>();
  for (const purchase of purchases) {
    const month = purchase.createdAt.toISOString().slice(0, 7);
    const existing = firstMonthByBuyer.get(purchase.buyerId);
    if (!existing || month < existing) firstMonthByBuyer.set(purchase.buyerId, month);
  }

  const monthLabelFmt = new Intl.DateTimeFormat("en-US", { month: "short", year: "numeric" });
  const cohortMonths: string[] = [];
  {
    const d = new Date();
    d.setDate(1);
    for (let i = 5; i >= 0; i--) {
      const m = new Date(d);
      m.setMonth(m.getMonth() - i);
      cohortMonths.push(`${m.getFullYear()}-${String(m.getMonth() + 1).padStart(2, "0")}`);
    }
  }
  const cohorts = new Map(
    cohortMonths.map((month) => [month, { newBuyers: new Set<string>(), returning: new Set<string>(), gross: 0 }])
  );
  for (const purchase of purchases) {
    const month = purchase.createdAt.toISOString().slice(0, 7);
    const bucket = cohorts.get(month);
    if (!bucket) continue;
    if (firstMonthByBuyer.get(purchase.buyerId) === month) bucket.newBuyers.add(purchase.buyerId);
    else bucket.returning.add(purchase.buyerId);
    bucket.gross += purchase.amountCents;
  }
  const cohortRows = cohortMonths.map((month) => ({
    month,
    label: monthLabelFmt.format(new Date(`${month}-01T00:00:00Z`)),
    newBuyers: cohorts.get(month)?.newBuyers.size ?? 0,
    returning: cohorts.get(month)?.returning.size ?? 0,
    gross: cohorts.get(month)?.gross ?? 0,
  }));

  const productMap = new Map<
    string,
    { name: string; slug: string; sales: number; gross: number; net: number }
  >();
  for (const purchase of purchases) {
    const existing = productMap.get(purchase.agentId) ?? {
      name: purchase.agent.name,
      slug: purchase.agent.slug,
      sales: 0,
      gross: 0,
      net: 0,
    };
    existing.sales += 1;
    existing.gross += purchase.amountCents;
    existing.net += purchase.amountCents - purchase.commissionCents;
    productMap.set(purchase.agentId, existing);
  }
  const topProducts = [...productMap.values()].sort((a, b) => b.gross - a.gross).slice(0, 5);

  const stats = [
    { label: "Total downloads", value: formatCompactNumber(totalDownloads), icon: Download },
    { label: "Listing views", value: formatCompactNumber(totalViews), icon: Eye },
    { label: "Sales", value: purchases.length.toString(), icon: BarChart3 },
    { label: "Your earnings", value: money(earnings), icon: Sparkles },
    { label: "MRR (est.)", value: money(mrrCents), icon: TrendingUp },
  ];

  if (agents.length === 0) {
    return (
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">Analytics</h1>
        <div className="mt-8 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-6 py-14 text-center">
          <BarChart3 className="mx-auto h-8 w-8 text-ink-400" />
          <h2 className="mt-4 text-base font-semibold text-ink-900 dark:text-ink-100">No agents yet</h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-ink-500 dark:text-ink-400">
            Publish your first agent and its downloads, views and sales will show up here.
          </p>
          <Link
            href="/dashboard/agents/new"
            className="mt-5 inline-block rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
          >
            Create an agent
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">Analytics</h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        Downloads, views and revenue across your listings.
      </p>

      <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {stats.map((stat) => (
          <div key={stat.label} className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
            <div className="flex items-center justify-between">
              <p className="text-xs font-medium uppercase tracking-wider text-ink-400">
                {stat.label}
              </p>
              <stat.icon className="h-4 w-4 text-ink-300" />
            </div>
            <p className="mt-2 text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">{stat.value}</p>
          </div>
        ))}
      </div>

      <div className="mt-6 rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Sales — last 30 days</h2>
          <p className="text-xs text-ink-400">gross {money(gross)} · fees 15%</p>
        </div>
        <div className="mt-4 flex h-36 items-end gap-[3px]">
          {series.map((point) => (
            <div
              key={point.day}
              className="flex-1 rounded-t bg-brand-500/80 transition-all"
              style={{
                height: `${Math.max(3, Math.round((point.value / maxValue) * 100))}%`,
                backgroundColor: point.value > 0 ? undefined : "rgb(229 231 235)",
              }}
              title={`${point.day}: ${money(point.value)}`}
            />
          ))}
        </div>
        <div className="mt-2 flex justify-between text-[11px] text-ink-400">
          <span>{formatDate(new Date(series[0].day))}</span>
          <span>today</span>
        </div>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
          <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">
            Top products by revenue
          </h2>
          {topProducts.length === 0 ? (
            <p className="mt-3 text-sm text-ink-500 dark:text-ink-400">No sales yet.</p>
          ) : (
            <ul className="mt-3 divide-y divide-ink-100">
              {topProducts.map((product) => (
                <li key={product.slug} className="flex items-center justify-between gap-3 py-2.5">
                  <Link
                    href={`/agents/${product.slug}`}
                    className="truncate text-sm font-medium text-ink-800 dark:text-ink-200 hover:text-brand-700"
                  >
                    {product.name}
                  </Link>
                  <div className="flex shrink-0 items-center gap-3 text-xs text-ink-500 dark:text-ink-400">
                    <span>{product.sales} sale{product.sales === 1 ? "" : "s"}</span>
                    <span className="font-semibold text-ink-900 dark:text-ink-100">{money(product.gross)}</span>
                    <span className="text-emerald-700">{money(product.net)} net</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
          <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">
            Customer cohorts — last 6 months
          </h2>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-ink-100 text-left text-xs uppercase tracking-wider text-ink-400">
                <tr>
                  <th className="py-2 pr-3">Month</th>
                  <th className="py-2 pr-3">New buyers</th>
                  <th className="py-2 pr-3">Returning</th>
                  <th className="py-2 text-right">Gross</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {cohortRows.map((row) => (
                  <tr key={row.month}>
                    <td className="py-2 pr-3 font-medium text-ink-800 dark:text-ink-200">{row.label}</td>
                    <td className="py-2 pr-3">{row.newBuyers}</td>
                    <td className="py-2 pr-3">{row.returning}</td>
                    <td className="py-2 text-right">{money(row.gross)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
          <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Per-agent breakdown</h2>
          <ul className="mt-3 divide-y divide-ink-100">
            {agents.map((agent) => (
              <li key={agent.id} className="flex items-center justify-between gap-3 py-2.5">
                <Link
                  href={`/agents/${agent.slug}`}
                  className="truncate text-sm font-medium text-ink-800 dark:text-ink-200 hover:text-brand-700"
                >
                  {agent.name}
                </Link>
                <div className="flex shrink-0 items-center gap-3 text-xs text-ink-500 dark:text-ink-400">
                  <span>{formatCompactNumber(agent.downloads)} installs</span>
                  <span>{formatCompactNumber(agent.viewCount)} views</span>
                  <span
                    className={
                      "rounded-full border px-2 py-0.5 " +
                      (agent.status === "PUBLISHED"
                        ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                        : "border-amber-200 bg-amber-50 text-amber-700")
                    }
                  >
                    {agent.status === "PUBLISHED" ? "Live" : agent.status.toLowerCase()}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <div className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-ink-900 dark:text-ink-100">
            <Activity className="h-4 w-4 text-ink-400" /> Recent activity
          </h2>
          {events.length === 0 ? (
            <p className="mt-3 text-sm text-ink-500 dark:text-ink-400">No events yet.</p>
          ) : (
            <ul className="mt-3 divide-y divide-ink-100">
              {events.map((event, index) => (
                <li key={index} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                  <span className="text-ink-700 dark:text-ink-300">
                    <span className="font-medium">{event.agent.name}</span> —{" "}
                    {event.type === "sold"
                      ? "license sold"
                      : event.type === "approved"
                        ? "listing approved"
                        : event.type === "rejected"
                          ? "listing rejected"
                          : event.type === "suspended"
                            ? "listing suspended"
                            : event.type}
                  </span>
                  <span className="shrink-0 text-xs text-ink-400">
                    {formatDate(event.createdAt)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
