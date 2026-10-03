"use client";

import { useRef, useState } from "react";
import { Play, Workflow, CheckCircle2, Ban } from "lucide-react";
import { cn } from "@/lib/utils";

type ComposeAgent = {
  slug: string;
  name: string;
  tagline: string;
  pricing: string;
};

type StepState = {
  slug: string;
  name: string;
  lines: string[];
  done: boolean;
  skipped: boolean;
  durationMs: number | null;
};

type SpendState = {
  budgetCents: number;
  settledCents: number;
  status: "OPEN" | "SETTLED" | "EXHAUSTED";
};

type Event =
  | { type: "step-start"; index: number; slug: string; name: string }
  | { type: "step-line"; index: number; line: string }
  | { type: "step-done"; index: number; durationMs: number; skipped: boolean }
  | {
      type: "spend";
      sessionId: string;
      budgetCents: number;
      settledCents: number;
      status: SpendState["status"];
    }
  | { type: "done" }
  | { type: "error"; message: string };

export function ComposeRunner({ agents }: { agents: ComposeAgent[] }) {
  const [seed, setSeed] = useState("");
  const [mode, setMode] = useState<"sequential" | "parallel">("sequential");
  const [fanIn, setFanIn] = useState(false);
  const [synthesizer, setSynthesizer] = useState<string>(
    () => agents[1]?.slug ?? agents[0]?.slug ?? ""
  );
  const [instructions, setInstructions] = useState<string[]>(() =>
    agents.map(() => "")
  );
  const [steps, setSteps] = useState<StepState[]>(() =>
    agents.map((agent) => ({
      slug: agent.slug,
      name: agent.name,
      lines: [],
      done: false,
      skipped: false,
      durationMs: null,
    }))
  );
  const [status, setStatus] = useState<"idle" | "running" | "done" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  const [budget, setBudget] = useState("");
  const [spend, setSpend] = useState<SpendState | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const apply = (event: Event) => {
    if (event.type === "step-start") {
      setSteps((prev) => {
        if (event.index < prev.length) {
          return prev.map((step, index) =>
            index === event.index
              ? { ...step, lines: [...step.lines, `▶ running ${event.name}…`] }
              : step
          );
        }
        return [
          ...prev,
          {
            slug: event.slug,
            name: event.name,
            lines: [`▶ running ${event.name}…`],
            done: false,
            skipped: false,
            durationMs: null,
          },
        ];
      });
    } else if (event.type === "step-line") {
      setSteps((prev) =>
        prev.map((step, index) =>
          index === event.index ? { ...step, lines: [...step.lines, event.line] } : step
        )
      );
    } else if (event.type === "step-done") {
      setSteps((prev) =>
        prev.map((step, index) =>
          index === event.index
            ? {
                ...step,
                done: true,
                skipped: event.skipped,
                durationMs: event.durationMs,
              }
            : step
        )
      );
    } else if (event.type === "spend") {
      setSpend({
        budgetCents: event.budgetCents,
        settledCents: event.settledCents,
        status: event.status,
      });
    } else if (event.type === "done") {
      setStatus("done");
    } else if (event.type === "error") {
      setStatus("error");
      setError(event.message);
    }
  };

  const run = async () => {
    if (status === "running") {
      abortRef.current?.abort();
      return;
    }
    setStatus("running");
    setError(null);
    setSpend(null);
    setSteps(
      agents.map((agent) => ({
        slug: agent.slug,
        name: agent.name,
        lines: [],
        done: false,
        skipped: false,
        durationMs: null,
      }))
    );

    const controller = new AbortController();
    abortRef.current = controller;

    const budgetValue = Number.parseFloat(budget.replace(/[^0-9.]/g, ""));
    const budgetCents =
      Number.isFinite(budgetValue) && budgetValue > 0
        ? Math.round(budgetValue * 100)
        : undefined;

    try {
      const response = await fetch("/api/compose/run", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          agents: agents.map((a) => a.slug),
          seed,
          instructions,
          mode,
          fanIn,
          synthesizer,
          budgetCents,
        }),
        signal: controller.signal,
      });

      if (!response.ok || !response.body) {
        const data = (await response.json().catch(() => null)) as { error?: string } | null;
        setStatus("error");
        setError(data?.error ?? `Request failed (${response.status})`);
        return;
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split("\n");
        buffer = parts.pop() ?? "";
        for (const part of parts) {
          if (!part.trim()) continue;
          apply(JSON.parse(part) as Event);
        }
      }
      setStatus((prev) => (prev === "error" ? prev : "done"));
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setStatus("error");
        setError((err as Error).message);
      }
    }
  };

  return (
    <div className="space-y-5">
      <div className="rounded-2xl border border-ink-200 bg-white p-5 dark:border-ink-700 dark:bg-ink-900">
        <label
          htmlFor="compose-seed"
          className="text-sm font-semibold text-ink-900 dark:text-ink-100"
        >
          Pipeline task
        </label>
        <p className="mt-0.5 text-xs text-ink-500 dark:text-ink-400">
          {mode === "parallel"
            ? fanIn
              ? `Every agent receives this task at the same time — ${agents.find((a) => a.slug === synthesizer)?.name ?? "the synthesizer"} merges the results at the end.`
              : "Every agent receives this task at the same time — outputs land side by side."
            : "The first agent receives this task; every later agent receives the previous output as context."}
        </p>
        <textarea
          id="compose-seed"
          value={seed}
          onChange={(event) => setSeed(event.target.value)}
          rows={3}
          placeholder="e.g. Reconcile last month's payments and draft a summary for finance."
          className="mt-3 w-full rounded-xl border border-ink-300 bg-white px-3.5 py-2.5 text-sm text-ink-900 placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/30 dark:border-ink-600 dark:bg-ink-950 dark:text-white"
        />

        <div className="mt-4 space-y-3">
          {agents.map((agent, index) => (
            <div
              key={agent.slug}
              className="flex flex-col gap-1.5 rounded-xl border border-ink-100 bg-ink-50 px-3.5 py-2.5 sm:flex-row sm:items-center sm:gap-3 dark:border-ink-800 dark:bg-ink-950"
            >
              <span className="flex items-center gap-2 text-xs font-semibold text-ink-700 dark:text-ink-200">
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-brand-600 text-[10px] font-bold text-white">
                  {index + 1}
                </span>
                {agent.name}
              </span>
              <input
                value={instructions[index] ?? ""}
                onChange={(event) =>
                  setInstructions((prev) =>
                    prev.map((item, i) => (i === index ? event.target.value : item))
                  )
                }
                placeholder="Step instruction (optional)"
                className="min-w-0 flex-1 rounded-lg border border-ink-200 bg-white px-3 py-1.5 text-xs text-ink-900 placeholder:text-ink-400 focus:border-brand-500 focus:outline-none dark:border-ink-700 dark:bg-ink-900 dark:text-white"
              />
            </div>
          ))}
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2">
          <span className="text-xs font-semibold text-ink-700 dark:text-ink-200">Mode</span>
          <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-ink-600 dark:text-ink-300">
            <input
              type="radio"
              name="compose-mode"
              value="sequential"
              checked={mode === "sequential"}
              onChange={() => setMode("sequential")}
              className="accent-brand-600"
            />
            Sequential chain — output feeds the next step
          </label>
          <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-ink-600 dark:text-ink-300">
            <input
              type="radio"
              name="compose-mode"
              value="parallel"
              checked={mode === "parallel"}
              onChange={() => setMode("parallel")}
              className="accent-brand-600"
            />
            Parallel fan-out — same task to every agent at once
          </label>
        </div>

        {mode === "parallel" && (
          <div className="mt-3 flex flex-wrap items-center gap-3 rounded-xl border border-ink-100 bg-ink-50 px-3.5 py-2.5 dark:border-ink-800 dark:bg-ink-950">
            <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-ink-700 dark:text-ink-200">
              <input
                type="checkbox"
                checked={fanIn}
                onChange={(event) => setFanIn(event.target.checked)}
                className="accent-brand-600"
              />
              Fan-in — merge all outputs in a final step
            </label>
            {fanIn && (
              <label className="flex items-center gap-2 text-xs text-ink-600 dark:text-ink-300">
                Merge with
                <select
                  value={synthesizer}
                  onChange={(event) => setSynthesizer(event.target.value)}
                  className="rounded-lg border border-ink-200 bg-white px-2 py-1 text-xs dark:border-ink-700 dark:bg-ink-900 dark:text-white"
                >
                  {agents.map((agent) => (
                    <option key={agent.slug} value={agent.slug}>
                      {agent.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
        )}

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <label
            htmlFor="compose-budget"
            className="inline-flex items-center gap-2 text-xs font-semibold text-ink-200 dark:text-ink-300"
          >
            Budget (USD)
            <input
              id="compose-budget"
              inputMode="decimal"
              value={budget}
              onChange={(event) => setBudget(event.target.value)}
              placeholder="unset = unlimited"
              className="w-36 rounded-lg border border-ink-200 bg-white px-2.5 py-1.5 text-xs font-normal text-ink-900 placeholder:text-ink-400 focus:border-brand-500 focus:outline-none dark:border-ink-700 dark:bg-ink-900 dark:text-white"
            />
          </label>
          <button
            type="button"
            onClick={run}
            disabled={!seed.trim() || status === "running"}
            className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Play className="h-4 w-4" />
            {status === "running" ? "Running pipeline…" : "Run pipeline"}
          </button>
          {spend && (
            <span
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold",
                spend.status === "EXHAUSTED"
                  ? "border-amber-300 bg-amber-50 text-amber-700 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-300"
                  : "border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300"
              )}
            >
              Tab: ${(spend.settledCents / 100).toFixed(2)} of $
              {(spend.budgetCents / 100).toFixed(2)}
              {spend.status === "EXHAUSTED"
                ? " · exhausted"
                : spend.status === "SETTLED"
                  ? " · settled"
                  : ""}
            </span>
          )}
          <span className="text-xs text-ink-400">
            {agents.length} agents · runs count against your playground trial
          </span>
          {error && <span className="text-xs font-medium text-red-600">{error}</span>}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {steps.map((step, index) => (
          <div
            key={step.slug}
            className={cn(
              "rounded-2xl border bg-white dark:bg-ink-900",
              step.done && !step.skipped
                ? "border-emerald-300 dark:border-emerald-500/40"
                : step.skipped
                  ? "border-amber-300 dark:border-amber-500/40"
                  : "border-ink-200 dark:border-ink-700"
            )}
          >
            <div className="flex items-center justify-between border-b border-ink-100 px-4 py-3 dark:border-ink-800">
              <span className="flex items-center gap-2 text-sm font-semibold text-ink-900 dark:text-ink-100">
                <Workflow className="h-4 w-4 text-brand-600" />
                {index + 1}. {step.name}
              </span>
              {step.skipped ? (
                <span className="inline-flex items-center gap-1 text-xs font-medium text-amber-700">
                  <Ban className="h-3.5 w-3.5" /> skipped
                </span>
              ) : step.done ? (
                <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700">
                  <CheckCircle2 className="h-3.5 w-3.5" /> {step.durationMs}ms
                </span>
              ) : null}
            </div>
            <pre className="max-h-64 overflow-auto whitespace-pre-wrap px-4 py-3 font-mono text-[11px] leading-5 text-ink-600 dark:text-ink-300">
              {step.lines.length > 0
                ? step.lines.join("\n")
                : "Waiting for pipeline…"}
            </pre>
          </div>
        ))}
      </div>
    </div>
  );
}
