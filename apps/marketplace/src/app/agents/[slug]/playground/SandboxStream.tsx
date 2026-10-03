"use client";

import { useRef, useState } from "react";
import { Radio } from "lucide-react";

export function SandboxStream({ slug, maxInput }: { slug: string; maxInput: number }) {
  const [output, setOutput] = useState("");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const preRef = useRef<HTMLPreElement>(null);

  async function run() {
    const inputEl = document.querySelector<HTMLTextAreaElement>("#run textarea[name='input']");
    const input = (inputEl?.value ?? "").trim().slice(0, maxInput);
    if (!input) {
      setError("Enter an input before running a live stream.");
      return;
    }
    setError(null);
    setRunning(true);
    setOutput("");
    try {
      const res = await fetch(`/api/sandbox/${slug}/stream`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ input }),
      });
      if (!res.ok || !res.body) {
        const json = (await res.json().catch(() => null)) as { error?: string } | null;
        setError(json?.error ?? `Stream failed (${res.status}).`);
        setRunning(false);
        return;
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        const text = decoder.decode(value, { stream: true });
        setOutput((prev) => prev + text);
        if (preRef.current) preRef.current.scrollTop = preRef.current.scrollHeight;
      }
    } catch (cause) {
      setError(String(cause));
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="rounded-xl border border-ink-200 bg-white p-5 dark:border-ink-700 dark:bg-ink-900">
      <div className="flex items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-ink-900 dark:text-ink-100">
          <Radio className={`h-4 w-4 ${running ? "text-red-500" : "text-brand-600"}`} />
          Live stream
          {running && (
            <span className="ml-1 inline-flex items-center gap-1.5 rounded-full bg-red-50 px-2 py-0.5 text-[11px] font-medium text-red-600 dark:bg-red-500/15 dark:text-red-300">
              <span className="relative flex h-1.5 w-1.5">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-red-500 opacity-75" />
                <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-red-500" />
              </span>
              streaming
            </span>
          )}
        </h2>
        <button
          type="button"
          onClick={run}
          disabled={running}
          className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {running ? "Running…" : "Run live (streamed)"}
        </button>
      </div>

      {error && (
        <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300">
          {error}
        </p>
      )}

      <pre
        ref={preRef}
        className="mt-3 max-h-[360px] min-h-[80px] overflow-auto whitespace-pre-wrap rounded-lg bg-ink-950 p-4 font-mono text-[13px] leading-6 text-emerald-100"
      >
        {output || (
          <span className="text-ink-500">
            {running ? "booting…" : "Click “Run live” — output streams line-by-line from the sandbox with a real Docker isolation probe."}
          </span>
        )}
        {running && <span className="animate-pulse">▍</span>}
      </pre>
    </div>
  );
}
