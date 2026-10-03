"use client";

import { useEffect, useState } from "react";

const lines = [
  "$ saleha install ledger-lock",
  "▸ sandbox up · ledger-lock v2.4.1 (isolated, network-restricted)",
  "▸ manifest verified · 14 tools · 3 skills · 1 MCP server",
  "▸ risk report ready · score 18 (LOW)",
  "✓ installed — run `saleha run ledger-lock`",
];

export function HeroTerminal() {
  const [visible, setVisible] = useState<string[]>([]);
  const [typing, setTyping] = useState("");

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      timer = setTimeout(() => {
        if (!cancelled) setVisible(lines);
      }, 0);
      return () => {
        cancelled = true;
        if (timer) clearTimeout(timer);
      };
    }

    let lineIndex = 0;
    let charIndex = 0;

    const step = () => {
      if (cancelled) return;
      const line = lines[lineIndex];

      if (!line) {
        timer = setTimeout(() => {
          if (cancelled) return;
          setVisible([]);
          setTyping("");
          lineIndex = 0;
          charIndex = 0;
          timer = setTimeout(step, 500);
        }, 3200);
        return;
      }

      charIndex += 1;
      setTyping(line.slice(0, charIndex));

      if (charIndex >= line.length) {
        const completed = line;
        setVisible((prev) => [...prev, completed]);
        setTyping("");
        lineIndex += 1;
        charIndex = 0;
        timer = setTimeout(step, 450);
      } else {
        const jitter = line.charCodeAt(Math.max(0, charIndex - 1)) % 22;
        timer = setTimeout(step, 12 + jitter);
      }
    };

    timer = setTimeout(step, 700);
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, []);

  return (
    <div
      className="anim-fade-up anim-delay-700 mx-auto mt-10 w-full max-w-xl overflow-hidden rounded-xl border border-ink-700/80 bg-ink-950/95 text-left shadow-2xl shadow-brand-900/30"
      aria-hidden
    >
      <div className="flex items-center gap-1.5 border-b border-ink-800 bg-ink-900/80 px-4 py-2.5">
        <span className="h-2.5 w-2.5 rounded-full bg-red-400/80" />
        <span className="h-2.5 w-2.5 rounded-full bg-amber-400/80" />
        <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/80" />
        <span className="ml-2 font-mono text-[11px] text-ink-500">saleha — sandbox</span>
      </div>
      <pre className="min-h-[148px] whitespace-pre-wrap px-4 py-3.5 font-mono text-[12.5px] leading-6 text-emerald-200">
        {visible.map((line) => (
          <span key={line} className="block">
            {line}
          </span>
        ))}
        {typing && (
          <span className="block">
            {typing}
            <span className="ml-0.5 inline-block h-3.5 w-[7px] translate-y-0.5 animate-pulse bg-emerald-400" />
          </span>
        )}
        {visible.length === 0 && !typing && <span className="text-ink-500">booting…</span>}
      </pre>
    </div>
  );
}
