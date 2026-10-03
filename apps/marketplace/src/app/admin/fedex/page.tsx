import type { Metadata } from "next";
import { Database, RefreshCw, Trash2, UploadCloud } from "lucide-react";
import { prisma } from "@/lib/db";
import { trustLabel } from "@/lib/trust";
import { deleteRegistryItemAction, importRegistryItemsAction, refreshRegistryFeedsAction } from "./actions";

export const metadata: Metadata = { title: "Federated registries" };

export default async function AdminFedexPage(props: PageProps<"/admin/fedex">) {
  const searchParams = await props.searchParams;

  const [total, bySource, items] = await Promise.all([
    prisma.registryItem.count(),
    prisma.registryItem.groupBy({ by: ["source"], _count: { _all: true } }),
    prisma.registryItem.findMany({
      orderBy: { updatedAt: "desc" },
      take: 50,
      select: {
        id: true,
        source: true,
        externalId: true,
        name: true,
        description: true,
        url: true,
        tags: true,
        trustScore: true,
        updatedAt: true,
      },
    }),
  ]);

  const counts = Object.fromEntries(bySource.map((row) => [row.source, row._count._all]));

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">
        Federated registries
      </h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        External entries from the PulseMCP and x402 feeds, plus manual imports — embedded and
        searchable through <code className="rounded bg-ink-100 px-1 py-0.5 font-mono text-xs text-ink-800 dark:bg-ink-800 dark:text-ink-200">/api/v1/search?scope=federated</code>.
      </p>

      {searchParams.synced === "0" && typeof searchParams.error === "string" && (
        <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          Feeds synced nothing new — {searchParams.error}
        </div>
      )}
      {typeof searchParams.synced === "string" && searchParams.synced !== "0" && (
        <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          Feeds synced — {searchParams.synced} item{searchParams.synced === "1" ? "" : "s"} upserted.
        </div>
      )}
      {typeof searchParams.imported === "string" && (
        <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          Imported {searchParams.imported} item{searchParams.imported === "1" ? "" : "s"}
          {typeof searchParams.skipped === "string" && searchParams.skipped !== "0"
            ? `, skipped ${searchParams.skipped}.`
            : "."}
        </div>
      )}
      {typeof searchParams.error === "string" && searchParams.synced === undefined && (
        <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          Import failed: {searchParams.error}
        </div>
      )}
      {searchParams.deleted === "1" && (
        <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          Registry entry deleted.
        </div>
      )}

      <div className="mt-6 flex flex-wrap items-center gap-3">
        <span className="inline-flex items-center gap-1.5 rounded-full border border-brand-200 bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
          <Database className="h-3.5 w-3.5" /> {total} total
        </span>
        <span className="text-xs text-ink-500 dark:text-ink-400">
          pulsemcp {counts.pulsemcp ?? 0} · x402 {counts.x402 ?? 0} · import {counts.import ?? 0}
        </span>
        <form action={refreshRegistryFeedsAction}>
          <button
            type="submit"
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-brand-700"
          >
            <RefreshCw className="h-4 w-4" /> Refresh feeds
          </button>
        </form>
      </div>

      <form
        action={importRegistryItemsAction}
        className="mt-6 rounded-xl border border-ink-200 bg-white p-5 dark:border-ink-700 dark:bg-ink-900"
      >
        <label
          htmlFor="registry-import-source"
          className="text-sm font-semibold text-ink-950 dark:text-white"
        >
          Import items (JSON)
        </label>
        <p className="mt-1 text-xs leading-5 text-ink-500 dark:text-ink-400">
          Paste an array (or <code className="font-mono">{"{ \"items\": [...] }"}</code>) of{" "}
          <code className="font-mono">{"{ externalId, name, description?, url?, tags? }"}</code> —
          upserted by (source, externalId) and embedded automatically.
        </p>
        <div className="mt-3 flex flex-wrap gap-3">
          <select
            id="registry-import-source"
            name="source"
            defaultValue="import"
            className="rounded-lg border border-ink-300 bg-white px-3 py-2 text-sm text-ink-800 dark:border-ink-600 dark:bg-ink-800 dark:text-ink-100"
          >
            <option value="import">import</option>
            <option value="pulsemcp">pulsemcp</option>
            <option value="x402">x402</option>
          </select>
          <button
            type="submit"
            className="inline-flex items-center gap-2 rounded-lg border border-ink-300 px-3.5 py-2 text-sm font-semibold text-ink-700 hover:bg-ink-50 dark:border-ink-600 dark:text-ink-200 dark:hover:bg-ink-800"
          >
            <UploadCloud className="h-4 w-4" /> Import items
          </button>
        </div>
        <textarea
          name="items"
          rows={6}
          required
          placeholder='[{"externalId":"acme-expense-auditor","name":"Expense Auditor Pro","description":"Audits expense reports for fraud signals","url":"https://example.com","tags":["finance"]}]'
          className="mt-3 w-full rounded-lg border border-ink-300 bg-white px-3 py-2 font-mono text-xs text-ink-800 dark:border-ink-600 dark:bg-ink-800 dark:text-ink-100"
        />
      </form>

      <h2 className="mt-8 text-sm font-semibold text-ink-950 dark:text-white">
        Recent entries
      </h2>
      {items.length === 0 ? (
        <div className="mt-4 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-6 py-12 text-center">
          <p className="text-sm text-ink-500 dark:text-ink-400">
            No registry entries yet — refresh the feeds or import a JSON list above.
          </p>
        </div>
      ) : (
        <ul className="mt-4 space-y-3">
          {items.map((item) => {
            const trust = trustLabel(item.trustScore);
            return (
              <li
                key={item.id}
                className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-ink-200 bg-white p-4 dark:border-ink-700 dark:bg-ink-900"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-ink-950 dark:text-white">{item.name}</span>
                    <span className="rounded-full border border-ink-200 bg-ink-50 px-2 py-0.5 text-[11px] font-medium text-ink-600 dark:border-ink-600 dark:bg-ink-800 dark:text-ink-300">
                      {item.source}
                    </span>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${trust.classes}`}
                    >
                      {trust.label} {item.trustScore}
                    </span>
                  </div>
                  {item.description && (
                    <p className="mt-1 line-clamp-2 text-sm leading-6 text-ink-500 dark:text-ink-400">
                      {item.description}
                    </p>
                  )}
                  <p className="mt-1 font-mono text-[11px] text-ink-400">
                    {item.externalId}
                    {item.url ? ` · ${item.url}` : ""}
                  </p>
                </div>
                <form action={deleteRegistryItemAction}>
                  <input type="hidden" name="id" value={item.id} />
                  <button
                    type="submit"
                    aria-label={`Delete ${item.name}`}
                    className="rounded-lg border border-ink-300 p-2 text-ink-500 hover:bg-red-50 hover:text-red-600 dark:border-ink-600 dark:text-ink-400 dark:hover:bg-red-500/10"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </form>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
