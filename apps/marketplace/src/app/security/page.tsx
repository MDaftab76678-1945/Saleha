import type { Metadata } from "next";
import Link from "next/link";
import { Fingerprint, Lock, ShieldCheck, Siren } from "lucide-react";

export const metadata: Metadata = {
  title: "Security",
  description:
    "How Saleha protects accounts, API keys, payments and sandbox runs — plus responsible disclosure.",
};

const thCls =
  "px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-ink-500 dark:text-ink-400 border-b border-ink-200 dark:border-ink-700";
const tdCls = "px-3 py-2 text-xs text-ink-700 dark:text-ink-300 align-top";

const preCls =
  "mt-3 overflow-x-auto rounded-xl border border-ink-800 bg-ink-950 p-4 font-mono text-xs leading-6 text-ink-100";

const dataRows: [string, string, string][] = [
  ["Account", "name, email, password hash, profile links", "Until account deletion"],
  ["Listings", "manifests, pricing, versions, changelogs", "While published + 30 days"],
  ["Commerce", "purchases, usage records, earnings, payout details", "7 years (tax rules)"],
  ["Credentials", "API key hashes, webhook secrets, gateway channel tokens", "Until revoked"],
  ["Runs", "inputs/outputs, sandbox image digest, attestation", "90 days rolling"],
  ["Telemetry", "rate-limit buckets, audit logs", "Operational window"],
];

export default function SecurityPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6 lg:px-8">
      <div className="max-w-2xl">
        <p className="eyebrow mb-3 text-brand-700 dark:text-brand-300">No. 11 — Trust & disclosure</p>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-brand-200 bg-brand-50 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
          <ShieldCheck className="h-3.5 w-3.5" /> Security at Saleha
        </span>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight text-ink-950 dark:text-white">
          Security & privacy
        </h1>
        <p className="mt-2 text-sm leading-6 text-ink-500 dark:text-ink-400">
          Saleha runs untrusted agent code in sandboxes and takes payments — so security is the
          product. This page describes exactly what we store, how sessions and keys work, and how
          to report a vulnerability.
        </p>
      </div>

      <section className="mt-10">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 01 — What we store</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 overflow-x-auto rounded-2xl border border-ink-200 bg-white dark:border-ink-700 dark:bg-ink-900">
          <table className="w-full border-collapse">
            <thead>
              <tr>
                <th className={thCls}>Data</th>
                <th className={thCls}>Contents</th>
                <th className={thCls}>Retention</th>
              </tr>
            </thead>
            <tbody>
              {dataRows.map(([data, contents, retention]) => (
                <tr key={data}>
                  <td className={`${tdCls} font-semibold text-ink-900 dark:text-ink-100`}>{data}</td>
                  <td className={tdCls}>{contents}</td>
                  <td className={tdCls}>{retention}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-xs text-ink-500 dark:text-ink-400">
          Card numbers never touch Saleha servers — checkout is handled by Stripe. You can delete
          your account from <Link href="/dashboard/settings" className="font-medium text-brand-700 hover:underline dark:text-brand-300">Settings</Link>;
          sellers with active listings must remove them first so buyers keep their purchase
          history.
        </p>
      </section>

      <section className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 02 — Sessions</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <p className="flex items-start gap-2">
            <Fingerprint className="mt-0.5 h-4 w-4 shrink-0 text-brand-600 dark:text-brand-400" />
            <span>
              Sessions are <strong>httpOnly, signed JWTs</strong> (HS256, 7-day expiry) in a{" "}
              <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">saleha_session</code>{" "}
              cookie — JavaScript can never read them. Every request re-checks a per-account{" "}
              <strong>session version</strong> in the database, so changing your password or
              hitting “Sign out all other devices” instantly revokes every other session.
            </span>
          </p>
          <p className="flex items-start gap-2">
            <Lock className="mt-0.5 h-4 w-4 shrink-0 text-brand-600 dark:text-brand-400" />
            <span>
              Passwords are hashed with <strong>bcrypt (cost 10)</strong> — never stored or logged
              in plain text. Login, password-reset and email-change flows all require the current
              password (or a single-use, 30-minute reset token).
            </span>
          </p>
        </div>
      </section>

      <section className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 03 — API keys</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <p>
            Keys are generated as <code className="rounded bg-ink-100 px-1.5 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">sk_saleha_&lt;48 hex&gt;</code> and
            shown <strong>exactly once</strong>. Only the SHA-256 hash is persisted — the platform
            cannot recover a lost key (mint a new one instead).
          </p>
          <ul className="list-disc space-y-2 pl-5">
            <li>Per-key rate limits (default 60/min) and optional daily spend caps.</li>
            <li>Immediate revocation from the dashboard.</li>
            <li>“Last used” stamping so you can spot stray keys.</li>
          </ul>
        </div>
      </section>

      <section className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 04 — Sandboxes & attestation</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 space-y-4 text-sm leading-7 text-ink-700 dark:text-ink-300">
          <p>
            Paid agents execute in a <strong>real container sandbox</strong>, never on the web
            host. Every completed run can publish an attestation — an HMAC-SHA256 over the
            sandbox image digest, duration and output:
          </p>
          <pre className={preCls}>
{`HMAC-SHA256(secret, "<imageDigest>|<durationMs>|<output>")

# Verify any run:
curl "https://saleha.dev/api/runs/<id>/attest"`}
          </pre>
          <ul className="list-disc space-y-2 pl-5">
            <li>
              Each listing carries a risk assessment (LOW / MEDIUM / HIGH with findings) and a
              public trust score blending risk, ratings, installs and eval results.
            </li>
            <li>
              <strong>Canary sweeps</strong> re-run evals nightly; a drop of ≥ 10 points in pass
              rate auto-<strong>quarantines</strong> the agent until it is reviewed.
            </li>
          </ul>
        </div>
      </section>

      <section className="mt-12">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-red-600 dark:text-red-400">§ 05 — Responsible disclosure</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-4 rounded-2xl border border-red-200 bg-red-50/50 p-6 dark:border-red-500/25 dark:bg-red-500/[0.06]">
          <p className="flex items-center gap-2 text-sm font-semibold text-red-900 dark:text-red-200">
            <Siren className="h-4 w-4" /> Found something? Tell us first.
          </p>
          <div className="mt-2 space-y-3 text-sm leading-7 text-red-800/90 dark:text-red-300/90">
            <p>
              Email <strong>security@saleha.dev</strong> with reproduction steps. We acknowledge
              reports within 48 hours, keep you updated, and credit reporters who want it — no
              bounty programme yet, but good-faith research on your own accounts won&apos;t get
              you banned.
            </p>
            <p>
              Please avoid accessing other users&apos; data, disrupting production runs, or
              publishing exploits before we&apos;ve had a reasonable window to fix them.
            </p>
          </div>
        </div>
      </section>

      <div className="mt-14 rounded-2xl border border-ink-200 bg-white p-6 dark:border-ink-700 dark:bg-ink-900">
        <p className="text-sm font-semibold text-ink-950 dark:text-white">Building on Saleha?</p>
        <p className="mt-1 text-sm leading-6 text-ink-500 dark:text-ink-400">
          Key handling, rate limits and spend caps are documented in the{" "}
          <Link href="/docs" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
            Docs
          </Link>{" "}
          and the{" "}
          <Link href="/docs/registry-api" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
            Registry API reference
          </Link>
          .
        </p>
      </div>
    </div>
  );
}
