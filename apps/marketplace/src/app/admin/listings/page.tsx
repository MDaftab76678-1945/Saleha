import type { Metadata } from "next";
import { BadgeCheck, Ban, CheckCircle2, Clock, ShieldAlert, Star, XCircle } from "lucide-react";
import { prisma } from "@/lib/db";
import { formatDate, formatPrice, RISK_META } from "@/lib/utils";
import {
  approveListingAction,
  rejectListingAction,
  updateAgentFlagsAction,
} from "../actions";

export const metadata: Metadata = { title: "Listings moderation" };

export default async function AdminListingsPage(props: PageProps<"/admin/listings">) {
  const searchParams = await props.searchParams;

  const agents = await prisma.agent.findMany({
    where: { status: "PENDING" },
    orderBy: { updatedAt: "asc" },
    include: {
      seller: { select: { name: true, email: true } },
      category: { select: { name: true } },
      riskAssessments: { orderBy: { createdAt: "desc" }, take: 1 },
    },
  });

  const live = await prisma.agent.findMany({
    where: { status: { in: ["PUBLISHED", "SUSPENDED", "QUARANTINED"] } },
    orderBy: { updatedAt: "desc" },
    take: 50,
    include: { seller: { select: { name: true } } },
  });

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">Listings awaiting approval</h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        Approve to publish, or reject with a note that goes back to the seller.
      </p>

      {searchParams.approved === "1" && (
        <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          Listing approved and published to the marketplace.
        </div>
      )}
      {searchParams.rejected === "1" && (
        <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          Listing rejected and returned to the seller as a draft.
        </div>
      )}
      {searchParams.updated === "1" && (
        <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          Listing updated.
        </div>
      )}

      {agents.length === 0 ? (
        <div className="mt-8 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-6 py-14 text-center">
          <CheckCircle2 className="mx-auto h-8 w-8 text-emerald-400" />
          <h2 className="mt-4 text-base font-semibold text-ink-900 dark:text-ink-100">Queue is clear</h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-ink-500 dark:text-ink-400">
            No listings are waiting for review. Sellers&apos; submissions will appear here.
          </p>
        </div>
      ) : (
        <ul className="mt-6 space-y-4">
          {agents.map((agent) => {
            const assessment = agent.riskAssessments[0];
            const risk = agent.riskLevel
              ? RISK_META[agent.riskLevel]
              : { label: "Unscored", classes: "bg-ink-50 dark:bg-ink-800 text-ink-500 dark:text-ink-400 border-ink-200 dark:border-ink-700" };
            return (
              <li key={agent.id} className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-ink-950 dark:text-white">{agent.name}</span>
                      <span className="text-xs text-ink-400">v{agent.version}</span>
                      <span
                        className={
                          "rounded-full border px-2 py-0.5 text-[11px] font-medium " + risk.classes
                        }
                      >
                        {risk.label}
                      </span>
                      <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700">
                        In review
                      </span>
                    </div>
                    <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">{agent.tagline}</p>
                    <p className="mt-2 text-xs text-ink-400">
                      {agent.seller.name} ({agent.seller.email}) · {agent.category.name} ·{" "}
                      {formatPrice(agent.pricing, agent.priceCents, agent.currency)} · submitted{" "}
                      {formatDate(agent.updatedAt)}
                      {assessment ? ` · score ${assessment.score}/100` : ""}
                    </p>
                  </div>
                  <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-brand-600 text-base font-bold text-white">
                    {agent.name.charAt(0)}
                  </span>
                </div>

                <div className="mt-4 grid gap-4 border-t border-ink-100 dark:border-ink-800 pt-4 sm:grid-cols-2">
                  <form action={approveListingAction}>
                    <input type="hidden" name="agentId" value={agent.id} />
                    <button
                      type="submit"
                      className="flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-700"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      Approve &amp; publish
                    </button>
                  </form>
                  <div className="flex items-start gap-2">
                    <input
                      type="text"
                      name="note"
                      form={`reject-${agent.id}`}
                      maxLength={500}
                      placeholder="Reason for rejection (sent to seller)"
                      className="min-w-0 flex-1 rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2.5 text-sm text-ink-800 dark:text-ink-200 placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100"
                    />
                    <button
                      type="submit"
                      form={`reject-${agent.id}`}
                      className="flex shrink-0 items-center gap-2 rounded-lg border border-red-200 bg-white dark:bg-ink-900 px-4 py-2.5 text-sm font-semibold text-red-600 transition hover:bg-red-50"
                    >
                      <XCircle className="h-4 w-4" />
                      Reject
                    </button>
                  </div>
                  <form id={`reject-${agent.id}`} action={rejectListingAction} className="hidden">
                    <input type="hidden" name="agentId" value={agent.id} />
                  </form>
                </div>

                {assessment && (
                  <p className="mt-3 flex items-start gap-2 rounded-lg bg-ink-50 dark:bg-ink-800 px-3 py-2 text-xs leading-5 text-ink-500 dark:text-ink-400">
                    <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink-400" />
                    Risk scan:{" "}
                    {Array.isArray((assessment.findings as { permissions?: string[] })?.permissions)
                      ? (assessment.findings as { permissions?: string[] }).permissions!.join(", ")
                      : "no elevated permissions"}{" "}
                    — network{" "}
                    {String((assessment.findings as { networkAccess?: string })?.networkAccess ?? "unspecified")}
                    .
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      )}

      <p className="mt-6 flex items-center gap-2 text-xs text-ink-400">
        <Clock className="h-3.5 w-3.5" /> Oldest submissions appear first.
      </p>

      <section className="mt-10">
        <h2 className="text-lg font-semibold text-ink-950 dark:text-white">Live listings</h2>
        <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
          Verify sellers, feature standouts, or suspend anything harmful.
        </p>

        <div className="mt-4 overflow-x-auto rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="border-b border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 text-xs uppercase tracking-wider text-ink-400">
              <tr>
                <th className="px-4 py-3 font-medium">Listing</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Trust</th>
                <th className="px-4 py-3 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100">
              {live.map((agent) => {
                const inactive = agent.status !== "PUBLISHED";
                const label =
                  agent.status === "PUBLISHED"
                    ? "Published"
                    : agent.status === "QUARANTINED"
                      ? "Quarantined"
                      : "Suspended";
                return (
                  <tr key={agent.id} className="hover:bg-ink-50 dark:hover:bg-ink-800/60">
                    <td className="px-4 py-3">
                      <p className="font-medium text-ink-900 dark:text-ink-100">{agent.name}</p>
                      <p className="text-xs text-ink-400">
                        {agent.seller.name} · v{agent.version}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={
                          "rounded-full border px-2 py-0.5 text-[11px] font-medium " +
                          (agent.status === "PUBLISHED"
                            ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                            : agent.status === "QUARANTINED"
                              ? "border-amber-300 bg-amber-50 text-amber-800"
                              : "border-red-200 bg-red-50 text-red-700")
                        }
                      >
                        {label}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1.5">
                        <span
                          className={
                            "rounded-full border px-2 py-0.5 text-[11px] font-medium " +
                            (agent.verified
                              ? "border-brand-200 bg-brand-50 text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300"
                              : "border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 text-ink-500 dark:text-ink-400")
                          }
                        >
                          {agent.verified ? "Verified" : "Unverified"}
                        </span>
                        {agent.featured && (
                          <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700">
                            Featured
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-2">
                        <form action={updateAgentFlagsAction}>
                          <input type="hidden" name="agentId" value={agent.id} />
                          <input type="hidden" name="flag" value="verified" />
                          <input type="hidden" name="value" value={String(!agent.verified)} />
                          <button
                            type="submit"
                            className="inline-flex items-center gap-1.5 rounded-lg border border-ink-300 dark:border-ink-600 px-2.5 py-1.5 text-xs font-semibold text-ink-600 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
                          >
                            <BadgeCheck className="h-3.5 w-3.5" />
                            {agent.verified ? "Unverify" : "Verify"}
                          </button>
                        </form>
                        <form action={updateAgentFlagsAction}>
                          <input type="hidden" name="agentId" value={agent.id} />
                          <input type="hidden" name="flag" value="featured" />
                          <input type="hidden" name="value" value={String(!agent.featured)} />
                          <button
                            type="submit"
                            className="inline-flex items-center gap-1.5 rounded-lg border border-ink-300 dark:border-ink-600 px-2.5 py-1.5 text-xs font-semibold text-ink-600 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
                          >
                            <Star className="h-3.5 w-3.5" />
                            {agent.featured ? "Unfeature" : "Feature"}
                          </button>
                        </form>
                        <form action={updateAgentFlagsAction}>
                          <input type="hidden" name="agentId" value={agent.id} />
                          <input type="hidden" name="flag" value="status" />
                          <input type="hidden" name="value" value={String(inactive)} />
                          <button
                            type="submit"
                            className={
                              "inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-semibold " +
                              (inactive
                                ? "border-emerald-300 text-emerald-700 hover:bg-emerald-50"
                                : "border-red-300 text-red-600 hover:bg-red-50")
                            }
                          >
                            <Ban className="h-3.5 w-3.5" />
                            {inactive ? "Restore" : "Suspend"}
                          </button>
                        </form>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
