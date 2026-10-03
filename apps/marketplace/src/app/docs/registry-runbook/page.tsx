import type { Metadata } from "next";
import Link from "next/link";
import { Send, CheckCircle2, RefreshCw } from "lucide-react";

export const metadata: Metadata = {
  title: "Registry runbook",
  description:
    "How to submit Saleha and its listings to every agent registry — discovery files, prepare checklist, registry-by-registry steps and refresh cadence.",
};

const thCls =
  "px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-ink-500 dark:text-ink-400 border-b border-ink-200 dark:border-ink-700";
const tdCls = "px-3 py-2 text-xs text-ink-700 dark:text-ink-300 align-top";
const codeCls =
  "rounded bg-ink-100 px-1.5 py-0.5 font-mono text-[11px] text-ink-800 dark:bg-ink-800 dark:text-ink-200";

const discoveryFiles: { href: string; label: string; note: string }[] = [
  {
    href: "/llms.txt",
    label: "/llms.txt",
    note: "Curated Markdown index — docs, featured listings, APIs.",
  },
  {
    href: "/.well-known/ard.json",
    label: "/.well-known/ard.json",
    note: "ARD capability manifest (also at ai-catalog.json), advertised via Link header.",
  },
  {
    href: "/agents.txt",
    label: "/agents.txt",
    note: "Protocol capabilities (agents.txt v1.0), companion at /agents.json.",
  },
  {
    href: "/robots.txt",
    label: "/robots.txt",
    note: "AI crawler allowlist, sitemap, LLM-Context and Agentmap records.",
  },
  { href: "/sitemap.xml", label: "/sitemap.xml", note: "Every public page including docs." },
];

const registries: { name: string; what: string; notes: string; href?: string }[] = [
  {
    name: "Hugging Face",
    what: "Model/Space card linking the Saleha listing",
    notes: "Repo README doubles as agent-readiness proof; link /agents/{slug}.",
    href: "https://huggingface.co",
  },
  {
    name: "PulseMCP",
    what: "MCP server entries from /mcp",
    notes: "One submission per server; endpoint + tool list from the listing. Outbound ingest runs from Admin → Registries when PULSEMCP_API_KEY is set.",
    href: "https://pulsemcp.com",
  },
  {
    name: "MCP ecosystem registry",
    what: "Server cards for catalogued MCP servers",
    notes: "Follow the official guidance at modelcontextprotocol.io.",
    href: "https://modelcontextprotocol.io",
  },
  {
    name: "skills.sh",
    what: "Skill packages from /skills",
    notes: "Skill name, runtime and install snippet per entry.",
    href: "https://skills.sh",
  },
  {
    name: "A2A Protocol",
    what: "Agent cards per published agent",
    notes: "Live: /agents/{slug}/.well-known/agent.json (v0.x) and agent-card.json (v1.0) — submit the card URL per agent.",
    href: "https://a2a-protocol.org",
  },
  {
    name: "Google Cloud Agent Registry",
    what: "Agent cards / MCP tool specs via Services API",
    notes: "Validates against open specs; register card URL or paste payload.",
    href: "https://docs.cloud.google.com/agent-registry",
  },
  {
    name: "x402 Bazaar",
    what: "Pay-per-invoke service listing",
    notes: "Pay-per-invoke live — 402 challenge + PAYMENT-SIGNATURE on /api/v1 invoke.",
    href: "https://x402.org",
  },
  {
    name: "NANDA",
    what: "Agent directory listing",
    notes: "Submit registry URL + one-line capability summary.",
  },
];

const prepare = [
  "A published Saleha listing URL (/agents/{slug}) that resolves 200.",
  "The agent manifest (JSON or YAML) — version, license, install command, capabilities.",
  "A one-line tagline (≤120 chars) and a 512px logo.",
  "Category + pricing so directories show accurate metadata.",
  "Your site's discovery files live: /llms.txt, /.well-known/ard.json, /agents.txt.",
];

