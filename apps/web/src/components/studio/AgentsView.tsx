"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { ArrowUp, Search } from "lucide-react";
import { AgentInfo, AgentResult, getJSON, postJSON } from "./api";
import type { Route, ViewContext } from "./Studio";
import { Badge, Card, Empty, ErrorNote, FONT, inputStyle, PageHeader, RichText, Section, Spinner, useTheme } from "./ui";

/** Every agent the backend has, searchable; opening one lets you use it. */
export function AgentsView({ ctx, go, back }: { ctx: ViewContext; go: (r: Route) => void; back?: () => void }) {
  const t = useTheme();
  const [agents, setAgents] = useState<AgentInfo[] | null>(null);
  const [error, setError] = useState("");
  const [q, setQ] = useState("");

  useEffect(() => {
    getJSON<{ profiles: AgentInfo[] }>(ctx.connection, "/api/agents")
      .then((d) => setAgents(d.profiles || []))
      .catch((e) => { setError(e.message); setAgents([]); });
  }, [ctx.connection]);

  const shown = useMemo(() => {
    const s = q.trim().toLowerCase();
    return (agents || []).filter((a) => !s || `${a.name} ${a.summary} ${a.goals.join(" ")}`.toLowerCase().includes(s));
  }, [agents, q]);

  return (
    <div>
      <PageHeader title="Agents" onBack={back}
        subtitle="Specialists you can hand a task to. Each answer is checked by program — code and config blocks must be valid — and the checks are shown with it." />
      <div style={{ position: "relative", marginBottom: 18 }}>
        <Search size={16} strokeWidth={1.75} style={{ position: "absolute", left: 12, top: 12, color: t.textDim }} />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search agents" style={{ ...inputStyle(t), paddingLeft: 36 }} />
      </div>
      {error && <ErrorNote message={error} />}
      {agents === null && <Spinner label="Loading agents…" />}
      {agents && !error && shown.length === 0 && <Empty title="No agents match" hint="Try another word." />}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))", gap: 12 }}>
        {shown.map((a) => (
          <Card key={a.id} onClick={() => go({ name: "agent", agent: a })} style={{ padding: "16px 16px 14px" }}>
            <div style={{ fontSize: 15, fontWeight: 600, color: t.textBright, lineHeight: 1.35 }}>{a.name}</div>
            <div style={{ fontSize: 13, color: t.textDim, marginTop: 6, lineHeight: 1.5, display: "-webkit-box", WebkitLineClamp: 3,
              WebkitBoxOrient: "vertical" as any, overflow: "hidden" }}>{a.summary || a.goals[0] || ""}</div>
            <div style={{ marginTop: 12, fontSize: 13, fontWeight: 600, color: t.accent }}>Use this agent →</div>
          </Card>
        ))}
      </div>
    </div>
  );
}

