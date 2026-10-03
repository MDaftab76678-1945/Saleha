"use client";

import React, { useEffect, useRef, useState } from "react";
import { Check, ChevronDown, ChevronRight, Copy, Pencil, RotateCcw, Trash2 } from "lucide-react";
import type { Chat, Message } from "./chats";
import { Composer, ComposerProps } from "./Composer";
import { CodeBlock, ErrorNote, FONT, IconButton, Mark, Menu, MenuItem, RichText, SERIF, timeAgo, useTheme } from "./ui";

const VERDICT: Record<string, { tone: "ok" | "bad" | "warn"; label: string; note: string }> = {
  FIXED: { tone: "ok", label: "Fixed and proven", note: "The change is in your working tree. Review it, then commit." },
  FIXED_UNPROVEN: { tone: "warn", label: "Fixed, not proven", note: "The tests pass, but the proof could not run. The change is kept for you to check." },
  NOT_FIXED: { tone: "bad", label: "Not fixed", note: "No change could be proven, so everything Saleha tried was taken back out." },
  ALREADY_PASSING: { tone: "ok", label: "Already passing", note: "The tests pass. There is nothing to fix." },
  FLAKY: { tone: "warn", label: "Flaky tests", note: "The failure did not repeat on a re-run, so nothing was changed." },
  CANNOT_RUN: { tone: "bad", label: "Could not run", note: "" },
};

function Elapsed({ since }: { since: number }) {
  const [, tick] = useState(0);
  useEffect(() => { const id = setInterval(() => tick((n) => n + 1), 1000); return () => clearInterval(id); }, []);
  return <>{Math.max(0, Math.round((Date.now() - since) / 1000))}s</>;
}

/** A dim line that opens to show detail, like "Ran a command ›". */
function Disclosure({ label, children, defaultOpen = false }: { label: React.ReactNode; children: React.ReactNode; defaultOpen?: boolean }) {
  const t = useTheme();
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div style={{ margin: "2px 0 14px" }}>
      <button type="button" onClick={() => setOpen(!open)}
        style={{ border: "none", background: "transparent", padding: 0, color: t.textDim, fontFamily: FONT, fontSize: 14.5,
          display: "inline-flex", alignItems: "center", gap: 4, cursor: "pointer" }}>
        {label} {open ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
      </button>
      {open && <div style={{ marginTop: 10 }}>{children}</div>}
    </div>
  );
}

function CheckList({ m }: { m: Message }) {
  const t = useTheme();
  return (
    <div style={{ border: `1px solid ${t.border}`, borderRadius: 10, overflow: "hidden" }}>
      {(m.checks || []).map((c, i) => {
        const s = c.status.toUpperCase();
        return (
          <div key={i} style={{ display: "flex", gap: 10, padding: "8px 14px", borderTop: i ? `1px solid ${t.border}` : "none", fontSize: 13.5, fontFamily: FONT }}>
            <span style={{ color: s === "PASS" ? t.ok : s === "FAIL" ? t.bad : t.textFaint, fontWeight: 700, width: 12 }}>{s === "PASS" ? "✓" : s === "FAIL" ? "✕" : "–"}</span>
            <span style={{ color: t.text }}>{c.name}</span>
            {c.detail && <span style={{ color: t.textDim }}>— {c.detail}</span>}
          </div>
        );
      })}
    </div>
  );
}

function checkSummary(m: Message): string {
  const checks = m.checks || [];
  const passed = checks.filter((c) => c.status.toUpperCase() === "PASS").length;
  const failed = checks.filter((c) => c.status.toUpperCase() === "FAIL").length;
  if (m.verified === null || m.verified === undefined) return "Prose answer, nothing to check by program";
  const n = (k: number) => `${k} check${k === 1 ? "" : "s"}`;
  if (failed) return `Checked by program: ${n(failed)} failed, ${passed} passed`;
  return `Checked by program: ${passed === 1 ? "1 check passed" : `all ${n(passed)} passed`}`;
}