export default function RegistryRunbookPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6 lg:px-8">
      <div className="max-w-2xl">
        <p className="eyebrow mb-3 text-brand-700 dark:text-brand-300">No. 12 — Registry runbook</p>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-brand-200 bg-brand-50 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
          <Send className="h-3.5 w-3.5" /> Distribution checklist
        </span>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight text-ink-950 dark:text-white">
          Registry runbook
        </h1>
        <p className="mt-2 text-sm leading-6 text-ink-500 dark:text-ink-400">
          Agentic discovery happens before anyone clicks. This is the checklist for putting
          Saleha — and every listing — in front of registries, crawlers and terminal agents.
          New here? Start with the{" "}
          <Link
            href="/docs"
            className="font-medium text-brand-700 hover:underline dark:text-brand-300"
          >
            Docs hub
          </Link>
          .
        </p>
      </div>

      <div className="mt-8 flex items-center gap-4">
        <span className="eyebrow text-brand-700 dark:text-brand-300">§ 01 — Your discovery files</span>
        <span className="eyebrow-rule" />
      </div>
      <p className="mt-3 text-sm leading-7 text-ink-600 dark:text-ink-300">
        Saleha already publishes the standard files. Registries and crawlers read these first —
        keep them linked from every submission.
      </p>
      <ul className="mt-4 space-y-2">
        {discoveryFiles.map((file) => (
          <li
            key={file.href}
            className="flex flex-wrap items-baseline gap-x-2 rounded-lg border border-ink-200 bg-white px-3 py-2 dark:border-ink-700 dark:bg-ink-900"
          >
            <Link
              href={file.href}
              className={`font-medium text-brand-700 hover:underline dark:text-brand-300 ${codeCls}`}
            >
              {file.label}
            </Link>
            <span className="text-xs text-ink-500 dark:text-ink-400">{file.note}</span>
          </li>
        ))}
      </ul>

      <div className="mt-8 flex items-center gap-4">
        <span className="eyebrow text-brand-700 dark:text-brand-300">§ 02 — Before you submit</span>
        <span className="eyebrow-rule" />
      </div>
      <ul className="mt-4 space-y-2">
        {prepare.map((item) => (
          <li
            key={item}
            className="flex items-start gap-2 text-sm leading-6 text-ink-600 dark:text-ink-300"
          >
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
            {item}
          </li>
        ))}
      </ul>

      <div className="mt-8 flex items-center gap-4">
        <span className="eyebrow text-brand-700 dark:text-brand-300">§ 03 — Registry checklist</span>
        <span className="eyebrow-rule" />
      </div>
      <div className="mt-4 overflow-x-auto rounded-xl border border-ink-200 dark:border-ink-700">
        <table className="w-full min-w-[640px] border-collapse">
          <thead>
            <tr>
              <th className={thCls}>Registry</th>
              <th className={thCls}>What to submit</th>
              <th className={thCls}>Notes</th>
            </tr>
          </thead>
          <tbody>
            {registries.map((registry) => (
              <tr key={registry.name}>
                <td className={tdCls}>
                  {registry.href ? (
                    <a
                      href={registry.href}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-medium text-brand-700 hover:underline dark:text-brand-300"
                    >
                      {registry.name}
                    </a>
                  ) : (
                    <span className="font-medium text-ink-900 dark:text-ink-100">
                      {registry.name}
                    </span>
                  )}
                </td>
                <td className={tdCls}>{registry.what}</td>
                <td className={tdCls}>{registry.notes}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="mt-8 flex items-center gap-4">
        <span className="eyebrow text-brand-700 dark:text-brand-300">§ 04 — Keep it fresh</span>
        <span className="eyebrow-rule" />
      </div>
      <ul className="mt-4 space-y-2">
        <li className="flex items-start gap-2 text-sm leading-6 text-ink-600 dark:text-ink-300">
          <RefreshCw className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" />
          Re-submit on every version bump — directories index freshness, dead links get delisted.
        </li>
        <li className="flex items-start gap-2 text-sm leading-6 text-ink-600 dark:text-ink-300">
          <RefreshCw className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" />
          Refresh /llms.txt links when listings are added or renamed (the file is regenerated
          from the catalog every request).
        </li>
        <li className="flex items-start gap-2 text-sm leading-6 text-ink-600 dark:text-ink-300">
          <RefreshCw className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" />
          Watch the /sitemap.xml and robots.txt records — <code className={codeCls}>LLM-Context</code>{" "}
          and <code className={codeCls}>Agentmap</code> must stay accurate after domain changes.
        </li>
        <li className="flex items-start gap-2 text-sm leading-6 text-ink-600 dark:text-ink-300">
          <RefreshCw className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" />
          Federated inbound feeds (PulseMCP via <code className={codeCls}>PULSEMCP_API_KEY</code>,
          x402 Bazaar via <code className={codeCls}>X402_REGISTRY_URL</code>) refresh from Admin →
          Registries; A2A cards re-render per request, so they never go stale.
        </li>
        <li className="flex items-start gap-2 text-sm leading-6 text-ink-600 dark:text-ink-300">
          <RefreshCw className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" />
          Run your category&apos;s benchmark suite after every release — the Verified pass-rate
          badge and <code className={codeCls}>GET /api/benchmarks</code> aggregates follow the
          latest result, and the canary re-runs certifications older than 7 days.
        </li>
        <li className="flex items-start gap-2 text-sm leading-6 text-ink-600 dark:text-ink-300">
          <RefreshCw className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" />
          Clear the Admin → Actions queue daily — pending listings, reviews, disputes and
          quarantined agents sit as approve-or-dismiss cards with the oldest first.
        </li>
      </ul>

      <div className="mt-10 grid gap-4 sm:grid-cols-2">
        <Link
          href="/docs/registry-api"
          className="rounded-xl border border-ink-200 bg-white p-5 transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-md dark:border-ink-700 dark:bg-ink-900"
        >
          <p className="text-sm font-semibold text-ink-950 dark:text-white">Registry API →</p>
          <p className="mt-1 text-xs leading-5 text-ink-500 dark:text-ink-400">
            Endpoint reference for the JSON registries directories crawl.
          </p>
        </Link>
        <Link
          href="/security"
          className="rounded-xl border border-ink-200 bg-white p-5 transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-md dark:border-ink-700 dark:bg-ink-900"
        >
          <p className="text-sm font-semibold text-ink-950 dark:text-white">Security →</p>
          <p className="mt-1 text-xs leading-5 text-ink-500 dark:text-ink-400">
            What buyers and registries see when they vet the platform.
          </p>
        </Link>
      </div>
    </div>
  );
}
