import type { Metadata } from "next";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { formatDate, formatPrice } from "@/lib/utils";
import { ApiKeysManager } from "./ApiKeysManager";

export const metadata: Metadata = { title: "API keys" };

export default async function ApiKeysPage() {
  const user = await requireUser("/dashboard/api-keys");

  const [keys, usage] = await Promise.all([
    prisma.apiKey.findMany({
      where: { userId: user.sub, revokedAt: null },
      orderBy: { createdAt: "desc" },
      select: {
        id: true,
        name: true,
        keyPrefix: true,
        rateLimitPerMin: true,
        dailySpendCapCents: true,
        spentTodayCents: true,
        createdAt: true,
        lastUsedAt: true,
      },
    }),
    prisma.usageRecord.findMany({
      where: { userId: user.sub },
      orderBy: { createdAt: "desc" },
      take: 15,
      select: {
        quantity: true,
        amountCents: true,
        inputTokens: true,
        outputTokens: true,
        createdAt: true,
        agent: { select: { name: true, slug: true, pricing: true } },
      },
    }),
  ]);

  const usageAgg = await prisma.usageRecord.aggregate({
    where: { userId: user.sub },
    _sum: { quantity: true, amountCents: true, inputTokens: true, outputTokens: true },
    _count: true,
  });

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">API keys</h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        Keys authenticate the Saleha CLI (<code className="font-mono text-xs">saleha publish</code>)
        and the registry API. Keys are hashed — we cannot recover them.
      </p>
      <ApiKeysManager keys={keys} />

      <div className="mt-8 rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Metered usage</h2>
            <p className="mt-1 text-xs text-ink-500 dark:text-ink-400">
              <code className="font-mono">GET /api/v1/agents</code> ·{" "}
              <code className="font-mono">/api/v1/search?q=…</code> ·{" "}
              <code className="font-mono">/api/v1/agents/[slug]</code>
            </p>
          </div>
          <div className="text-right">
            <p className="text-lg font-semibold text-ink-950 dark:text-white">
              {(usageAgg._sum.quantity ?? 0).toLocaleString()} calls
            </p>
            <p className="text-xs text-ink-400">
              {formatPrice("FIXED", usageAgg._sum.amountCents ?? 0)} metered ·{" "}
              {((usageAgg._sum.inputTokens ?? 0) + (usageAgg._sum.outputTokens ?? 0)).toLocaleString()}{" "}
              tokens · subscription agents bill 1% of list price per call
            </p>
          </div>
        </div>

        {usage.length === 0 ? (
          <p className="mt-4 rounded-lg border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-4 py-6 text-center text-sm text-ink-500 dark:text-ink-400">
            No API calls yet. Create a key and hit{" "}
            <code className="font-mono text-xs">/api/v1/agents</code> to get started.
          </p>
        ) : (
          <ul className="mt-4 divide-y divide-ink-100">
            {usage.map((record, index) => (
              <li key={index} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                <span className="truncate font-medium text-ink-800 dark:text-ink-200">{record.agent.name}</span>
                <span className="shrink-0 text-xs text-ink-400">
                  {record.amountCents > 0 ? `$${(record.amountCents / 100).toFixed(2)} metered · ` : ""}
                  {record.inputTokens + record.outputTokens > 0
                    ? `${(record.inputTokens + record.outputTokens).toLocaleString()} tokens · `
                    : ""}
                  {formatDate(record.createdAt)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