/** One agent: what it does, a box to give it a task, and its checked answer. */
export function AgentView({ ctx, agent, initialTask, back, onDone }: {
  ctx: ViewContext; agent: AgentInfo; initialTask?: string; back: () => void; onDone: () => void;
}) {
  const t = useTheme();
  const [task, setTask] = useState(initialTask || "");
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [result, setResult] = useState<AgentResult | null>(null);
  const [error, setError] = useState("");
  const autoRan = useRef(false);

  const run = async (text: string) => {
    if (!text.trim() || busy) return;
    setBusy(true); setError(""); setResult(null); setElapsed(0);
    const t0 = Date.now();
    const tick = setInterval(() => setElapsed(Math.round((Date.now() - t0) / 1000)), 1000);
    try {
      const r = await postJSON<AgentResult>(ctx.connection, "/api/agents/run", { agent: agent.id, task: text, model: ctx.model || undefined });
      setResult(r);
      onDone();
    } catch (e: any) {
      setError(e.message);
    } finally {
      clearInterval(tick);
      setBusy(false);
    }
  };

  useEffect(() => {
    if (initialTask && !autoRan.current) { autoRan.current = true; run(initialTask); }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const failed = (result?.checks || []).filter((c) => c.status.toUpperCase() === "FAIL");

  return (
    <div>
      <PageHeader title={agent.name} subtitle={agent.summary} onBack={back} />

      {agent.goals.length > 0 && (
        <Card style={{ padding: "14px 18px", marginBottom: 18 }}>
          <div style={{ fontSize: 12.5, fontWeight: 600, color: t.textDim, marginBottom: 8 }}>What it focuses on</div>
          <ul style={{ margin: 0, paddingLeft: 18, color: t.textMain, fontSize: 13.5, lineHeight: 1.6 }}>
            {agent.goals.map((g, i) => <li key={i}>{g}</li>)}
          </ul>
        </Card>
      )}

      <div style={{ background: t.bgSurface, border: `1px solid ${t.borderSubtle}`, borderRadius: 14, padding: "12px 14px" }}>
        <textarea value={task} onChange={(e) => setTask(e.target.value)} rows={3} placeholder={`Give ${agent.name} a task`}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); run(task); } }}
          style={{ width: "100%", border: "none", outline: "none", resize: "vertical", background: "transparent", color: t.textBright, fontSize: 15, lineHeight: 1.55, fontFamily: FONT }} />
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 4 }}>
          <span style={{ fontSize: 12.5, color: t.textDim }}>Model: {ctx.model || "Saleha's default"}</span>
          <button onClick={() => run(task)} disabled={!task.trim() || busy || !ctx.connected} title="Run (Enter)"
            style={{ width: 34, height: 34, borderRadius: "50%", border: "none", display: "grid", placeItems: "center",
              cursor: task.trim() && !busy ? "pointer" : "not-allowed",
              background: task.trim() && !busy && ctx.connected ? t.textBright : t.bgElevated, color: task.trim() && !busy && ctx.connected ? t.bgBase : t.textDim }}>
            <ArrowUp size={17} strokeWidth={2} />
          </button>
        </div>
      </div>

      {busy && <div style={{ marginTop: 18 }}><Spinner label={`${agent.name} is working… ${elapsed}s`} /></div>}
      {error && <div style={{ marginTop: 18 }}><ErrorNote message={error} /></div>}

      {result && (
        <>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 22 }}>
            {!result.success && <Badge tone="bad">No answer</Badge>}
            {result.success && result.verified === true && <Badge tone="ok">All checks passed</Badge>}
            {result.success && result.verified === false && <Badge tone="bad">{failed.length} check(s) failed</Badge>}
            {result.success && result.verified === null && <Badge>Prose only — nothing to check</Badge>}
            {result.model_used && <Badge>{result.model_used}</Badge>}
            <Badge>{result.seconds}s</Badge>
          </div>
          {result.error && <div style={{ marginTop: 12 }}><ErrorNote message={result.error} /></div>}
          {result.content && <Section title="Answer"><RichText text={result.content} /></Section>}
          {result.checks.length > 0 && (
            <Section title="Checks">
              <Card>
                {result.checks.map((c, i) => (
                  <div key={i} style={{ display: "flex", gap: 10, padding: "9px 16px", borderTop: i ? `1px solid ${t.borderSubtle}` : "none", fontSize: 13.5 }}>
                    <span style={{ color: c.status.toUpperCase() === "PASS" ? t.accentGreen : c.status.toUpperCase() === "FAIL" ? t.accentRed : t.textDim, fontWeight: 700 }}>
                      {c.status.toUpperCase() === "PASS" ? "✓" : c.status.toUpperCase() === "FAIL" ? "✕" : "–"}
                    </span>
                    <span style={{ color: t.textBright }}>{c.name}</span>
                    {c.detail && <span style={{ color: t.textDim }}>— {c.detail}</span>}
                  </div>
                ))}
              </Card>
            </Section>
          )}
        </>
      )}
    </div>
  );
}
