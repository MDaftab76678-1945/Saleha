import { prisma } from "@/lib/db";
import { formatPrice, siteUrl } from "@/lib/utils";
import { getX402Config } from "@/lib/x402";

function clean(value: string): string {
  return value.replace(/\s+/g, " ").trim();
}

type ManifestView = {
  license?: string;
  repository?: string;
  homepage?: string;
  capabilities?: string[];
  runtime?: string;
};

function manifestView(raw: unknown): ManifestView {
  return raw && typeof raw === "object" ? (raw as ManifestView) : {};
}

export function buildAgentsTxt(): string {
  const x402 = getX402Config();
  return [
    "# agents.txt",
    "# Standard: https://agents-txt.com",
    `# JSON: ${siteUrl("/agents.json")}`,
    `# Discovery: ${siteUrl("/llms.txt")} ${siteUrl("/.well-known/ard.json")}`,
    "",
    "Authorization: x-api-key",
    "MCP-Endpoint: /api/mcp/{slug} (Streamable HTTP, one run_agent tool)",
    "Agent-Card: /agents/{slug}/.well-known/agent.json (A2A, + agent-card.json for v1.0)",
    ...(x402 ? ["", "Payments: x402", `Pay-to: ${x402.payTo}`, `Network: ${x402.network}`] : []),
    "",
  ].join("\n");
}

export function buildAgentsJson(): string {
  const x402 = getX402Config();
  return `${JSON.stringify(
    {
      $schema: "https://agents-txt.com/schema/agents-json/v1.0.json",
      version: "1.0",
      standard: "https://agents-txt.com",
      site: {
        name: "Saleha",
        url: siteUrl("/"),
        description:
          "Marketplace for autonomous AI agents — discover, evaluate, install and buy production-ready agents.",
      },
      authorization: {
        protocols: ["x-api-key"],
      },
      mcp: {
        endpoint: siteUrl("/api/mcp/{slug}"),
        transport: "streamable-http",
        tools: ["run_agent"],
      },
      a2a: {
        card: siteUrl("/agents/{slug}/.well-known/agent.json"),
        cardV1: siteUrl("/agents/{slug}/.well-known/agent-card.json"),
        endpoint: siteUrl("/api/a2a/{slug}"),
      },
      ...(x402
        ? {
            payments: {
              protocols: ["x402"],
              payTo: x402.payTo,
              network: x402.network,
              asset: x402.asset,
              assetSymbol: x402.assetSymbol,
              endpoint: siteUrl("/api/v1/agents/{slug}/invoke"),
            },
          }
        : {}),
    },
    null,
    2,
  )}\n`;
}

export function buildAiCatalog(): string {
  return `${JSON.stringify(
    {
      specVersion: "0.91",
      host: {
        name: "Saleha",
        url: siteUrl("/"),
        description:
          "Marketplace for autonomous AI agents with a public registry API, skills directory and MCP catalog.",
      },
      entries: [
        {
          identifier: "urn:saleha:api:registry-agents",
          displayName: "Published agents",
          mediaType: "application/json",
          type: "application/json",
          url: siteUrl("/api/agents"),
          representativeQueries: [
            "list published AI agents",
            "find an agent by slug",
            "which agents are verified and low risk",
          ],
        },
        {
          identifier: "urn:saleha:api:registry-categories",
          displayName: "Marketplace categories",
          mediaType: "application/json",
          type: "application/json",
          url: siteUrl("/api/categories"),
          representativeQueries: [
            "list marketplace categories",
            "how are agents grouped on Saleha",
          ],
        },
        {
          identifier: "urn:saleha:feed:new-agents",
          displayName: "New agents feed",
          mediaType: "application/rss+xml",
          type: "application/rss+xml",
          url: siteUrl("/rss.xml"),
          representativeQueries: [
            "latest published agents",
            "recent additions to the marketplace",
          ],
        },
        {
          identifier: "urn:saleha:doc:llms-txt",
          displayName: "Saleha llms.txt",
          mediaType: "text/markdown",
          type: "text/markdown",
          url: siteUrl("/llms.txt"),
          representativeQueries: [
            "what is Saleha",
            "how do I list an agent on Saleha",
          ],
        },
        {
          identifier: "urn:saleha:doc:registry-api",
          displayName: "Registry API reference",
          mediaType: "text/html",
          type: "text/html",
          url: siteUrl("/docs/registry-api"),
          representativeQueries: [
            "how do I call the Saleha registry API",
            "what endpoints does the registry API expose",
          ],
        },
        {
          identifier: "urn:saleha:doc:registration-runbook",
          displayName: "Agent registration runbook",
          mediaType: "text/html",
          type: "text/html",
          url: siteUrl("/docs/registry-runbook"),
          representativeQueries: [
            "how do I submit my agent to registries",
            "where should I list my agent",
          ],
        },
      ],
    },
    null,
    2,
  )}\n`;
}

