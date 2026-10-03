import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, Workflow } from "lucide-react";
import { prisma } from "@/lib/db";
import { ComposeRunner } from "@/components/ComposeRunner";

export const metadata: Metadata = {
  title: "Compose pipeline",
  description: "Chain marketplace agents into one pipeline — each output feeds the next step.",
};

export default async function ComposePage(props: PageProps<"/compose">) {
  const searchParams = await props.searchParams;
  const raw = typeof searchParams.agents === "string" ? searchParams.agents : "";
  const slugs = raw
    .split(",")
    .map((slug) => slug.trim())
    .filter(Boolean)
    .slice(0, 5);

  const rows =
    slugs.length > 0
      ? await prisma.agent.findMany({
          where: { slug: { in: slugs }, status: "PUBLISHED" },
          select: { slug: true, name: true, tagline: true, pricing: true },
        })
      : [];
  const ordered = slugs
    .map((slug) => rows.find((row) => row.slug === slug))
    .filter((row): row is NonNullable<typeof row> => Boolean(row));

  const suggestions =
    ordered.length >= 2
      ? []
      : await prisma.agent.findMany({
          where: { status: "PUBLISHED" },
          orderBy: [{ featured: "desc" }, { downloads: "desc" }],
          select: { slug: true, name: true, tagline: true },
          take: 6,
        });

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:px-8">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">
            <Workflow className="h-5 w-5 text-brand-600" /> Compose pipeline
          </h1>
          <p className="mt-1 max-w-2xl text-sm text-ink-500 dark:text-ink-400">
            Orchestrate multiple agents — chain them in sequence (each output feeds the next step)
            or fan the same task out to every agent at once.
          </p>
        </div>
        <Link
          href="/browse"
          className="text-sm font-medium text-brand-700 hover:underline dark:text-brand-300"
        >
          Pick agents from browse
        </Link>
      </div>

      {ordered.length >= 2 ? (
        <div className="mt-8">
          <ComposeRunner agents={ordered} />
        </div>
      ) : (
        <div className="mt-8 rounded-2xl border border-dashed border-ink-300 bg-ink-50 px-6 py-12 text-center dark:border-ink-700 dark:bg-ink-900">
          <p className="text-sm text-ink-600 dark:text-ink-300">
            Pick at least <strong>two agents</strong> to build a pipeline — from Compare (select
            cards, hit Orchestrate) or start from one of these:
          </p>
          <div className="mt-5 flex flex-wrap justify-center gap-3">
            {suggestions.map((agent) => {
              const partner = agent.slug === "ledger-lock" ? "inbox-zero-hero" : "ledger-lock";
              return (
                <Link
                  key={agent.slug}
                  href={`/compose?agents=${agent.slug},${partner}`}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-ink-300 bg-white px-3 py-2 text-sm font-medium text-ink-700 transition hover:border-brand-300 hover:text-brand-700 dark:border-ink-600 dark:bg-ink-900 dark:text-ink-200"
                >
                  {agent.name} + {partner} <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
