import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { BadgeCheck, ExternalLink, Plug, Terminal, Wrench } from "lucide-react";
import { prisma } from "@/lib/db";
import { formatCompactNumber, siteUrl } from "@/lib/utils";
import { CopyButton } from "@/components/CopyButton";
import { RiskBadge } from "@/components/AgentCard";

type Props = PageProps<"/mcp/[slug]">;

export async function generateMetadata(props: Props): Promise<Metadata> {
  const params = await props.params;
  const server = await prisma.mcpServer.findUnique({ where: { slug: params.slug } });
  if (!server) return { title: "MCP server not found" };
  return { title: `${server.name} — MCP server`, description: server.tagline };
}

const installSnippets: Record<string, (endpoint: string | null) => string> = {
  stdio: (endpoint) =>
    `npx @modelcontextprotocol/inspector ${endpoint ?? "node server.js"}`,
  http: (endpoint) => `curl -X POST ${endpoint ?? "https://example.com/mcp"} \\  -H "Authorization: Bearer $MCP_TOKEN"`,
};

export default async function McpDetailPage(props: Props) {
  const params = await props.params;
  const server = await prisma.mcpServer.findUnique({
    where: { slug: params.slug },
    include: {
      agents: {
        where: { status: "PUBLISHED" },
        select: { id: true, slug: true, name: true, tagline: true, riskLevel: true, verified: true, ratingAverage: true },
        orderBy: { downloads: "desc" },
      },
    },
  });
  if (!server) notFound();

  const tools = (server.tools ?? []) as { name?: string; description?: string }[];
  const snippet = (installSnippets[server.transport] ?? installSnippets.stdio)(server.endpoint);
  const connector = server.transport === "stdio" ? `npx ${server.endpoint ?? server.slug}` : (server.endpoint ?? "");

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:px-8">
      <nav className="flex items-center gap-2 text-sm text-ink-500 dark:text-ink-400">
        <Link href="/mcp" className="hover:text-ink-900 dark:hover:text-ink-50">
          MCP
        </Link>
        <span aria-hidden>/</span>
        <span className="text-ink-800 dark:text-ink-200">{server.name}</span>
      </nav>

      <header className="mt-6 flex flex-col gap-6 border-b border-ink-200 dark:border-ink-700 pb-8 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex gap-4">
          <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-ink-700 to-ink-950 text-white shadow-lg">
            <Plug className="h-7 w-7" />
          </span>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">{server.name}</h1>
              {server.verified && (
                <span className="inline-flex items-center gap-1 rounded-full border border-brand-200 bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
                  <BadgeCheck className="h-3.5 w-3.5" /> Verified
                </span>
              )}
              <span className="rounded-full border border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 px-2 py-0.5 text-xs font-mono font-medium uppercase text-ink-600 dark:text-ink-300">
                {server.transport}
              </span>
            </div>
            <p className="mt-1 max-w-2xl text-sm leading-6 text-ink-600 dark:text-ink-300">{server.tagline}</p>
            <div className="mt-3 flex flex-wrap items-center gap-4 text-sm text-ink-500 dark:text-ink-400">
              <span className="inline-flex items-center gap-1.5">
                <Terminal className="h-4 w-4" />
                {formatCompactNumber(server.installs)} installs
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Wrench className="h-4 w-4" />
                {tools.length} tool{tools.length === 1 ? "" : "s"}
              </span>
              <span>
                Used by {server.agents.length} agent{server.agents.length === 1 ? "" : "s"}
              </span>
            </div>
          </div>
        </div>
        {server.homepage && (
          <a
            href={server.homepage}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-ink-300 dark:border-ink-600 px-4 py-2.5 text-sm font-semibold text-ink-700 dark:text-ink-300 transition hover:border-ink-400 hover:bg-ink-50 dark:hover:bg-ink-800"
          >
            Homepage <ExternalLink className="h-3.5 w-3.5" />
          </a>
        )}
      </header>

      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{
          __html: JSON.stringify({
            "@context": "https://schema.org",
            "@type": "SoftwareApplication",
            name: server.name,
            description: server.tagline,
            applicationCategory: "DeveloperApplication",
            url: siteUrl(`/mcp/${server.slug}`),
            offers: { "@type": "Offer", price: "0", priceCurrency: "usd" },
          }),
        }}
      />

      <div className="mt-8 grid gap-8 lg:grid-cols-[1fr_320px]">
        <div className="min-w-0 space-y-8">
          <section>
            <h2 className="text-lg font-semibold text-ink-950 dark:text-white">About</h2>
            <p className="mt-2 text-sm leading-7 text-ink-600 dark:text-ink-300">{server.description}</p>
          </section>

          <section>
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-ink-950 dark:text-white">Tools</h2>
              <CopyButton text={JSON.stringify(tools, null, 2)} label="Copy JSON" />
            </div>
            <ul className="mt-3 space-y-3">
              {tools.map((tool) => (
                <li
                  key={tool.name}
                  className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4 transition hover:border-brand-300 hover:shadow-md"
                >
                  <p className="font-mono text-sm font-semibold text-ink-900 dark:text-ink-100">{tool.name}</p>
                  <p className="mt-1 text-sm leading-6 text-ink-500 dark:text-ink-400">{tool.description}</p>
                </li>
              ))}
            </ul>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-ink-950 dark:text-white">
              Agents using this server{" "}
              <span className="text-sm font-normal text-ink-500 dark:text-ink-400">({server.agents.length})</span>
            </h2>
            {server.agents.length === 0 ? (
              <p className="mt-3 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-4 py-6 text-center text-sm text-ink-500 dark:text-ink-400">
                No published agents connect to this server yet.
              </p>
            ) : (
              <ul className="mt-3 space-y-3">
                {server.agents.map((agent) => (
                  <li key={agent.id}>
                    <Link
                      href={`/agents/${agent.slug}`}
                      className="group flex items-start gap-3 rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4 transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-md"
                    >
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-600 text-sm font-bold text-white">
                        {agent.name.charAt(0)}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-ink-950 dark:text-white group-hover:text-brand-700">
                            {agent.name}
                          </span>
                          <RiskBadge level={agent.riskLevel} />
                        </span>
                        <span className="mt-0.5 block truncate text-xs text-ink-500 dark:text-ink-400">
                          {agent.tagline}
                        </span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <aside className="space-y-5 lg:sticky lg:top-24 lg:self-start">
          <div className="rounded-xl border border-ink-800 bg-ink-950 p-4">
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs font-medium uppercase tracking-wide text-ink-400">
                  Connect
                </p>
                <code className="mt-1 block truncate font-mono text-sm text-emerald-300">
                  {connector}
                </code>
              </div>
              <CopyButton text={connector} />
            </div>
          </div>

          <div className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
            <h3 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Inspector</h3>
            <p className="mt-1 text-xs leading-5 text-ink-500 dark:text-ink-400">
              Inspect and call the server&apos;s tools interactively:
            </p>
            <pre className="mt-3 overflow-x-auto rounded-lg bg-ink-50 dark:bg-ink-800 p-3 font-mono text-[11px] leading-5 text-ink-700 dark:text-ink-300">
              {snippet}
            </pre>
            <div className="mt-3">
              <CopyButton text={snippet} label="Copy command" />
            </div>
          </div>

          <div className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
            <h3 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Server details</h3>
            <dl className="mt-3 space-y-2.5 text-sm">
              <div className="flex justify-between gap-3">
                <dt className="text-ink-500 dark:text-ink-400">Transport</dt>
                <dd className="font-mono font-medium capitalize text-ink-900 dark:text-ink-100">{server.transport}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-ink-500 dark:text-ink-400">Endpoint</dt>
                <dd className="max-w-48 truncate font-mono text-xs text-ink-900 dark:text-ink-100">
                  {server.endpoint ?? "—"}
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-ink-500 dark:text-ink-400">Installs</dt>
                <dd className="font-medium text-ink-900 dark:text-ink-100">
                  {formatCompactNumber(server.installs)}
                </dd>
              </div>
            </dl>
          </div>
        </aside>
      </div>
    </div>
  );
}
