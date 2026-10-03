"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { CornerDownLeft, Search, Sparkles, Terminal } from "lucide-react";
import { MiniBot } from "@/components/MiniBot";

type Result = { id: string; label: string; sublabel?: string; href: string; group: string };

const staticResults: Result[] = [
  { id: "nav-browse", label: "Browse agents", href: "/browse", group: "Navigate" },
  { id: "nav-categories", label: "Categories", href: "/categories", group: "Navigate" },
  { id: "nav-skills", label: "Skills directory", href: "/skills", group: "Navigate" },
  { id: "nav-mcp", label: "MCP registry", href: "/mcp", group: "Navigate" },
  { id: "nav-stack", label: "Stack builder", href: "/stack", group: "Navigate" },
  { id: "nav-compose", label: "Compose pipeline", href: "/compose", group: "Navigate" },
  { id: "nav-leaderboard", label: "Leaderboard", href: "/leaderboard", group: "Navigate" },
  { id: "nav-benchmarks", label: "Benchmarks", href: "/benchmarks", group: "Navigate" },
  { id: "nav-pricing", label: "Pricing", href: "/pricing", group: "Navigate" },
  { id: "nav-dashboard", label: "Dashboard", href: "/dashboard", group: "Navigate" },
  { id: "nav-fleet", label: "Fleet dashboard", href: "/dashboard/fleet", group: "Navigate" },
  { id: "nav-gateway", label: "Gateway inbox", href: "/dashboard/gateway", group: "Navigate" },
  { id: "nav-docs", label: "CLI & API docs", href: "/docs", group: "Navigate" },
];

export function CommandPalette() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Result[]>(staticResults);
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  function openPalette() {
    setQuery("");
    setResults(staticResults);
    setActive(0);
    setOpen(true);
  }

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (open) {
          setOpen(false);
        } else {
          openPalette();
        }
      }
      if (event.key === "Escape") setOpen(false);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  function onChange(event: React.ChangeEvent<HTMLInputElement>) {
    const value = event.target.value;
    setQuery(value);
    if (!value.trim()) {
      setResults(staticResults);
      setActive(0);
    }
  }

  useEffect(() => {
    if (!query.trim()) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const res = await fetch(`/api/agents?q=${encodeURIComponent(query.trim())}`, {
          signal: controller.signal,
        });
        if (!res.ok) return;
        const json = (await res.json()) as { data?: { agents?: { slug: string; name: string; tagline: string }[] } };
        const agents: Result[] = (json.data?.agents ?? []).slice(0, 6).map((agent) => ({
          id: `agent-${agent.slug}`,
          label: agent.name,
          sublabel: agent.tagline,
          href: `/agents/${agent.slug}`,
          group: "Agents",
        }));
        const nav = staticResults.filter((item) =>
          item.label.toLowerCase().includes(query.trim().toLowerCase())
        );
        setResults([...nav, ...agents]);
        setActive(0);
      } catch {
        /* aborted */
      }
    }, 200);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [query]);

  const go = useCallback(
    (result: Result | undefined) => {
      if (!result) return;
      setOpen(false);
      router.push(result.href);
    },
    [router]
  );

  function onKeyDown(event: React.KeyboardEvent) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((value) => Math.min(value + 1, results.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((value) => Math.max(value - 1, 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      go(results[active]);
    }
  }

  useEffect(() => {
    const el = listRef.current?.querySelector<HTMLElement>(`[data-index="${active}"]`);
    el?.scrollIntoView({ block: "nearest" });
  }, [active]);

  let lastGroup = "";

  return (
    <>
      <button
        type="button"
        onClick={openPalette}
        aria-label="Open command palette"
        className="hidden items-center gap-2 rounded-lg border border-ink-200 dark:border-ink-700 bg-white/70 dark:bg-ink-900 px-3 py-1.5 text-xs font-medium text-ink-500 dark:text-ink-400 transition hover:border-brand-300 hover:text-brand-700 dark:border-ink-700 dark:bg-ink-900/70 dark:text-ink-400 dark:hover:border-brand-500 dark:hover:text-brand-400 lg:flex"
      >
        <Search className="h-3.5 w-3.5" /> Search…
        <kbd className="rounded border border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 px-1.5 py-0.5 font-mono text-[10px] text-ink-500 dark:border-ink-700 dark:bg-ink-800 dark:text-ink-400">
          ⌘K
        </kbd>
      </button>

      {open && (
        <div
          className="fixed inset-0 z-[60] flex items-start justify-center bg-ink-950/50 px-4 pt-[12vh] backdrop-blur-sm"
          onClick={() => setOpen(false)}
        >
          <div
            className="w-full max-w-lg overflow-hidden rounded-2xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 shadow-2xl dark:border-ink-700 dark:bg-ink-900"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="flex items-center gap-2 border-b border-ink-100 dark:border-ink-800 px-4 dark:border-ink-800">
              <Terminal className="h-4 w-4 shrink-0 text-ink-400" />
              <input
                ref={inputRef}
                autoFocus
                value={query}
                onChange={onChange}
                onKeyDown={onKeyDown}
                placeholder="Search agents or jump to a page…"
                className="w-full bg-transparent py-3.5 text-sm text-ink-900 dark:text-ink-100 outline-none placeholder:text-ink-400 dark:text-ink-100"
              />
              <kbd className="hidden rounded border border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 px-1.5 py-0.5 font-mono text-[10px] text-ink-400 sm:block dark:border-ink-700 dark:bg-ink-800">
                esc
              </kbd>
            </div>
            <div ref={listRef} className="max-h-80 overflow-y-auto p-2">
              {results.length === 0 ? (
                <div className="flex flex-col items-center px-3 py-6 text-center">
                  <MiniBot pose="idle" size={44} />
                  <p className="mt-2 text-sm text-ink-400">
                    No matches — try another phrasing.
                  </p>
                </div>
              ) : (
                results.map((result, index) => {
                  const header = result.group !== lastGroup ? result.group : null;
                  lastGroup = result.group;
                  return (
                    <div key={result.id}>
                      {header && (
                        <p className="px-3 pb-1 pt-3 text-[11px] font-semibold uppercase tracking-wide text-ink-400">
                          {header}
                        </p>
                      )}
                      <button
                        type="button"
                        data-index={index}
                        onMouseMove={() => setActive(index)}
                        onClick={() => go(result)}
                        className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left transition ${
                          index === active
                            ? "bg-brand-50 text-ink-950 dark:bg-ink-800 dark:text-white"
                            : "text-ink-700 dark:text-ink-300"
                        }`}
                      >
                        {result.group === "Agents" ? (
                          <Sparkles className="h-4 w-4 shrink-0 text-brand-600" />
                        ) : (
                          <Search className="h-4 w-4 shrink-0 text-ink-400" />
                        )}
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-sm font-medium">{result.label}</span>
                          {result.sublabel && (
                            <span className="block truncate text-xs text-ink-400">
                              {result.sublabel}
                            </span>
                          )}
                        </span>
                        {index === active && (
                          <CornerDownLeft className="h-3.5 w-3.5 shrink-0 text-ink-400" />
                        )}
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
