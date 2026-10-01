"use client";

import React, { useEffect, useRef, useState } from "react";
import { ArrowUp, Bot, Hammer, ShieldCheck, Wrench } from "lucide-react";
import { AgentInfo, getJSON } from "./api";
import type { Route, ViewContext } from "./Studio";
import { ErrorNote, FONT, SERIF, useTheme } from "./ui";

const TEAM = "__team__";

export function HomeView({ ctx, go }: { ctx: ViewContext; go: (r: Route) => void }) {
  const t = useTheme();
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [target, setTarget] = useState(TEAM);
  const [text, setText] = useState("");
  const box = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    if (!ctx.connected) return;
    getJSON<{ profiles: AgentInfo[] }>(ctx.connection, "/api/agents").then((d) => setAgents(d.profiles || [])).catch(() => setAgents([]));
  }, [ctx.connected, ctx.connection]);

  const submit = () => {
    const task = text.trim();
    if (!task || !ctx.connected) return;
    if (target === TEAM) go({ name: "team", goal: task });
    else {
      const agent = agents.find((a) => a.id === target);
      if (agent) go({ name: "agent", agent, task });
    }
  };

  const pickAgent = (...words: string[]) =>
    agents.find((a) => words.some((w) => a.name.toLowerCase().includes(w)));

  const prefill = (prompt: string, agent?: AgentInfo) => {
    setTarget(agent ? agent.id : TEAM);
    setText(prompt);
    setTimeout(() => { box.current?.focus(); box.current?.setSelectionRange(prompt.length, prompt.length); }, 0);
  };

  const cards = [
    { icon: Wrench, title: "Fix failing tests", desc: "Point at a repository. A fix is kept only when your tests prove it.", run: () => go({ name: "fix" }) },
    { icon: Bot, title: "Ask an expert agent", desc: `${agents.length || "Specialist"} agents — architecture, security, data, DevOps and more.`, run: () => go({ name: "agents" }) },
    { icon: ShieldCheck, title: "Review code", desc: "Paste code or a diff for a security and quality review.",
      run: () => prefill("Review this code for security and quality issues:\n\n", pickAgent("security", "compliance")) },
    { icon: Hammer, title: "Build something", desc: "The agent team plans, writes and checks code for a goal.",
      run: () => prefill("Build a Python function that ") },
  ];

  return (
    <div>
      <h1 style={{ margin: 0, textAlign: "center", fontFamily: SERIF, fontWeight: 400, fontSize: 44, letterSpacing: "-0.02em", color: t.textBright }}>
        What should we work on?
      </h1>
      <p style={{ margin: "10px 0 28px", textAlign: "center", fontSize: 15, color: t.textDim }}>
        Local AI agents for your code. A fix counts only when your tests prove it.
      </p>

      {!ctx.connected && (
        <div style={{ marginBottom: 14 }}>
          <ErrorNote message="Not connected to Saleha. Start it with `saleha serve`, or check the address in Settings." />
        </div>
      )}

      <div style={{ background: t.bgSurface, border: `1px solid ${t.borderSubtle}`, borderRadius: 16, padding: "14px 16px 12px",
        boxShadow: "0 1px 2px rgba(20,20,19,0.04), 0 12px 32px -18px rgba(20,20,19,0.25)" }}>
        <textarea ref={box} value={text} onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }}
          placeholder="Describe a task, paste an error, or ask a question"
          rows={3}
          style={{ width: "100%", border: "none", outline: "none", resize: "none", background: "transparent", color: t.textBright,
            fontSize: 16, lineHeight: 1.55, fontFamily: FONT }} />
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, marginTop: 6 }}>
          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: t.textDim }}>
            Send to
            <select value={target} onChange={(e) => setTarget(e.target.value)}
              style={{ height: 32, borderRadius: 8, border: `1px solid ${t.borderSubtle}`, background: t.bgElevated, color: t.textBright,
                padding: "0 8px", fontSize: 13, fontFamily: FONT, maxWidth: 300 }}>
              <option value={TEAM}>The agent team</option>
              {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </label>
          <button onClick={submit} disabled={!text.trim() || !ctx.connected} title="Send (Enter)"
            style={{ width: 36, height: 36, borderRadius: "50%", border: "none", display: "grid", placeItems: "center",
              cursor: text.trim() && ctx.connected ? "pointer" : "not-allowed",
              background: text.trim() && ctx.connected ? t.textBright : t.bgElevated, color: text.trim() && ctx.connected ? t.bgBase : t.textDim }}>
            <ArrowUp size={18} strokeWidth={2} />
          </button>
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 12, marginTop: 18 }}>
        {cards.map((c) => (
          <button key={c.title} onClick={c.run}
            style={{ display: "flex", gap: 12, alignItems: "flex-start", textAlign: "left", padding: "14px 16px", borderRadius: 14,
              border: `1px solid ${t.borderSubtle}`, background: t.bgSurface, cursor: "pointer", fontFamily: FONT, color: t.textMain }}>
            <span style={{ width: 32, height: 32, flex: "none", borderRadius: 9, background: t.bgElevated, color: t.textBright, display: "grid", placeItems: "center" }}>
              <c.icon size={17} strokeWidth={1.75} />
            </span>
            <span>
              <span style={{ display: "block", fontSize: 14.5, fontWeight: 600, color: t.textBright }}>{c.title}</span>
              <span style={{ display: "block", fontSize: 13, marginTop: 3, lineHeight: 1.45, color: t.textDim }}>{c.desc}</span>
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
