"use client";

import React, { useMemo, useState } from "react";
import { Search, Users } from "lucide-react";
import type { AgentInfo } from "./api";
import { TEAM_ID } from "./Composer";
import { Button, ErrorNote, FONT, IconButton, inputStyle, SERIF, useTheme } from "./ui";

function AgentCard({ name, summary, foot, onClick, icon }: { name: string; summary: string; foot: string; onClick: () => void; icon?: React.ReactNode }) {
  const t = useTheme();
  const [hover, setHover] = useState(false);
  return (
    <button type="button" onClick={onClick} onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}
      style={{ textAlign: "left", display: "flex", flexDirection: "column", gap: 8, minHeight: 138, padding: "18px 20px",
        borderRadius: 14, border: `1px solid ${hover ? t.borderStrong : t.border}`, background: hover ? t.hover : "transparent",
        color: t.text, fontFamily: FONT, cursor: "pointer" }}>
      <span style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 15.5, fontWeight: 600 }}>{icon}{name}</span>
      <span style={{ fontSize: 13.5, color: t.textDim, lineHeight: 1.5, display: "-webkit-box", WebkitLineClamp: 2,
        WebkitBoxOrient: "vertical" as any, overflow: "hidden" }}>{summary}</span>
      <span style={{ marginTop: "auto", fontSize: 13, color: t.textFaint }}>{foot}</span>
    </button>
  );
}

/** Every agent Saleha has. Picking one starts a new chat with it. */
export function AgentsView({ agents, error, onPick }: { agents: AgentInfo[] | null; error: string; onPick: (id: string) => void }) {
  const t = useTheme();
  const [searching, setSearching] = useState(false);
  const [q, setQ] = useState("");
  const shown = useMemo(() => {
    const s = q.trim().toLowerCase();
    return (agents || []).filter((a) => !s || `${a.name} ${a.summary} ${a.goals.join(" ")}`.toLowerCase().includes(s));
  }, [agents, q]);

  return (
    <div style={{ maxWidth: 1040, margin: "0 auto", padding: "56px 40px 64px" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 36 }}>
        <h1 style={{ flex: 1, margin: 0, fontFamily: SERIF, fontWeight: 400, fontSize: 36, color: t.text }}>Agents</h1>
        {searching
          ? <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search agents" style={{ ...inputStyle(t), width: 260 }}
            onBlur={() => { if (!q) setSearching(false); }} />
          : <IconButton title="Search agents" size={36} onClick={() => setSearching(true)}><Search size={19} strokeWidth={1.8} /></IconButton>}
        <Button variant="primary" onClick={() => onPick(TEAM_ID)}>Start with the team</Button>
      </div>
      {error && <ErrorNote message={error} />}
      {agents === null && !error && <div style={{ color: t.textDim, fontSize: 15 }}>Loading agents…</div>}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))", gap: 14 }}>
        {!q && agents && (
          <AgentCard name="Saleha team" icon={<Users size={16} strokeWidth={1.8} style={{ color: t.accent }} />}
            summary="A planner, a programmer, a tester and a reviewer work on one goal together and hand back tested code."
            foot="Team · plan, write, test, review" onClick={() => onPick(TEAM_ID)} />
        )}
        {shown.map((a) => {
          const summary = a.summary || a.goals[0] || "";
          // The summary is often the first goal already; show the next one instead of repeating it.
          const focus = a.goals.find((g) => g !== summary) || "";
          return <AgentCard key={a.id} name={a.name} summary={summary} foot={focus ? `Also: ${focus}` : ""} onClick={() => onPick(a.id)} />;
        })}
      </div>
      {agents && q && shown.length === 0 && <div style={{ color: t.textDim, fontSize: 15, marginTop: 8 }}>No agent matches “{q}”.</div>}
    </div>
  );
}
