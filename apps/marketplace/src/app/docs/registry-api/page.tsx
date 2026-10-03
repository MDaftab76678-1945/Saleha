import type { Metadata } from "next";
import Link from "next/link";
import { BookOpen, Terminal } from "lucide-react";

export const metadata: Metadata = {
  title: "Registry API",
  description:
    "Full reference for the Saleha Registry API — endpoints, authentication, parameters, limits and response shapes.",
};

const preCls =
  "mt-3 overflow-x-auto rounded-xl border border-ink-800 bg-ink-950 p-4 font-mono text-xs leading-6 text-ink-100";

const thCls =
  "px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-ink-500 dark:text-ink-400 border-b border-ink-200 dark:border-ink-700";
const tdCls = "px-3 py-2 text-xs text-ink-700 dark:text-ink-300 align-top";
const codeCls = "rounded bg-ink-100 px-1.5 py-0.5 font-mono text-[11px] text-ink-800 dark:bg-ink-800 dark:text-ink-200";

function Method({ method }: { method: "GET" | "POST" }) {
  const cls =
    method === "GET"
      ? "border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300"
      : "border-brand-300 bg-brand-50 text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300";
  return (
    <span className={`inline-block rounded border px-1.5 py-0.5 font-mono text-[10px] font-bold ${cls}`}>
      {method}
    </span>
  );
}

function Endpoint({
  method,
  path,
  auth,
  children,
}: {
  method: "GET" | "POST";
  path: string;
  auth: string;
  children: React.ReactNode;
}) {
  return (
    <div className="mt-6 rounded-2xl border border-ink-200 bg-white p-5 dark:border-ink-700 dark:bg-ink-900">
      <div className="flex flex-wrap items-center gap-2">
        <Method method={method} />
        <code className="font-mono text-sm font-semibold text-ink-950 dark:text-white">{path}</code>
        <span className="ml-auto rounded-full border border-ink-200 px-2 py-0.5 text-[10px] font-medium text-ink-500 dark:border-ink-700 dark:text-ink-400">
          {auth}
        </span>
      </div>
      <div className="mt-3 text-sm leading-7 text-ink-700 dark:text-ink-300">{children}</div>
    </div>
  );
}

