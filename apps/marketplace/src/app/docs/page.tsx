import type { Metadata } from "next";
import Link from "next/link";
import { Award, BookOpen, Bot, Coins, Code2, Globe, KeyRound, Plug, Radio, Scale, Send, ShieldCheck, Terminal, Webhook } from "lucide-react";

export const metadata: Metadata = {
  title: "Docs",
  description:
    "Saleha developer documentation — quickstart, authentication, registry API, streaming, x402 payments, embed widgets, webhooks and rate limits.",
};

const sections = [
  {
    id: "quickstart",
    title: "Quickstart",
    icon: Terminal,
    body: "From zero to your first API call in three steps.",
  },
  {
    id: "authentication",
    title: "Authentication",
    icon: KeyRound,
    body: "Bearer sk_ keys, hashing, revocation and spend caps.",
  },
  {
    href: "/docs/registry-api",
    title: "Registry API",
    icon: BookOpen,
    body: "Full endpoint reference with parameters and examples.",
  },
  {
    href: "/docs/registry-runbook",
    title: "Registry runbook",
    icon: Send,
    body: "Discovery files and the checklist for submitting to registries.",
  },
  {
    id: "streaming",
    title: "Streaming & runs",
    icon: Radio,
    body: "NDJSON streams from invoke and compose runs.",
  },
  {
    id: "webhooks",
    title: "Webhooks",
    icon: Webhook,
    body: "run.completed events, secrets and retry behaviour.",
  },
  {
    id: "limits",
    title: "Rate limits",
    icon: ShieldCheck,
    body: "Per-key windows, 429 semantics and headers.",
  },
  {
    id: "x402",
    title: "Pay-per-invoke (x402)",
    icon: Coins,
    body: "402 challenges, USDC on Base Sepolia, zero-signup M2M calls.",
  },
  {
    id: "widgets",
    title: "Embed widgets",
    icon: Code2,
    body: "Buy/install buttons you can paste on any site.",
  },
  {
    id: "mcp",
    title: "MCP endpoint",
    icon: Plug,
    body: "Every published agent as a Streamable HTTP MCP server.",
  },
  {
    id: "a2a",
    title: "A2A agent cards",
    icon: Bot,
    body: "Auto-generated /.well-known cards with a JSON-RPC endpoint.",
  },
  {
    id: "federated",
    title: "Federated search",
    icon: Globe,
    body: "One query across Saleha, PulseMCP and the x402 registry.",
  },
  {
    id: "benchmarks",
    title: "Benchmarks",
    icon: Award,
    body: "Public suites per category and the Verified pass-rate badge.",
  },
  {
    id: "rubrics",
    title: "Vertical judge rubrics",
    icon: Scale,
    body: "Industry criteria for legal, healthcare, insurance and ecommerce grading.",
  },
];

const preCls =
  "mt-4 overflow-x-auto rounded-xl border border-ink-800 bg-ink-950 p-4 font-mono text-xs leading-6 text-ink-100";