function Actions({ m, onRetry }: { m: Message; onRetry?: () => void }) {
  const t = useTheme();
  const [copied, setCopied] = useState(false);
  const copy = async () => { try { await navigator.clipboard.writeText(m.text); setCopied(true); setTimeout(() => setCopied(false), 1400); } catch { /* blocked */ } };
  const meta = [m.agentName, m.model, m.seconds !== undefined ? `${m.seconds}s` : "", timeAgo(m.at)].filter(Boolean).join(" · ");
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 2, marginTop: 2, marginLeft: -6 }}>
      {m.text && <IconButton title={copied ? "Copied" : "Copy"} size={30} onClick={copy}>{copied ? <Check size={15} /> : <Copy size={15} strokeWidth={1.8} />}</IconButton>}
      {onRetry && <IconButton title="Retry" size={30} onClick={onRetry}><RotateCcw size={15} strokeWidth={1.8} /></IconButton>}
      <span style={{ fontSize: 12.5, color: t.textFaint, marginLeft: 8, fontFamily: FONT }}>{meta}</span>
    </div>
  );
}

function FixAnswer({ m }: { m: Message }) {
  const t = useTheme();
  const job = m.fix;
  const res = job?.result;
  const events = job?.events || [];
  const last = events[events.length - 1];
  const v = res ? VERDICT[res.verdict] || { tone: "warn" as const, label: res.verdict, note: "" } : null;
  const color = v ? (v.tone === "ok" ? t.ok : v.tone === "bad" ? t.bad : t.warn) : t.text;
  return (
    <div>
      {m.status === "pending" && (
        <div style={{ display: "flex", alignItems: "center", gap: 10, color: t.textDim, fontSize: 15, marginBottom: 12, fontFamily: FONT }}>
          <Mark size={22} busy /> {last ? last.message || last.stage : "Starting the test run"}… <Elapsed since={m.at} />
        </div>
      )}
      {events.length > 0 && (
        <Disclosure label={`${m.status === "pending" ? "Working" : "Worked"} through ${events.length} step${events.length === 1 ? "" : "s"}`}>
          <div style={{ fontFamily: "'JetBrains Mono', Consolas, monospace", fontSize: 12.5, lineHeight: 1.7, color: t.textDim,
            border: `1px solid ${t.border}`, borderRadius: 10, padding: "10px 14px", maxHeight: 280, overflowY: "auto" }}>
            {events.map((e, i) => <div key={i}><span style={{ color: t.textFaint }}>{e.t.toFixed(1)}s</span> {e.stage}{e.message ? ` — ${e.message}` : ""}</div>)}
          </div>
        </Disclosure>
      )}
      {job?.status === "error" && <ErrorNote message={job.error} />}
      {res && v && (
        <>
          <div style={{ fontFamily: SERIF, fontSize: 22, fontWeight: 500, color, marginBottom: 6 }}>{v.label}</div>
          <div style={{ fontFamily: SERIF, fontSize: 17.5, lineHeight: 1.6, color: t.text, marginBottom: 14 }}>
            {v.note || res.reason}
            {v.note && res.reason && res.verdict !== "FIXED" && <div style={{ color: t.textDim, fontSize: 16, marginTop: 6 }}>{res.reason}</div>}
          </div>
          {res.changed_files.length > 0 && (
            <div style={{ fontSize: 14, color: t.textDim, marginBottom: 10, fontFamily: FONT }}>Changed: {res.changed_files.join(", ")}</div>
          )}
          {res.diff && <div style={{ marginBottom: 14 }}><CodeBlock code={res.diff} title="The change (diff)" /></div>}
          {res.receipt_markdown && (
            <Disclosure label="Proof receipt">
              <CodeBlock code={res.receipt_markdown} title="receipt" />
            </Disclosure>
          )}
        </>
      )}
    </div>
  );
}

function AssistantMessage({ m, onRetry }: { m: Message; onRetry?: () => void }) {
  const t = useTheme();
  if (m.kind === "fix") {
    return (
      <div>
        <FixAnswer m={m} />
        {m.status === "error" && m.error && <ErrorNote message={m.error} />}
        {m.status !== "pending" && <Actions m={m} onRetry={onRetry} />}
      </div>
    );
  }
  if (m.status === "pending") {
    return (
      <div style={{ display: "flex", alignItems: "center", gap: 10, color: t.textDim, fontSize: 15, fontFamily: FONT }}>
        <Mark size={22} busy /> {m.kind === "team" ? "The team is planning, writing and testing" : `${m.agentName || "Saleha"} is thinking`}… <Elapsed since={m.at} />
      </div>
    );
  }
  return (
    <div>
      {m.status === "done" && m.kind === "agent" && (m.checks || []).length > 0 && (
        <Disclosure label={<span style={{ color: m.verified === false ? t.bad : t.textDim }}>{checkSummary(m)}</span>}>
          <CheckList m={m} />
        </Disclosure>
      )}
      {m.text && <RichText text={m.text} />}
      {m.status === "error" && <div style={{ marginBottom: 8 }}><ErrorNote message={m.error || "No answer."} /></div>}
      <Actions m={m} onRetry={onRetry} />
    </div>
  );
}

