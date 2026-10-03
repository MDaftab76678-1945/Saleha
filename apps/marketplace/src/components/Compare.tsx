"use client";

import { useCallback, useMemo, useSyncExternalStore } from "react";
import Link from "next/link";
import { Columns3, Plus } from "lucide-react";
import { cn } from "@/lib/utils";

export type CompareItem = { slug: string; name: string };
const KEY = "saleha-compare";
const EMPTY = "[]";

function read(): CompareItem[] {
  try {
    const raw = localStorage.getItem(KEY);
    const parsed = raw ? (JSON.parse(raw) as unknown) : [];
    return Array.isArray(parsed) ? (parsed as CompareItem[]) : [];
  } catch {
    return [];
  }
}

function snapshot(): string {
  try {
    return localStorage.getItem(KEY) ?? EMPTY;
  } catch {
    return EMPTY;
  }
}

function parseSnapshot(raw: string): CompareItem[] {
  try {
    const parsed = JSON.parse(raw) as unknown;
    return Array.isArray(parsed) ? (parsed as CompareItem[]) : [];
  } catch {
    return [];
  }
}

function subscribe(onStoreChange: () => void): () => void {
  const handler = () => onStoreChange();
  window.addEventListener("saleha-compare", handler);
  window.addEventListener("storage", handler);
  return () => {
    window.removeEventListener("saleha-compare", handler);
    window.removeEventListener("storage", handler);
  };
}

function write(items: CompareItem[]) {
  try {
    localStorage.setItem(KEY, JSON.stringify(items));
  } catch {
    /* storage unavailable */
  }
  window.dispatchEvent(new CustomEvent("saleha-compare", { detail: items }));
}

export function useCompare() {
  const raw = useSyncExternalStore(subscribe, snapshot, () => EMPTY);
  const items = useMemo(() => parseSnapshot(raw), [raw]);

  const toggle = useCallback((item: CompareItem) => {
    const current = read();
    const exists = current.some((entry) => entry.slug === item.slug);
    let next: CompareItem[];
    if (exists) {
      next = current.filter((entry) => entry.slug !== item.slug);
    } else if (current.length >= 3) {
      next = [...current.slice(1), item];
    } else {
      next = [...current, item];
    }
    write(next);
  }, []);

  const clear = useCallback(() => write([]), []);

  return { items, toggle, clear };
}

export function CompareToggle({ slug, name }: { slug: string; name: string }) {
  const { items, toggle } = useCompare();
  const active = items.some((item) => item.slug === slug);

  return (
    <button
      type="button"
      onClick={() => toggle({ slug, name })}
      aria-label={active ? `Remove ${name} from compare` : `Add ${name} to compare`}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition",
        active
          ? "border-brand-500 bg-brand-600 text-white"
          : "border-ink-200 bg-white/90 text-ink-600 hover:border-brand-300 hover:text-brand-700 dark:border-ink-700 dark:bg-ink-900/90 dark:text-ink-300"
      )}
    >
      {active ? <Columns3 className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
      {active ? "In compare" : "Compare"}
    </button>
  );
}

export function CompareBar() {
  const { items, clear } = useCompare();
  if (items.length === 0) return null;

  const params = new URLSearchParams();
  items.forEach((item, index) => params.set((["a", "b", "c"] as const)[index] ?? "a", item.slug));
  const href = `/compare?${params.toString()}`;

  return (
    <div className="fixed bottom-4 left-1/2 z-50 w-[min(560px,calc(100vw-2rem))] -translate-x-1/2 rounded-2xl border border-ink-700 bg-ink-950/90 p-3 shadow-2xl backdrop-blur-xl dark:border-ink-600">
      <div className="flex items-center gap-3">
        <div className="flex min-w-0 flex-1 flex-wrap gap-1.5">
          {items.map((item) => (
            <span
              key={item.slug}
              className="rounded-full bg-white/10 px-2.5 py-1 text-xs font-medium text-white"
            >
              {item.name}
            </span>
          ))}
          {items.length < 3 && (
            <span className="rounded-full border border-dashed border-white/25 px-2.5 py-1 text-xs text-ink-400">
              + add {3 - items.length} more
            </span>
          )}
        </div>
        <button type="button" onClick={clear} className="text-xs font-medium text-ink-400 hover:text-white">
          Clear
        </button>
        <Link
          href={`/compose?agents=${items.map((item) => item.slug).join(",")}`}
          className="shrink-0 rounded-lg border border-white/25 px-3 py-2 text-xs font-semibold text-ink-200 transition hover:border-brand-400 hover:text-white"
        >
          Orchestrate
        </Link>
        <Link
          href={href}
          className="shrink-0 rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-brand-500"
        >
          Compare {items.length > 1 ? `(${items.length})` : ""}
        </Link>
      </div>
    </div>
  );
}
