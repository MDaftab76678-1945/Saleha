import type { Metadata } from "next";
import { Send, Webhook } from "lucide-react";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { formatDate } from "@/lib/utils";
import { CopyButton } from "@/components/CopyButton";
import {
  createEndpointAction,
  deleteEndpointAction,
  rotateSecretAction,
  sendTestEventAction,
  toggleEndpointAction,
} from "./actions";

export const metadata: Metadata = { title: "Webhooks" };

const statusStyles: Record<string, string> = {
  PENDING: "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-500/30 dark:bg-amber-500/15 dark:text-amber-300",
  DELIVERED: "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-300",
  FAILED: "border-red-200 bg-red-50 text-red-700 dark:border-red-500/30 dark:bg-red-500/15 dark:text-red-300",
};

export default async function WebhooksPage() {
  const user = await requireUser("/dashboard/webhooks");

  const [endpoints, deliveries] = await Promise.all([
    prisma.webhookEndpoint.findMany({
      where: { userId: user.sub },
      orderBy: { createdAt: "desc" },
    }),
    prisma.webhookDelivery.findMany({
      where: { endpoint: { userId: user.sub } },
      orderBy: { createdAt: "desc" },
      take: 20,
      include: { endpoint: { select: { url: true } } },
    }),
  ]);

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">
        Outbound webhooks
      </h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        We POST signed events to your URL. Verify with{" "}
        <code className="font-mono text-xs">Saleha-Signature: t=&lt;ts&gt;,v1=&lt;hmac&gt;</code>{" "}
        over <code className="font-mono text-xs">{"${t}.${body}"}</code> using your endpoint
        secret. Failed deliveries retry with backoff (5 attempts), then dead-letter below.
      </p>

      <form
        action={createEndpointAction}
        className="mt-6 flex flex-wrap items-end gap-3 rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4"
      >
        <div className="min-w-72 flex-1">
          <label htmlFor="hook-url" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
            Endpoint URL
          </label>
          <input
            id="hook-url"
            name="url"
            required
            placeholder="https://example.com/hooks/saleha"
            className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500"
          />
        </div>
        <div className="min-w-64 flex-1">
          <label htmlFor="hook-events" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
            Events <span className="font-normal text-ink-400">(comma separated)</span>
          </label>
          <input
            id="hook-events"
            name="events"
            defaultValue="run.completed,purchase.completed"
            className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 font-mono text-sm outline-none focus:border-brand-500"
          />
        </div>
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700"
        >
          <Webhook className="h-4 w-4" /> Add endpoint
        </button>
      </form>

      <section className="mt-6">
        <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Endpoints</h2>
        {endpoints.length === 0 ? (
          <p className="mt-3 rounded-xl border border-dashed border-ink-300 px-4 py-8 text-center text-sm text-ink-500">
            No endpoints yet. Add one above — then fire a test event.
          </p>
        ) : (
          <ul className="mt-3 space-y-3">
            {endpoints.map((endpoint) => (
              <li
                key={endpoint.id}
                className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="flex items-center gap-2 truncate text-sm font-medium text-ink-900 dark:text-ink-100">
                      {endpoint.url}
                      <span
                        className={
                          "rounded-full border px-2 py-0.5 text-[11px] font-medium " +
                          (endpoint.enabled
                            ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                            : "border-ink-200 bg-ink-50 text-ink-500")
                        }
                      >
                        {endpoint.enabled ? "enabled" : "paused"}
                      </span>
                    </p>
                    <p className="mt-0.5 font-mono text-xs text-ink-400">{endpoint.events}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <code className="rounded bg-ink-100 dark:bg-ink-800 px-2 py-1 font-mono text-[11px] text-ink-600 dark:text-ink-300">
                        {endpoint.secret.slice(0, 14)}…
                      </code>
                      <CopyButton text={endpoint.secret} label="Copy secret" />
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <form action={sendTestEventAction}>
                      <input type="hidden" name="id" value={endpoint.id} />
                      <button
                        type="submit"
                        className="inline-flex items-center gap-1.5 rounded-lg border border-brand-300 px-3 py-1.5 text-xs font-semibold text-brand-700 dark:text-brand-300 hover:bg-brand-50"
                      >
                        <Send className="h-3.5 w-3.5" /> Test
                      </button>
                    </form>
                    <form action={toggleEndpointAction}>
                      <input type="hidden" name="id" value={endpoint.id} />
                      <button
                        type="submit"
                        className="rounded-lg border border-ink-300 px-3 py-1.5 text-xs font-medium text-ink-600 hover:bg-ink-50"
                      >
                        {endpoint.enabled ? "Pause" : "Enable"}
                      </button>
                    </form>
                    <form action={rotateSecretAction}>
                      <input type="hidden" name="id" value={endpoint.id} />
                      <button
                        type="submit"
                        className="rounded-lg border border-ink-300 px-3 py-1.5 text-xs font-medium text-ink-600 hover:bg-ink-50"
                      >
                        Rotate secret
                      </button>
                    </form>
                    <form action={deleteEndpointAction}>
                      <input type="hidden" name="id" value={endpoint.id} />
                      <button
                        type="submit"
                        className="rounded-lg border border-red-300 px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50"
                      >
                        Delete
                      </button>
                    </form>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-8">
        <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">
          Recent deliveries
        </h2>
        {deliveries.length === 0 ? (
          <p className="mt-3 rounded-xl border border-dashed border-ink-300 px-4 py-8 text-center text-sm text-ink-500">
            No deliveries yet. Runs and purchases on your agents will show up here.
          </p>
        ) : (
          <div className="mt-3 overflow-x-auto rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900">
            <table className="w-full text-sm">
              <thead className="border-b border-ink-100 text-left text-xs uppercase tracking-wider text-ink-400">
                <tr>
                  <th className="px-4 py-3">Event</th>
                  <th className="px-4 py-3">Endpoint</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Attempts</th>
                  <th className="px-4 py-3">Error</th>
                  <th className="px-4 py-3">When</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {deliveries.map((delivery) => (
                  <tr key={delivery.id}>
                    <td className="px-4 py-3 font-mono text-xs">{delivery.event}</td>
                    <td className="max-56 truncate px-4 py-3 text-xs text-ink-500">
                      {delivery.endpoint.url}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={
                          "rounded-full border px-2 py-0.5 text-[11px] font-medium " +
                          (statusStyles[delivery.status] ?? statusStyles.PENDING)
                        }
                      >
                        {delivery.status}
                        {delivery.responseCode ? ` ${delivery.responseCode}` : ""}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs">{delivery.attempts}/5</td>
                    <td className="max-56 truncate px-4 py-3 text-xs text-red-500">
                      {delivery.lastError ?? ""}
                    </td>
                    <td className="px-4 py-3 text-xs text-ink-400">
                      {formatDate(delivery.createdAt)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
