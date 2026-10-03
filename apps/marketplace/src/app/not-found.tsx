import Link from "next/link";
import { Search } from "lucide-react";
import { MiniBot } from "@/components/MiniBot";

export default function NotFound() {
  return (
    <div className="mx-auto flex min-h-[60vh] max-w-xl flex-col items-center justify-center px-4 py-16 text-center">
      <MiniBot pose="wave" signal size={104} />
      <p className="mt-6 font-mono text-xs font-semibold uppercase tracking-widest text-ink-400">
        404 · not found
      </p>
      <h1 className="mt-2 text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">
        This page drifted off the grid
      </h1>
      <p className="mt-3 text-sm leading-6 text-ink-500 dark:text-ink-400">
        The listing may have been unpublished, renamed, or never existed. The marketplace is one
        click away.
      </p>
      <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
        <Link
          href="/browse"
          className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700"
        >
          <Search className="h-4 w-4" /> Browse agents
        </Link>
        <Link
          href="/"
          className="inline-flex items-center gap-2 rounded-lg border border-ink-300 px-4 py-2.5 text-sm font-semibold text-ink-700 transition hover:bg-ink-50 dark:border-ink-600 dark:text-ink-200 dark:hover:bg-ink-800"
        >
          Back home
        </Link>
      </div>
    </div>
  );
}