export async function buildLlmsTxt(): Promise<string> {
  const [agents, skills, mcpServers, stats] = await Promise.all([
    prisma.agent.findMany({
      where: { status: "PUBLISHED" },
      orderBy: { downloads: "desc" },
      take: 15,
      select: { name: true, slug: true, tagline: true },
    }),
    prisma.skill.findMany({
      orderBy: { installs: "desc" },
      take: 10,
      select: { name: true, slug: true, tagline: true },
    }),
    prisma.mcpServer.findMany({
      orderBy: { installs: "desc" },
      take: 10,
      select: { name: true, slug: true, tagline: true },
    }),
    prisma.agent.aggregate({ _count: { _all: true }, where: { status: "PUBLISHED" } }),
  ]);

  const lines: string[] = [
    "# Saleha",
    "",
    "> Saleha is a marketplace for autonomous AI agents: discover, evaluate, install and buy",
    "> production-ready agents. Every listing is manifest-verified, risk-scored and",
    "> sandbox-tested.",
    "",
    `The catalog currently lists ${stats._count._all} published agents plus a skills directory and an MCP server catalog. Public registry endpoints are open; invoke endpoints authenticate with a bearer sk_ key from the dashboard. Every listing has a plain-Markdown mirror under /md/ for agent consumption.`,
    "",
    "## Documentation",
    "",
    `- [Docs hub](${siteUrl("/docs")}): Quickstart, authentication, streaming, webhooks and rate limits.`,
    `- [Registry API](${siteUrl("/docs/registry-api")}): Endpoint reference for the public registry API.`,
    `- [Registration runbook](${siteUrl("/docs/registry-runbook")}): Submit and refresh listings across registries.`,
    `- [Security](${siteUrl("/security")}): Retention, sessions, API keys and disclosure policy.`,
    "",
    "## Marketplace",
    "",
    `- [Browse agents](${siteUrl("/browse")}): Full catalog with hybrid search.`,
    `- [Categories](${siteUrl("/categories")}): Category index.`,
    `- [Skills](${siteUrl("/skills")}): Skill packages used by Saleha agents.`,
    `- [MCP servers](${siteUrl("/mcp")}): Catalogued Model Context Protocol servers.`,
    `- [Leaderboard](${siteUrl("/leaderboard")}): Top agents by downloads and rating.`,
    "",
    "## Featured agents",
    "",
    ...agents.map((a) => `- [${clean(a.name)}](${siteUrl(`/md/agents/${a.slug}`)}): ${clean(a.tagline)}`),
    "",
    "## Skills",
    "",
    ...skills.map((s) => `- [${clean(s.name)}](${siteUrl(`/md/skills/${s.slug}`)}): ${clean(s.tagline)}`),
    "",
    "## MCP servers",
    "",
    ...mcpServers.map((m) => `- [${clean(m.name)}](${siteUrl(`/md/mcp/${m.slug}`)}): ${clean(m.tagline)}`),
    "",
    "## APIs",
    "",
    `- [GET /api/agents](${siteUrl("/api/agents")}): Published agents as JSON.`,
    `- [GET /api/categories](${siteUrl("/api/categories")}): Categories as JSON.`,
    `- [GET /api/benchmarks](${siteUrl("/api/benchmarks")}): Public benchmark suites and Verified pass-rates.`,
    `- [POST /api/mcp/{slug}](${siteUrl("/api/mcp/{slug}")}): Any published agent as an MCP Streamable HTTP server.`,
    `- [POST /api/a2a/{slug}](${siteUrl("/api/a2a/{slug}")}): A2A JSON-RPC endpoint; cards at /agents/{slug}/.well-known/agent.json.`,
    `- [GET /api/v1/search](${siteUrl("/api/v1/search")}): Keyed hybrid search, scope=marketplace|federated|all.`,
    `- [RSS feed](${siteUrl("/rss.xml")}): New agents as RSS.`,
    "",
    "## Discovery files",
    "",
    `- [llms.txt](${siteUrl("/llms.txt")}): This file.`,
    `- [AI catalog](${siteUrl("/.well-known/ai-catalog.json")}): Capability manifest (ARD).`,
    `- [agents.txt](${siteUrl("/agents.txt")}): Protocol capabilities.`,
    "",
    "## Optional",
    "",
    `- [Pricing](${siteUrl("/pricing")}): Plans and fees for sellers and buyers.`,
    `- [Compose pipelines](${siteUrl("/compose")}): Chain agents into pipelines.`,
    `- [Stack builder](${siteUrl("/stack")}): Assemble an agent stack.`,
    "",
  ];
  return lines.join("\n");
}

