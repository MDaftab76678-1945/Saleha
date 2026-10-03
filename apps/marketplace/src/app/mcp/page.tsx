import type { Metadata } from "next";
import Link from "next/link";
import { Activity, BadgeCheck, Plug, Terminal, Wrench } from "lucide-react";
import { prisma } from "@/lib/db";
import { getSession } from "@/lib/auth";
import { formatCompactNumber, formatDate, cn } from "@/lib/utils";
import { runMcpHealthChecksAction } from "./actions";

export const metadata: Metadata = {
  title: "MCP Servers",
  description: "Model Context Protocol servers agents on Saleha connect to — browse the MCP registry.",
};

export default async function McpDirectoryPage(props: PageProps<"/mcp">) {
  const searchParams = await props.searchParams;
  const q = typeof searchParams.q === "string" ? searchParams.q.trim() : "";
  const transport = typeof searchParams.transport === "string" ? searchParams.transport : "";
  const verified = searchParams.verified === "1";
  const justChecked = searchParams.checked === "1";
  const session = await getSession();
  const isAdmin = session?.role === "ADMIN";

  const transports = await prisma.mcpServer.groupBy({ by: ["transport"], _count: true, orderBy: { transport: "asc" } });

  const servers = await prisma.mcpServer.findMany({
    where: {
      ...(q ? { OR: [{ name: { contains: q, mode: "insensitive" } }, { tagline: { contains: q, mode: "insensitive" } }] } : {}),
      ...(transport ? { transport } : {}),
      ...(verified ? { verified: true } : {}),
    },
    orderBy: { installs: "desc" },
    include: { _count: { select: { agents: true } } },
  });

  function chipHref(next: Record<string, string | null>) {
    const params = new URLSearchParams();
    const merged = { q: q || null, transport: transport || null, verified: verified ? "1" : null, ...next };
    for (const [key, value] of Object.entries(merged)) {
      if (value) params.set(key, value);
    }
    const qs = params.toString();
    return `/mcp${qs ? `?${qs}` : ""}`;
  }

  const chipClass = (active: boolean) =>
    cn(
      "rounded-full border px-3 py-1 text-xs font-medium transition",
      active
        ? "border-brand-500 bg-brand-600 text-white"
        : "border-ink-200 bg-white text-ink-600 hover:border-brand-300 hover:text-brand-700 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-300 dark:hover:border-brand-500 dark:hover:text-brand-300"
    );

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
      <div className="max-w-2xl">
        <p className="eyebrow mb-3 text-brand-700 dark:text-brand-300">No. 06 — Protocol directory</p>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-brand-200 bg-brand-50 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
          <Plug className="h-3.5 w-3.5" /> MCP registry
        </span>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight text-ink-950 dark:text-white">
          MCP servers
        </h1>
        <p className="mt-2 text-sm leading-6 text-ink-500 dark:text-ink-400">
          The Model Context Protocol gives agents a standard way to talk to tools and data
          sources. Every server listed here declares its transport, endpoint and exposed tools,
          and shows which marketplace agents already connect to it.
        </p>
      </div>

      {(justChecked || isAdmin) && (
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-ink-200 bg-white px-4 py-3 dark:border-ink-700 dark:bg-ink-900">
          <p className="flex items-center gap-2 text-sm text-ink-600 dark:text-ink-300">
            <Activity className="h-4 w-4 text-brand-600" />
            {justChecked
              ? "Health checks just ran — statuses below are fresh."
              : "Ping every listed server and refresh its status badge."}
          </p>
          {isAdmin && (
            <form action={runMcpHealthChecksAction}>
              <button
                type="submit"
                className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-700"
              >
                Run health checks
              </button>
            </form>
          )}
        </div>
      )}

      <form method="get" className="mt-6 flex flex-wrap items-center gap-3">
        <input
          type="search"
          name="q"
          defaultValue={q}
          placeholder="Search MCP servers…"
          className="w-64 rounded-lg border border-ink-300 bg-white px-3 py-2 text-sm text-ink-800 placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100 dark:border-ink-600 dark:bg-ink-900 dark:text-ink-100"
        />
        <button
          type="submit"
          className="rounded-lg bg-ink-950 px-4 py-2 text-sm font-semibold text-white transition hover:bg-ink-800 dark:bg-brand-600 dark:hover:bg-brand-500"
        >
          Search
        </button>
      </form>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Link href={chipHref({ transport: null })} className={chipClass(!transport)}>
          All transports
        </Link>
        {transports.map((item) => (
          <Link
            key={item.transport}
            href={chipHref({ transport: item.transport === transport ? null : item.transport })}
            className={chipClass(transport === item.transport)}
          >
            <span className="uppercase">{item.transport}</span> ({item._count})
          </Link>
        ))}
        <Link href={chipHref({ verified: verified ? null : "1" })} className={chipClass(verified)}>
          Verified only
        </Link>
        {(q || transport || verified) && (
          <Link href="/mcp" className="text-xs font-medium text-brand-700 hover:underline dark:text-brand-300">
            Clear all
          </Link>
        )}
      </div>

      {servers.length === 0 ? (
        <p className="mt-8 rounded-2xl border border-dashed border-ink-300 bg-ink-50 px-4 py-10 text-center text-sm text-ink-500 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-400">
          No MCP servers match those filters.
        </p>
      ) : (
        <div className="mt-8 grid gap-4 sm:grid-cols-2">
          {servers.map((server) => {
            const tools = (server.tools ?? []) as { name?: string }[];
            return (
              <Link
                key={server.id}
                href={`/mcp/${server.slug}`}
                className="glass-card group relative overflow-hidden rounded-2xl border border-ink-200 bg-white p-6 dark:border-ink-700 dark:bg-ink-900"
              >
                <span className="absolute -right-10 -top-10 h-28 w-28 rounded-full bg-brand-50 opacity-0 blur-2xl transition duration-500 group-hover:opacity-100 dark:bg-brand-500/10" />
                <span className="relative flex items-start justify-between gap-3">
                  <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-ink-700 to-ink-950 text-white shadow-md dark:from-ink-600 dark:to-ink-800">
                    <Plug className="h-5 w-5" />
                  </span>
                  <span className="flex items-center gap-2 text-xs">
                    <span
                      className={cn(
                        "rounded-full border px-2 py-0.5 font-mono font-medium uppercase",
                        server.transport === "http"
                          ? "border-brand-200 bg-brand-50 text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300"
                          : "border-ink-200 bg-ink-50 text-ink-600 dark:border-ink-700 dark:bg-ink-800 dark:text-ink-300"
                      )}
                    >
                      {server.transport}
                    </span>
                    {server.status === "UP" && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> Online
                        {server.latencyMs != null && ` · ${server.latencyMs}ms`}
                      </span>
                    )}
                    {server.status === "DOWN" && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 font-medium text-red-700 dark:bg-red-500/15 dark:text-red-300">
                        <span className="h-1.5 w-1.5 rounded-full bg-red-500" /> Down
                      </span>
                    )}
                    {server.status === "UNKNOWN" && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 font-medium text-amber-700 dark:bg-amber-500/15 dark:text-amber-300">
                        <span className="h-1.5 w-1.5 rounded-full bg-amber-500" /> Unchecked
                      </span>
                    )}
                    {server.verified && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">
                        <BadgeCheck className="h-3.5 w-3.5" /> Verified
                      </span>
                    )}
                  </span>
                </span>

                <span className="relative mt-4 block text-base font-semibold text-ink-950 group-hover:text-brand-700 dark:text-white dark:group-hover:text-brand-300">
                  {server.name}
                </span>
                <span className="relative mt-1 block text-sm leading-6 text-ink-500 dark:text-ink-400">
                  {server.tagline}
                </span>

                <span className="relative mt-4 flex flex-wrap gap-1.5">
                  {tools.slice(0, 4).map((tool) => (
                    <span
                      key={tool.name}
                      className="inline-flex items-center gap-1 rounded-md bg-ink-50 px-2 py-0.5 font-mono text-[11px] text-ink-600 dark:bg-ink-800 dark:text-ink-300"
                    >
                      <Wrench className="h-3 w-3" /> {tool.name}
                    </span>
                  ))}
                  {tools.length > 4 && (
                    <span className="rounded-md px-2 py-0.5 text-[11px] text-ink-400">
                      +{tools.length - 4} more
                    </span>
                  )}
                </span>

                <span className="relative mt-4 flex items-center justify-between border-t border-ink-100 pt-3 text-xs text-ink-500 dark:border-ink-800 dark:text-ink-400">
                  <span className="inline-flex items-center gap-1.5">
                    <Terminal className="h-3.5 w-3.5" />
                    {server._count.agents} agent{server._count.agents === 1 ? "" : "s"} connected
                    {server.lastCheckedAt && (
                      <span className="text-ink-400">· checked {formatDate(server.lastCheckedAt)}</span>
                    )}
                  </span>
                  <span className="font-medium text-ink-600 dark:text-ink-300">
                    {formatCompactNumber(server.installs)} installs
                  </span>
                </span>
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}
