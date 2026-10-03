"use client";

import { useEffect, useRef, useState } from "react";

export function OutputBlock({ output }: { output: string }) {
  const [shown, setShown] = useState<string | null>(null);
  const timer = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (timer.current) window.clearInterval(timer.current);
    };
  }, []);

  function replay() {
    const lines = output.split("\n");
    let index = 0;
    if (timer.current) window.clearInterval(timer.current);
    setShown("");
    const step = Math.max(1, Math.ceil(lines.length / 60));
    timer.current = window.setInterval(() => {
      index += step;
      if (index >= lines.length) {
        if (timer.current) window.clearInterval(timer.current);
        setShown(output);
      } else {
        setShown(lines.slice(0, index).join("\n"));
      }
    }, 40);
  }

  return (
    <div className="mt-3">
      <div className="flex justify-end">
        <button
          type="button"
          onClick={replay}
          className="mb-1.5 rounded-lg border border-ink-200 dark:border-ink-700 px-2.5 py-1 text-[11px] font-medium text-ink-500 dark:text-ink-400 hover:border-brand-400 hover:text-brand-700 dark:hover:text-brand-300"
        >
          ↻ Replay
        </button>
      </div>
      <pre className="max-h-[420px] overflow-auto whitespace-pre-wrap rounded-lg bg-ink-950 p-4 font-mono text-[13px] leading-6 text-emerald-100">
        {shown ?? output}
        {shown !== null && shown !== output && <span className="animate-pulse">▍</span>}
      </pre>
    </div>
  );
}
