import type { Metadata } from "next";
import { headers } from "next/headers";
import { Inbox, Plus, Send, Trash2, Webhook } from "lucide-react";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { createChannelAction, deleteChannelAction } from "./actions";

export const metadata: Metadata = { title: "Gateway" };

export default async function GatewayPage() {
  const user = await requireUser("/dashboard/gateway");
  const hdrs = await headers();
  const host = hdrs.get("x-forwarded-host") ?? hdrs.get("host") ?? "localhost:3000";
  const proto = hdrs.get("x-forwarded-proto") ?? "http";
  const origin = `${proto}://${host}`;

  const channels = await prisma.gatewayChannel.findMany({
    where: { userId: user.sub },
    include: {
      messages: { orderBy: { createdAt: "desc" }, take: 12 },
      _count: { select: { messages: true } },
    },
    orderBy: { createdAt: "desc" },
  });

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight text-ink-950 dark:text-white">
            <Webhook className="h-5 w-5 text-brand-600" /> Gateway
          </h1>
          <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
            ChatOps-style webhook channel — POST a message from Slack, Zapier or curl and your
            agents answer back.
          </p>
        </div>
      </div>

      <form
        action={createChannelAction}
        className="mt-6 flex flex-wrap items-end gap-3 rounded-xl border border-ink-200 bg-white p-4 dark:border-ink-700 dark:bg-ink-900"
      >
        <div className="min-w-48 flex-1">
          <label htmlFor="channel-name" className="text-xs font-semibold text-ink-700 dark:text-ink-200">
            New channel
          </label>
          <input
            id="channel-name"
            name="name"
            placeholder="e.g. finance-slack"
            className="mt-1 w-full rounded-lg border border-ink-300 bg-white px-3 py-2 text-sm placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/30 dark:border-ink-600 dark:bg-ink-950 dark:text-white"
          />
        </div>
        <input type="hidden" name="platform" value="webhook" />
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
        >
          <Plus className="h-4 w-4" /> Create channel
        </button>
      </form>

      {channels.length === 0 ? (
        <div className="mt-6 rounded-xl border border-dashed border-ink-300 bg-ink-50 px-6 py-12 text-center dark:border-ink-600 dark:bg-ink-900">
          <p className="text-sm text-ink-500 dark:text-ink-400">
            No channels yet — create one above to get a webhook URL.
          </p>
        </div>
      ) : (
        <div className="mt-6 space-y-6">
          {channels.map((channel) => (
            <div
              key={channel.id}
              className="rounded-2xl border border-ink-200 bg-white dark:border-ink-700 dark:bg-ink-900"
            >
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-ink-100 px-5 py-4 dark:border-ink-800">
                <div className="min-w-0">
                  <p className="flex items-center gap-2 text-sm font-semibold text-ink-900 dark:text-ink-100">
                    {channel.name}
                    <span className="rounded-full border border-ink-200 px-2 py-0.5 text-[11px] font-medium text-ink-500 dark:border-ink-700 dark:text-ink-400">
                      {channel.platform}
                    </span>
                    <span className="text-[11px] font-normal text-ink-400">
                      {channel._count.messages} messages
                    </span>
                  </p>
                  <code className="mt-1 block max-w-full truncate rounded-lg bg-ink-100 px-2.5 py-1.5 font-mono text-xs text-ink-700 dark:bg-ink-950 dark:text-ink-300">
                    {origin}/api/gateway/{channel.token}
                  </code>
                  <p className="mt-1 text-[11px] text-ink-400">
                    POST {`{"message": "run inbox-zero-hero triage my inbox"}`} — commands:{" "}
                    <code>run</code>, <code>list</code>, <code>help</code>
                  </p>
                </div>
                <form action={deleteChannelAction}>
                  <input type="hidden" name="channelId" value={channel.id} />
                  <button
                    type="submit"
                    className="inline-flex items-center gap-1 rounded-lg border border-ink-300 px-2.5 py-1.5 text-xs font-medium text-ink-600 hover:bg-ink-50 dark:border-ink-600 dark:text-ink-300 dark:hover:bg-ink-800"
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Delete
                  </button>
                </form>
              </div>

              <div className="px-5 py-4">
                <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-ink-700 dark:text-ink-200">
                  <Inbox className="h-3.5 w-3.5 text-brand-600" /> Recent messages
                </p>
                {channel.messages.length === 0 ? (
                  <p className="text-xs text-ink-400">
                    No traffic yet — send your first webhook message.
                  </p>
                ) : (
                  <ul className="space-y-2">
                    {channel.messages.map((message) => (
                      <li
                        key={message.id}
                        className={cn(
                          "rounded-xl border px-3.5 py-2.5 text-xs",
                          message.direction === "in"
                            ? "border-ink-200 bg-ink-50 dark:border-ink-700 dark:bg-ink-950"
                            : "border-brand-200 bg-brand-50 dark:border-brand-500/30 dark:bg-brand-500/10"
                        )}
                      >
                        <span className="mb-1 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wide">
                          {message.direction === "in" ? (
                            <>
                              <Send className="h-3 w-3" /> inbound
                            </>
                          ) : (
                            <>
                              <Inbox className="h-3 w-3" /> outbound
                            </>
                          )}
                          {message.agentSlug && <span className="text-brand-700 dark:text-brand-300">→ {message.agentSlug}</span>}
                          {message.status !== "ok" && (
                            <span className="text-amber-700 dark:text-amber-400">· {message.status}</span>
                          )}
                          <span className="font-normal normal-case text-ink-400">
                            {message.createdAt.toLocaleString()}
                          </span>
                        </span>
                        <span className="whitespace-pre-wrap font-mono text-ink-700 dark:text-ink-300">
                          {message.body}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