function Params({ rows }: { rows: [string, string, string][] }) {
  return (
    <div className="mt-3 overflow-x-auto rounded-lg border border-ink-200 dark:border-ink-700">
      <table className="w-full border-collapse">
        <thead>
          <tr>
            <th className={thCls}>Param</th>
            <th className={thCls}>Type</th>
            <th className={thCls}>Notes</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([name, type, notes]) => (
            <tr key={name}>
              <td className={tdCls}>
                <code className={codeCls}>{name}</code>
              </td>
              <td className={tdCls}>{type}</td>
              <td className={tdCls}>{notes}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function RegistryApiPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6 lg:px-8">
      <div className="max-w-2xl">
        <p className="eyebrow mb-3 text-brand-700 dark:text-brand-300">No. 10 — Registry API</p>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-brand-200 bg-brand-50 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
          <BookOpen className="h-3.5 w-3.5" /> Endpoint reference
        </span>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight text-ink-950 dark:text-white">
          Registry API
        </h1>
        <p className="mt-2 text-sm leading-6 text-ink-500 dark:text-ink-400">
          Base URL <code className={codeCls}>/api</code>. Authenticated routes accept{" "}
          <code className={codeCls}>Authorization: Bearer sk_saleha_…</code>. Success bodies are{" "}
          <code className={codeCls}>{"{ ok: true, data: … }"}</code> unless noted otherwise. New
          here? Start with the <Link href="/docs" className="font-medium text-brand-700 hover:underline dark:text-brand-300">Docs hub</Link>.
        </p>
      </div>

      <div className="mt-8 flex items-center gap-4">
        <span className="eyebrow text-brand-700 dark:text-brand-300">§ 01 — Keyed endpoints</span>
        <span className="eyebrow-rule" />
      </div>

      <Endpoint method="GET" path="/api/v1/agents" auth="API key">
        <p>
          List published agents, newest-trending first (downloads desc). Rate limit:{" "}
          <code className={codeCls}>min(240, key.rateLimit × 4)</code> per minute.
        </p>
        <Params
          rows={[
            ["page", "int", "Default 1, floored at 1"],
            ["limit", "int", "Default 20, clamped 1–50"],
            ["category", "string", "Category slug filter"],
            ["pricing", "enum", "FREE | FIXED | SUBSCRIPTION (invalid values ignored)"],
            ["verified", "string", "\"true\" → verified only"],
          ]}
        />
        <pre className={preCls}>
{`{
  "ok": true,
  "data": {
    "agents": [{ "slug": "ledger-lock", "name": "Ledger Lock", "pricing": "FIXED", … }],
    "pagination": { "page": 1, "limit": 20, "total": 42, "pages": 3 }
  }
}`}
        </pre>
      </Endpoint>

      <Endpoint method="GET" path="/api/v1/agents/{slug}" auth="API key">
        <p>
          Full agent detail — manifest, risk assessment, seller and install command.
          <strong> Metered:</strong> for SUBSCRIPTION agents every read is charged 1% of the list
          price (min ¢1, clamped to your daily cap).
        </p>
        <p className="mt-2">
          Errors: <code className={codeCls}>404 not_found</code> ·{" "}
          <code className={codeCls}>429 rate_limited</code>
        </p>
      </Endpoint>

      <Endpoint method="POST" path="/api/v1/agents/{slug}/invoke" auth="API key + license">
        <p>
          Run an agent. Body <code className={codeCls}>{"{ \"input\": string }"}</code> (required,
          ≤ 1200 chars; an agent whose runner takes code allows more, e.g. 64,000 for{" "}
          <code className={codeCls}>saleha-fix</code>). Paid agents need a completed purchase (or be the seller) — otherwise{" "}
          <code className={codeCls}>403 not_purchased</code>.
        </p>
        <p className="mt-2">
          Optional header <code className={codeCls}>Idempotency-Key</code> (≤ 200 chars): replays
          return the original stream with <code className={codeCls}>idempotency-replayed: true</code>;
          concurrent duplicates get <code className={codeCls}>409 idempotency_conflict</code>.
        </p>
        <p className="mt-2">
          Billing = subscription base (1% of price) + tokens (<code className={codeCls}>ceil(chars ÷ 4)</code>{" "}
          × per-1k rate). Crossing the daily cap →{" "}
          <code className={codeCls}>402 spend_cap_exceeded</code> with{" "}
          <code className={codeCls}>spentTodayCents</code> and{" "}
          <code className={codeCls}>dailySpendCapCents</code>.
        </p>
        <pre className={preCls}>
{`# Response: 200, application/x-ndjson
{"type":"line","line":"Reconciling 128 entries…"}
{"type":"done","runId":"run_01H…","durationMs":1431,"agent":"ledger-lock"}`}
        </pre>
      </Endpoint>

      <Endpoint method="POST" path="/api/v1/agents/{slug}/evals" auth="API key (owner only)">
        <p>
          Run the eval harness for your own agent. Fixed limit <strong>6/min</strong>. Returns
          top-level metrics (no <code className={codeCls}>data</code> wrapper):{" "}
          <code className={codeCls}>{"{ ok, passed, total, passRate, previousRate, regression, results[] }"}</code>.
        </p>
        <p className="mt-2">
          Errors: <code className={codeCls}>403 forbidden</code> (not the owner) ·{" "}
          <code className={codeCls}>422 no_eval_tasks</code>
        </p>
      </Endpoint>

      <Endpoint method="GET" path="/api/v1/search" auth="API key">
        <p>
          Semantic + keyword search. Same pagination/filters as the list endpoint plus{" "}
          <code className={codeCls}>q</code>. Response includes{" "}
          <code className={codeCls}>mode</code>: <code className={codeCls}>semantic+keyword</code> when
          a query is present, otherwise <code className={codeCls}>browse</code>.
        </p>
        <p className="mt-2">
          Add <code className={codeCls}>scope</code> — <code className={codeCls}>marketplace</code>{" "}
          (default), <code className={codeCls}>federated</code> (external PulseMCP/x402 registry
          entries with <code className={codeCls}>trustScore</code> +{" "}
          <code className={codeCls}>similarity</code> in{" "}
          <code className={codeCls}>data.items</code>) or <code className={codeCls}>all</code> (both).
          Federated results need a <code className={codeCls}>q</code>. See{" "}
          <a href="/docs#federated" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
            § 10 Federated search
          </a>
          .
        </p>
      </Endpoint>

      <div className="mt-12 flex items-center gap-4">
        <span className="eyebrow text-brand-700 dark:text-brand-300">§ 02 — Public endpoints</span>
        <span className="eyebrow-rule" />
      </div>

      <Endpoint method="GET" path="/api/agents" auth="Public · IP limited">
        <p>
          Same shape and query params as <code className={codeCls}>/api/v1/search</code> — no key
          required. 60 req/min per IP. Includes marketplace niceties the keyed route skips
          (versions, reviews, demo payload on detail).
        </p>
      </Endpoint>

      <Endpoint method="GET" path="/api/agents/{slug}" auth="Public · IP limited">
        <p>
          Full public detail: description, versions with changelogs, published reviews, risk
          assessment and seller profile. <strong>No usage charge.</strong> 90 req/min per IP.
          404 for unpublished agents.
        </p>
      </Endpoint>

      <Endpoint method="GET" path="/api/categories" auth="Public · IP limited">
        <p>
          All categories with published-agent counts:{" "}
          <code className={codeCls}>{"{ ok, data: [{ slug, name, description, icon, agentCount }] }"}</code>.
          60 req/min per IP.
        </p>
      </Endpoint>

      <Endpoint method="GET" path="/api/benchmarks" auth="Public · IP limited">
        <p>
          Public benchmark suites with certification aggregates:{" "}
          <code className={codeCls}>
            {"{ ok, data: [{ slug, name, categorySlug, caseCount, certified, averagePassRate, top[] }] }"}
          </code>
          . Each agent&apos;s own results are exposed as{" "}
          <code className={codeCls}>certifications[]</code> on{" "}
          <code className={codeCls}>GET /api/agents/{"{slug}"}</code>. 60 req/min per IP, cached
          60s.
        </p>
      </Endpoint>

      <Endpoint method="GET" path="/api/runs/{id}/attest" auth="Public">
        <p>
          Verify a run&apos;s sandbox attestation. Returns{" "}
          <code className={codeCls}>{"{ attested, valid, stored, recomputed, algorithm }"}</code> where
          the algorithm is{" "}
          <code className={codeCls}>HMAC-SHA256(imageDigest|durationMs|output)</code>. Non-sandbox
          runs respond <code className={codeCls}>attested: false</code> with a reason.
        </p>
      </Endpoint>

      <div className="mt-12 flex items-center gap-4">
        <span className="eyebrow text-brand-700 dark:text-brand-300">§ 03 — Conventions</span>
        <span className="eyebrow-rule" />
      </div>

      <div className="mt-4 space-y-3 text-sm leading-7 text-ink-700 dark:text-ink-300">
        <p>
          <strong className="text-ink-950 dark:text-white">Errors.</strong> Keyed routes use{" "}
          <code className={codeCls}>{"{ ok:false, error, message }"}</code>. Auth failures return{" "}
          <code className={codeCls}>401</code> with <code className={codeCls}>WWW-Authenticate: Bearer</code>.
          Compose errors are bare <code className={codeCls}>{"{ error }"}</code> objects.
        </p>
        <p>
          <strong className="text-ink-950 dark:text-white">Rate limit headers.</strong> Only{" "}
          <code className={codeCls}>429</code> responses from keyed limits carry{" "}
          <code className={codeCls}>x-ratelimit-limit</code>,{" "}
          <code className={codeCls}>x-ratelimit-remaining</code> and{" "}
          <code className={codeCls}>retry-after</code>.
        </p>
        <p>
          <strong className="text-ink-950 dark:text-white">Streaming.</strong> Invoke and compose
          streams always return HTTP 200; inspect the final NDJSON object for{" "}
          <code className={codeCls}>type: done | error</code>.
        </p>
        <p>
          <strong className="text-ink-950 dark:text-white">Compose pipeline.</strong>{" "}
          <code className={codeCls}>POST /api/compose/run</code> (session-cookie auth) accepts 2–5
          agent slugs, a ≤ 1200-char seed and optional per-agent instructions — detailed in the{" "}
          <Link href="/docs" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
            Docs hub
          </Link>{" "}
          streaming section.
        </p>
      </div>

      <div className="mt-12 rounded-2xl border border-ink-200 bg-white p-6 dark:border-ink-700 dark:bg-ink-900">
        <p className="flex items-center gap-2 text-sm font-semibold text-ink-950 dark:text-white">
          <Terminal className="h-4 w-4 text-brand-600" /> Quick test
        </p>
        <pre className={preCls}>
{`curl -H "Authorization: Bearer sk_saleha_..." \\
  "https://saleha.dev/api/v1/search?q=invoice%20parsing&limit=3"`}
        </pre>
        <p className="mt-3 text-xs text-ink-500 dark:text-ink-400">
          Keys are minted from{" "}
          <Link href="/dashboard/api-keys" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
            Dashboard → API keys
          </Link>
          . Security model: <Link href="/security" className="font-medium text-brand-700 hover:underline dark:text-brand-300">Security at Saleha</Link>.
        </p>
      </div>
    </div>
  );
}
