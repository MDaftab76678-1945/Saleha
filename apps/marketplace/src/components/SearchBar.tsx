"use client";

import { Search } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense } from "react";

function SearchBarInner({ large = false }: { large?: boolean }) {
  const router = useRouter();
  const searchParams = useSearchParams();

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const q = String(data.get("q") ?? "").trim();
    const params = new URLSearchParams(searchParams.toString());
    if (q) params.set("q", q);
    else params.delete("q");
    params.delete("page");
    router.push(`/browse?${params.toString()}`);
  }

  return (
    <form
      onSubmit={handleSubmit}
      role="search"
      className={large ? "flex w-full max-w-2xl gap-2" : "flex w-full gap-2"}
    >
      <div className="relative flex-1">
        <Search
          className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-400"
          aria-hidden
        />
        <input
          type="search"
          name="q"
          defaultValue={searchParams.get("q") ?? ""}
          placeholder="Search agents — “triage email”, “review PRs”, “reconcile invoices”…"
          className={`w-full rounded-xl border border-ink-300 dark:border-ink-600 bg-white dark:bg-ink-900 pl-9 pr-3 text-ink-900 dark:text-ink-100 outline-none transition placeholder:text-ink-400 focus:border-brand-500 focus:ring-2 focus:ring-brand-100 ${
            large ? "h-12 text-sm" : "h-10 text-sm"
          }`}
        />
      </div>
      <button
        type="submit"
        className={`rounded-xl bg-brand-600 font-semibold text-white transition hover:bg-brand-700 ${
          large ? "h-12 px-6 text-sm" : "h-10 px-4 text-sm"
        }`}
      >
        Search
      </button>
    </form>
  );
}

export function SearchBar(props: { large?: boolean }) {
  return (
    <Suspense fallback={null}>
      <SearchBarInner {...props} />
    </Suspense>
  );
}