export async function renderMarkdownMirror(
  kind: string,
  slug: string
): Promise<string | null> {
  if (kind === "agents") {
    const agent = await prisma.agent.findUnique({
      where: { slug },
      include: {
        category: true,
        seller: { select: { name: true } },
        skills: { select: { name: true, slug: true } },
      },
    });
    if (!agent || agent.status !== "PUBLISHED") return null;
    const manifest = manifestView(agent.manifest);
    const details = [
      `- Slug: \`${agent.slug}\``,
      `- Category: ${agent.category.name}`,
      `- Seller: ${agent.seller.name}`,
      `- Pricing: ${formatPrice(agent.pricing, agent.priceCents, agent.currency)}`,
      `- Version: ${agent.version}`,
      `- Risk: ${agent.riskLevel ?? "Unscored"}`,
      `- Downloads: ${agent.downloads}`,
      manifest.runtime ? `- Runtime: ${manifest.runtime}` : null,
      manifest.license ? `- License: ${manifest.license}` : null,
      manifest.repository ? `- Repository: ${manifest.repository}` : null,
      agent.tags.length > 0 ? `- Tags: ${agent.tags.join(", ")}` : null,
      agent.skills.length > 0
        ? `- Skills: ${agent.skills.map((s) => `[${clean(s.name)}](${siteUrl(`/md/skills/${s.slug}`)})`).join(", ")}`
        : null,
    ].filter(Boolean);
    return [
      `# ${clean(agent.name)}`,
      "",
      `> ${clean(agent.tagline)}`,
      "",
      `Agent listing on Saleha by ${agent.seller.name}.`,
      "",
      agent.description.trim(),
      "",
      "## Install",
      "",
      "```sh",
      agent.installCommand,
      "```",
      "",
      "## Details",
      "",
      ...details,
      "",
      "## Links",
      "",
      `- Listing page: ${siteUrl(`/agents/${agent.slug}`)}`,
      `- Registry API: ${siteUrl(`/api/agents/${agent.slug}`)}`,
      "",
    ].join("\n");
  }

  if (kind === "skills") {
    const skill = await prisma.skill.findUnique({
      where: { slug },
      include: { agents: { where: { status: "PUBLISHED" }, select: { slug: true, name: true } } },
    });
    if (!skill) return null;
    return [
      `# ${clean(skill.name)} (Skill)`,
      "",
      `> ${clean(skill.tagline)}`,
      "",
      `Skill on Saleha — runtime: ${skill.runtime} · ${skill.installs} installs · ${skill.verified ? "verified" : "unverified"}.`,
      "",
      skill.description.trim(),
      "",
      "## Declare in manifest",
      "",
      "```yaml",
      "skills:",
      `  - ${skill.slug}`,
      "```",
      "",
      "## Details",
      "",
      `- Slug: \`${skill.slug}\``,
      `- Runtime: ${skill.runtime}`,
      `- Agents using it: ${skill.agents.length}`,
      skill.agents.length > 0
        ? `- Published agents: ${skill.agents.map((a) => `[${clean(a.name)}](${siteUrl(`/md/agents/${a.slug}`)})`).join(", ")}`
        : null,
      "",
      "## Links",
      "",
      `- Listing page: ${siteUrl(`/skills/${skill.slug}`)}`,
      "",
    ]
      .filter(Boolean)
      .join("\n");
  }

  if (kind === "mcp") {
    const server = await prisma.mcpServer.findUnique({
      where: { slug },
      include: { agents: { where: { status: "PUBLISHED" }, select: { slug: true, name: true } } },
    });
    if (!server) return null;
    const tools = (server.tools ?? []) as { name?: string; description?: string }[];
    return [
      `# ${clean(server.name)} (MCP server)`,
      "",
      `> ${clean(server.tagline)}`,
      "",
      `Model Context Protocol server on Saleha — transport: ${server.transport} · ${server.installs} installs · ${server.verified ? "verified" : "unverified"}.`,
      "",
      server.description.trim(),
      "",
      "## Details",
      "",
      `- Slug: \`${server.slug}\``,
      `- Transport: ${server.transport}`,
      `- Endpoint: ${server.endpoint ?? "not published"}`,
      `- Health: ${server.status}${server.latencyMs != null ? ` (${server.latencyMs} ms)` : ""}`,
      `- Agents using it: ${server.agents.length}`,
      server.agents.length > 0
        ? `- Published agents: ${server.agents.map((a) => `[${clean(a.name)}](${siteUrl(`/md/agents/${a.slug}`)})`).join(", ")}`
        : null,
      "",
      "## Tools",
      "",
      ...(tools.length > 0
        ? tools.map((t) => `- \`${t.name ?? "tool"}\` — ${clean(t.description ?? "")}`)
        : ["- No tool list published."]),
      "",
      "## Links",
      "",
      `- Listing page: ${siteUrl(`/mcp/${server.slug}`)}`,
      "",
    ].join("\n");
  }

  return null;
}