export function ChatView({ chat, composer, onRetry, onRename, onDelete }: {
  chat: Chat; composer: ComposerProps; onRetry: (assistantId: string) => void;
  onRename: (title: string) => void; onDelete: () => void;
}) {
  const t = useTheme();
  const end = useRef<HTMLDivElement | null>(null);
  const [menu, setMenu] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [title, setTitle] = useState(chat.title);
  const lastLen = chat.messages.length;
  const lastStatus = chat.messages[lastLen - 1]?.status;

  useEffect(() => { setTitle(chat.title); }, [chat.title]);
  useEffect(() => { end.current?.scrollIntoView({ block: "end", behavior: "smooth" }); }, [chat.id, lastLen, lastStatus]);

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <header style={{ height: 52, flex: "none", display: "flex", alignItems: "center", padding: "0 20px", position: "relative" }}>
        {renaming ? (
          <input autoFocus value={title} onChange={(e) => setTitle(e.target.value)}
            onBlur={() => { setRenaming(false); if (title.trim()) onRename(title.trim()); }}
            onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); if (e.key === "Escape") { setTitle(chat.title); setRenaming(false); } }}
            style={{ fontSize: 15, fontFamily: FONT, color: t.text, background: t.surface, border: `1px solid ${t.borderStrong}`, borderRadius: 8, padding: "5px 10px", width: 420 }} />
        ) : (
          <button type="button" onClick={() => setMenu(!menu)}
            style={{ display: "inline-flex", alignItems: "center", gap: 6, border: "none", background: menu ? t.hover : "transparent", color: t.text,
              fontFamily: FONT, fontSize: 15, padding: "6px 10px", borderRadius: 8, cursor: "pointer", maxWidth: 560 }}>
            <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{chat.title}</span>
            <ChevronDown size={16} strokeWidth={1.8} style={{ color: t.textDim, flex: "none" }} />
          </button>
        )}
        <Menu open={menu} onClose={() => setMenu(false)} style={{ left: 20, top: 46 }}>
          <MenuItem onClick={() => { setMenu(false); setRenaming(true); }}><span style={{ display: "inline-flex", gap: 8, alignItems: "center" }}><Pencil size={14} /> Rename</span></MenuItem>
          <MenuItem danger onClick={() => { setMenu(false); onDelete(); }}><span style={{ display: "inline-flex", gap: 8, alignItems: "center" }}><Trash2 size={14} /> Delete</span></MenuItem>
        </Menu>
      </header>

      <div style={{ flex: 1, overflowY: "auto" }}>
        <div style={{ maxWidth: 780, margin: "0 auto", padding: "24px 32px 32px" }}>
          {chat.messages.map((m) => (
            <div key={m.id} style={{ marginBottom: 28 }}>
              {m.role === "user" ? (
                <div style={{ display: "flex", justifyContent: "flex-end" }}>
                  <div style={{ maxWidth: "85%", background: t.bubble, color: t.text, borderRadius: 16, padding: "12px 18px",
                    fontSize: 16, lineHeight: 1.55, whiteSpace: "pre-wrap", wordBreak: "break-word", fontFamily: m.text.match(/^[A-Za-z]:\\|^\//) ? "'JetBrains Mono', Consolas, monospace" : FONT }}>
                    {m.text}
                  </div>
                </div>
              ) : (
                <AssistantMessage m={m} onRetry={m.status !== "pending" ? () => onRetry(m.id) : undefined} />
              )}
            </div>
          ))}
          {lastStatus !== "pending" && chat.messages.length > 0 && <Mark size={26} />}
          <div ref={end} />
        </div>
      </div>

      <div style={{ flex: "none", padding: "0 24px 14px" }}>
        <div style={{ maxWidth: 780, margin: "0 auto" }}>
          <Composer {...composer} />
        </div>
      </div>
    </div>
  );
}