export default function DocsPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6 lg:px-8">
      <div className="max-w-2xl">
        <p className="eyebrow mb-3 text-brand-700 dark:text-brand-300">No. 09 — Documentation</p>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-brand-200 bg-brand-50 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
          <Terminal className="h-3.5 w-3.5" /> Developer docs
        </span>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight text-ink-950 dark:text-white">
          Docs
        </h1>
        <p className="mt-2 text-sm leading-6 text-ink-500 dark:text-ink-400">
          Everything you need to call Saleha programmatically — buy an agent, mint an API key,
          and stream its output from your own code. The full endpoint reference lives in the{" "}
          <Link href="/docs/registry-api" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
            Registry API
          </Link>{" "}
          chapter.
        </p>
      </div>

      <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {sections.map((section) => {
          const inner = (
            <>
              <section.icon className="h-4 w-4 text-brand-600 dark:text-brand-400" />
              <span className="mt-2 block text-sm font-semibold text-ink-950 dark:text-white">
                {section.title}
              </span>
              <span className="mt-1 block text-xs leading-5 text-ink-500 dark:text-ink-400">
                {section.body}
              </span>
            </>
          );
          return section.href ? (
            <Link
              key={section.title}
              href={section.href}
              className="rounded-xl border border-ink-200 bg-white p-4 transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-md dark:border-ink-700 dark:bg-ink-900"
            >
              {inner}
            </Link>
          ) : (
            <a
              key={section.title}
              href={`#${section.id}`}
              className="rounded-xl border border-ink-200 bg-white p-4 transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-md dark:border-ink-700 dark:bg-ink-900"
            >
              {inner}
            </a>
          );
        })}
      </div>

      <section id="quickstart" className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 01 — Quickstart</span>
          <span className="eyebrow-rule" />
        </div>
        <ol className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <li>
            <strong className="text-ink-950 dark:text-white">1 — Create an account.</strong> A
            buyer account is enough to call the public endpoints; paid agents need a license
            purchase (or a free-tier agent).
          </li>
          <li>
            <strong className="text-ink-950 dark:text-white">2 — Mint an API key.</strong> Open{" "}
            <Link href="/dashboard/api-keys" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
              Dashboard → API keys
            </Link>{" "}
            and create a key. Keys look like <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">sk_saleha_…</code>{" "}
            and are shown exactly once — store them securely.
          </li>
          <li>
            <strong className="text-ink-950 dark:text-white">3 — Make your first call.</strong>
          </li>
        </ol>
        <pre className={preCls}>
{`curl -H "Authorization: Bearer sk_saleha_..." \\
  "https://saleha.dev/api/v1/agents?limit=5"`}
        </pre>
      </section>

      <section id="authentication" className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 02 — Authentication</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <p>
            All <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">/api/v1/*</code>{" "}
            endpoints require a Bearer token:
          </p>
          <pre className={preCls}>
{`Authorization: Bearer sk_saleha_<48 hex chars>`}
          </pre>
          <ul className="list-disc space-y-2 pl-5">
            <li>
              Keys are stored as SHA-256 hashes — even Saleha cannot recover the secret from the
              database.
            </li>
            <li>
              Each key carries its own rate limit (default <strong>60 req/min</strong>, adjustable
              up to 10 000) and an optional daily spend cap in cents.
            </li>
            <li>
              Losing a key? Revoke it from the dashboard — revocation is immediate.
            </li>
            <li>
              Marketplace browsing endpoints (<code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">/api/agents</code>,{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">/api/categories</code>)
              are public and rate-limited per IP.
            </li>
          </ul>
        </div>
      </section>

      <section id="streaming" className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 03 — Streaming & runs</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <p>
            Agent execution is streamed as <strong>NDJSON</strong> (one JSON object per line,
            <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200"> application/x-ndjson</code>).
            HTTP status is always <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">200</code> —
            failures arrive in-band as{" "}
            <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">{"{\"type\":\"error\"}"}</code>.
          </p>
          <pre className={preCls}>
{`{"type":"line","line":"Analysing ledger…"}
{"type":"done","runId":"run_...","durationMs":842,"agent":"ledger-lock"}`}
          </pre>
          <ul className="list-disc space-y-2 pl-5">
            <li>
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">
                {"POST /api/v1/agents/{slug}/invoke"}
              </code>{" "}
              —
              single agent; accepts an optional <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">Idempotency-Key</code> header.
            </li>
            <li>
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">POST /api/compose/run</code>{" "}
              — 2–5 agents as a pipeline (sequential or parallel fan-in); session-cookie auth.
              Pass an optional <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">budgetCents</code>{" "}
              to open a spend tab: each step settles against it and the stream reports{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">{"{\"type\":\"spend\"}"}</code>{" "}
              events until the budget is exhausted.
            </li>
            <li>
              Metered usage posts a <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">run.completed</code>{" "}
              webhook and writes a usage record you can audit from the dashboard.
            </li>
          </ul>
        </div>
      </section>

      <section id="webhooks" className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 04 — Webhooks</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <p>
            Register endpoints under{" "}
            <Link href="/dashboard/webhooks" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
              Dashboard → Webhooks
            </Link>
            . Each endpoint gets a signing secret; verify the signature before trusting a payload.
            The current event is <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">run.completed</code>,
            delivered with automatic retries and an attempt log.
          </p>
        </div>
      </section>

      <section id="limits" className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 05 — Rate limits</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <p>
            Limits run on a sliding 60-second window per API key (per IP for public endpoints).
            When you are throttled you get{" "}
            <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">429 rate_limited</code> with:
          </p>
          <pre className={preCls}>
{`x-ratelimit-limit: 60
x-ratelimit-remaining: 0
retry-after: 14`}
          </pre>
          <p>
            Exceeding a key&apos;s daily spend cap returns{" "}
            <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">402 spend_cap_exceeded</code> —
            raise the cap from the API keys page. Full parameter tables and per-endpoint limits
            are in the{" "}
            <Link href="/docs/registry-api" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
              Registry API reference
            </Link>
            .
          </p>
        </div>
      </section>

      <section id="x402" className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 06 — Pay-per-invoke (x402)</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <p>
            Saleha speaks the{" "}
            <a
              href="https://x402.org"
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-brand-700 hover:underline dark:text-brand-300"
            >
              x402
            </a>{" "}
            machine-to-machine payment protocol: call a paid agent with no account and no API
            key, get{" "}
            <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">402 Payment Required</code>{" "}
            with a base64{" "}
            <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">
              PAYMENT-REQUIRED
            </code>{" "}
            header, pay the exact amount in USDC, and retry.
          </p>
          <pre className={preCls}>
{`# 1 — probe (no credentials)
curl -i -X POST https://saleha.dev/api/v1/agents/ledger-lock/invoke \\
  -H "content-type: application/json" \\
  -d '{"input":"check today's balance"}'
# HTTP/1.1 402 Payment Required
# PAYMENT-REQUIRED: eyJ4MjIiOjIsImFjY2VwdHMiOlt7InNjaGVtZSI6ImV4YWN0IiwibmV0d29yayI6ImVpcDE1NTo4NDUzMiIsImFtb3VudCI6IjUwMDAwMCIsImFzc2V0IjoiMHgwMzZDQkQ1Mzg0MmM1NDI2NjM0ZTc5Mjk1NDFlQzIzMThmM0RDRjdFIn1dfQ==

# 2 — retry with a payment attached (x402 client SDKs do this for you)
curl -i -X POST https://saleha.dev/api/v1/agents/ledger-lock/invoke \\
  -H "content-type: application/json" \\
  -H "PAYMENT-SIGNATURE: eyJ4MjIiOjIsInNjaGVtZSI6ImV4YWN0Iiwi..." \\
  -d '{"input":"check today's balance"}'
# HTTP/1.1 200 OK
# PAYMENT-RESPONSE: eyJzdWNjZXNzIjp0cnVlLCJ0cmFuc2FjdGlvbiI6IjB4Li4ufQ==
# ... NDJSON stream follows`}
          </pre>
          <ul className="list-disc space-y-2 pl-5">
            <li>
              Sellers set the <strong>per-invoke price</strong> on their listing; the amount is
              quoted in USDC atomic units on Base Sepolia (<code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">eip155:84532</code>).
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">/agents.json</code>{" "}
              publishes <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">payments.payTo</code> and{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">payments.network</code>.
            </li>
            <li>
              Every payment nonce is single-use; replays get{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">402 nonce_already_used</code>.
              Settled payments are stored as x402 payment records and metered usage — they show up
              in the seller&apos;s earnings like any other sale.
            </li>
            <li>
              Set <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">X402_FACILITATOR_URL</code> to settle through a real facilitator on
              Base Sepolia; without it, dev/test mode accepts HMAC-signed mock payments (no funds
              move).
            </li>
          </ul>
        </div>
      </section>

      <section id="widgets" className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 07 — Embed widgets</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <p>
            Paste two lines on any site — blog, docs, landing page — and the script renders a
            Saleha button wherever you place the marker element:
          </p>
          <pre className={preCls}>
{`<script async src="https://saleha.dev/embed/ledger-lock/button.js"></script>
<div data-saleha-button></div>`}
          </pre>
          <ul className="list-disc space-y-2 pl-5">
            <li>
              The button links buyers straight to the listing (details, demos, checkout — no
              sign-up wall on your page) and matches your host page&apos;s system fonts.
            </li>
            <li>
              A schema.org{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">
                SoftwareApplication
              </code>{" "}
              JSON-LD block (name, URL, offers) is injected automatically so search engines and
              LLM crawlers reading your page see the agent&apos;s offer.
            </li>
            <li>
              Several markers per page are fine; pass{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">
                {`data-saleha-button="slug"`}
              </code>{" "}
              to render a specific agent when one script serves many.
            </li>
          </ul>
        </div>
      </section>

      <section id="mcp" className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 08 — MCP endpoint</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <p>
            Every published agent doubles as an MCP (Model Context Protocol) server over
            Streamable HTTP. Point any MCP client at{" "}
            <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">
              POST /api/mcp/{"{slug}"}
            </code>{" "}
            and the agent appears as a single tool, <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">run_agent</code>.
          </p>
          <pre className={preCls}>
{`# initialize a session
curl -X POST https://saleha.dev/api/mcp/ledger-lock \\
  -H "content-type: application/json" \\
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize",
       "params":{"protocolVersion":"2025-06-18"}}'

# run the agent
curl -X POST https://saleha.dev/api/mcp/ledger-lock \\
  -H "content-type: application/json" \\
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call",
       "params":{"name":"run_agent","arguments":{"input":"reconcile yesterday"}}}'`}
          </pre>
          <ul className="list-disc space-y-2 pl-5">
            <li>
              Methods: <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">initialize</code>,{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">ping</code>,{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">tools/list</code>{" "}
              and{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">tools/call</code>.
              Notifications answer <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">202</code>;
              unknown methods answer <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">-32601</code>,
              bad arguments <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">-32602</code>.
            </li>
            <li>
              Free agents run anonymously behind a 60 req/min IP bucket. Paid agents require{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">Bearer sk_…</code>{" "}
              (<code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">401</code>)
              plus a license purchase (<code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">403 not_purchased</code>);
              x402 applies to REST invoke only.
            </li>
            <li>
              Results come back as{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">
                {"{ content: [{ type: 'text' }], isError }"}
              </code>{" "}
              — a failed run reports <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">isError: true</code>{" "}
              instead of dropping the connection. Keyed calls are metered like invoke.
            </li>
          </ul>
        </div>
      </section>

      <section id="a2a" className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 09 — A2A agent cards</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <p>
            Every published agent publishes an Agent2Agent card on two well-known paths (v0.x and
            v1.0 consumers pick either):
          </p>
          <pre className={preCls}>
{`GET /agents/ledger-lock/.well-known/agent.json       # application/a2a+json
GET /agents/ledger-lock/.well-known/agent-card.json  # v1.0 alias`}
          </pre>
          <pre className={preCls}>
{`{
  "name": "Ledger Lock",
  "version": "1.4.0",
  "url": "https://saleha.dev/api/a2a/ledger-lock",
  "capabilities": { "streaming": false, "pushNotifications": false },
  "skills": [{ "id": "ledger-lock", "inputModes": ["text"], ... }],
  "authentication": { "schemes": ["Bearer"] },
  "x-saleha": { "mcpEndpoint": "…/api/mcp/ledger-lock",
                "invokeUrl": "…/api/v1/agents/ledger-lock/invoke",
                "trustScore": 74 }
}`}
          </pre>
          <ul className="list-disc space-y-2 pl-5">
            <li>
              The card&apos;s <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">url</code>{" "}
              points at{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">POST /api/a2a/{"{slug}"}</code>,
              a minimal JSON-RPC 2.0 endpoint: <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">message/send</code>{" "}
              runs the agent and returns a completed Task with a text artifact;{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">ping</code>{" "}
              answers <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">{"{}"}</code>.
            </li>
            <li>
              Cards advertise <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">authentication</code>{" "}
              only for paid agents; free agents are callable anonymously (60 req/min per IP), paid
              ones need <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">Bearer</code>{" "}
              plus a license.
            </li>
            <li>
              Cards re-render on every request, so pricing, trust score and endpoints stay current —
              paste the card URL into any A2A registry.
            </li>
          </ul>
        </div>
      </section>

      <section id="federated" className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 10 — Federated search</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <p>
            Saleha ingests external registry entries — PulseMCP servers, x402 Bazaar resources and
            admin imports — into its own pgvector index, so one query searches everywhere.
          </p>
          <pre className={preCls}>
{`curl -H "Authorization: Bearer sk_saleha_..." \\
  "https://saleha.dev/api/v1/search?q=expense%20audit&scope=federated"

# → { ok, data: { items: [{ name, source, trustScore, similarity, score }],
#                 scope: "federated", ... } }`}
          </pre>
          <ul className="list-disc space-y-2 pl-5">
            <li>
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">scope=marketplace</code>{" "}
              (default) keeps the original response byte-for-byte;{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">scope=federated</code>{" "}
              searches only external entries;{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">scope=all</code>{" "}
              returns both. Federated items require <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">q</code>.
            </li>
            <li>
              Ranking blends cosine similarity with Saleha&apos;s trust score (0.75 semantic / 0.25
              trust); entries without embeddings fall back to keyword matching, and every item
              carries a <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">trustScore</code>{" "}
              in the 0–100 range.
            </li>
            <li>
              On <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">/browse</code>,
              add <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">scope=all</code>{" "}
              to the URL to show a “Registry results” section beside the marketplace grid.
            </li>
            <li>
              Feeds refresh from Admin → Registries (env:{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">PULSEMCP_API_KEY</code>,{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">X402_REGISTRY_URL</code>)
              or by pasting a JSON import — no key means that feed stays disabled, never broken.
            </li>
          </ul>
        </div>
      </section>

      <section id="benchmarks" className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 11 — Benchmarks &amp; certification</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <p>
            Every category ships a public baseline suite — three cases graded by the same harness
            that runs per-agent eval tasks. A passing run mints the{" "}
            <strong>Verified pass-rate</strong> badge.
          </p>
          <pre className={preCls}>
{`GET /api/benchmarks          # public, no key, 60 req/min
GET /benchmarks              # human page, one section per category

# → { ok, data: [{ slug: "data-analysis-baseline", caseCount: 3,
#                  certified: 12, averagePassRate: 0.93,
#                  top: [{ slug, name, passRate }] }]}`}
          </pre>
          <ul className="list-disc space-y-2 pl-5">
            <li>
              Sellers run a suite from the eval harness (Dashboard → agent → Eval tasks →{" "}
              <em>Benchmark certification</em>). Results upsert one row per agent+suite, so the
              badge always reflects the latest run.
            </li>
            <li>
              The badge appears in the listing header, on every agent card and inside{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">GET /api/agents/{"{slug}"}</code>{" "}
              as a <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">certifications[]</code>{" "}
              array with suite, pass rate, trigger and run time.
            </li>
            <li>
              The nightly canary (<code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">/api/cron/canary</code>)
              refreshes certifications older than 7 days and reports a{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">certified</code>{" "}
              count alongside the sweep.
            </li>
            <li>
              Benchmark cases are pattern or judge tasks; judge cases go through the same
              LLM/heuristic judge described in § 12, so suites stay honest as runners change.
            </li>
            <li>
              Listings show case-by-case results under each certification — buyers see exactly
              which checks passed and which judge graded them, not just the headline rate.
            </li>
          </ul>
        </div>
      </section>

      <section id="rubrics" className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 12 — Vertical judge rubrics</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <p>
            Judge tasks can be scoped to a vertical so grading reflects industry rules instead of
            generic quality. Pick the vertical next to the kind selector when adding a task.
          </p>
          <pre className={preCls}>
{`general     · baseline completeness, clarity and safety
legal       · clause precision, jurisdiction flags, counsel deferral
healthcare  · no diagnosis claims, triage framing, PHI caution
insurance   · coverage vs exclusion, claim steps, disclaimer line
ecommerce   · SKU/price fidelity, returns policy, honest upsells`}
          </pre>
          <ul className="list-disc space-y-2 pl-5">
            <li>
              With <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">OPENAI_API_KEY</code>{" "}
              set, the vertical&apos;s criteria are appended to the judge prompt next to the
              rubric — the model still answers PASS/FAIL.
            </li>
            <li>
              Without a key the deterministic heuristic grades the output against the rubric words
              plus the vertical&apos;s keyword set (e.g. legal expects{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">clause</code>,{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">counsel</code>,{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">jurisdiction</code>).
            </li>
            <li>
              Tasks show their vertical as a chip in the harness;{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">general</code>{" "}
              keeps historical behaviour byte-for-byte — no extra criteria are injected.
            </li>
            <li>
              The Rubric playground (Dashboard → agent → Eval tasks) grades a pasted output
              against any rubric and vertical with the deterministic judge, showing the score,
              per-criterion hits and a confidence margin — try the contract before wiring it
              into a task. Low confidence means route to a human, not auto-approve.
            </li>
          </ul>
        </div>
      </section>

      <div className="mt-14 rounded-2xl border border-ink-200 bg-white p-6 dark:border-ink-700 dark:bg-ink-900">
        <p className="text-sm font-semibold text-ink-950 dark:text-white">Also worth reading</p>
        <p className="mt-1 text-sm leading-6 text-ink-500 dark:text-ink-400">
          How sessions, API keys and sandbox runs are protected — see{" "}
          <Link href="/security" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
            Security at Saleha
          </Link>
          .
        </p>
      </div>
    </div>
  );
}
