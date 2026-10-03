"use client";

import React, { useEffect, useRef, useState } from "react";
import { ArrowUp, Bot, ChevronDown, FolderOpen, MessageSquare, Plus, Wrench } from "lucide-react";
import type { AgentInfo } from "./api";
import type { Mode } from "./chats";
import { FONT, IconButton, Menu, MenuItem, useTheme } from "./ui";

export const TEAM_ID = "__team__";

export interface ComposerProps {
  value: string;
  setValue: (v: string) => void;
  onSend: () => void;
  mode: Mode;
  setMode: (m: Mode) => void;
  agents: AgentInfo[];
  agentId: string;
  setAgentId: (id: string) => void;
  models: string[];
  model: string;
  setModel: (m: string) => void;
  variant: "home" | "thread";
  disabled?: boolean;
  busy?: boolean;
  onBrowseAgents?: () => void;
  pickFolder?: () => Promise<string | null>;
  focusKey?: unknown;
}

export function agentLabel(agents: AgentInfo[], id: string): string {
  if (id === TEAM_ID) return "Saleha team";
  return agents.find((a) => a.id === id)?.name || "Senior Software Engineer";
}

function Picker({ label, children, open, setOpen, up }: {
  label: string; children: React.ReactNode; open: boolean; setOpen: (v: boolean) => void; up: boolean;
}) {
  const t = useTheme();
  return (
    <div style={{ position: "relative" }}>
      <button type="button" onClick={() => setOpen(!open)}
        style={{ display: "inline-flex", alignItems: "center", gap: 4, height: 30, padding: "0 8px", borderRadius: 8, border: "none",
          background: open ? t.hover : "transparent", color: t.textDim, fontFamily: FONT, fontSize: 13.5, cursor: "pointer", maxWidth: 240 }}>
        <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{label}</span>
        <ChevronDown size={14} strokeWidth={1.8} />
      </button>
      <Menu open={open} onClose={() => setOpen(false)} style={{ right: 0, [up ? "bottom" : "top"]: 36, width: 300 }}>
        {children}
      </Menu>
    </div>
  );
}

/** The message box: what to ask, who answers it, and with which model. */
export function Composer(p: ComposerProps) {
  const t = useTheme();
  const ref = useRef<HTMLTextAreaElement | null>(null);
  const [plusOpen, setPlusOpen] = useState(false);
  const [agentOpen, setAgentOpen] = useState(false);
  const [modelOpen, setModelOpen] = useState(false);
  const home = p.variant === "home";

  useEffect(() => { ref.current?.focus(); }, [p.focusKey, p.mode]);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 260)}px`;
  }, [p.value]);

  const canSend = !!p.value.trim() && !p.disabled && !p.busy;
  const placeholder = p.mode === "fix"
    ? "Paste the folder whose tests fail, e.g. C:\\code\\my-project"
    : home ? "How can I help you today?" : "Write a message…";

  const agentPicker = p.mode === "chat" && (
    <Picker label={agentLabel(p.agents, p.agentId)} open={agentOpen} setOpen={setAgentOpen} up={!home}>
      <MenuItem onClick={() => { p.setAgentId(TEAM_ID); setAgentOpen(false); }} active={p.agentId === TEAM_ID}
        hint="Plans, writes, tests and reviews code together">Saleha team</MenuItem>
      <div style={{ height: 1, background: t.border, margin: "6px 4px" }} />
      {p.agents.map((a) => (
        <MenuItem key={a.id} onClick={() => { p.setAgentId(a.id); setAgentOpen(false); }} active={p.agentId === a.id} hint={a.summary}>
          {a.name}
        </MenuItem>
      ))}
      {p.onBrowseAgents && (
        <>
          <div style={{ height: 1, background: t.border, margin: "6px 4px" }} />
          <MenuItem onClick={() => { setAgentOpen(false); p.onBrowseAgents!(); }}>See all agents</MenuItem>
        </>
      )}
    </Picker>
  );

  const modelPicker = (
    <Picker label={p.model || "Auto model"} open={modelOpen} setOpen={setModelOpen} up={!home}>
      <MenuItem onClick={() => { p.setModel(""); setModelOpen(false); }} active={!p.model} hint="Saleha picks a local model for the task">Auto</MenuItem>
      {p.models.map((m) => (
        <MenuItem key={m} onClick={() => { p.setModel(m); setModelOpen(false); }} active={p.model === m}>{m}</MenuItem>
      ))}
      {p.models.length === 0 && <div style={{ padding: "8px 10px", fontSize: 13, color: t.textDim }}>No local models found. Install one with `ollama pull`.</div>}
    </Picker>
  );

  const sendButton = (
    <button type="button" onClick={() => canSend && p.onSend()} disabled={!canSend} title="Send (Enter)" aria-label="Send"
      style={{ width: 32, height: 32, flex: "none", borderRadius: 9, border: "none", display: "grid", placeItems: "center",
        background: canSend ? t.accent : t.hover, color: canSend ? "#fff" : t.textFaint, cursor: canSend ? "pointer" : "default" }}>
      <ArrowUp size={17} strokeWidth={2.2} />
    </button>
  );

  const plus = (
    <div style={{ position: "relative" }}>
      <IconButton title="Add" onClick={() => setPlusOpen(!plusOpen)} active={plusOpen}><Plus size={18} strokeWidth={1.8} /></IconButton>
      <Menu open={plusOpen} onClose={() => setPlusOpen(false)} style={{ left: 0, [home ? "top" : "bottom"]: 38 }}>
        <MenuItem onClick={() => { p.setMode("chat"); setPlusOpen(false); }} active={p.mode === "chat"}>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}><MessageSquare size={15} /> Ask an agent</span>
        </MenuItem>
        <MenuItem onClick={() => { p.setMode("fix"); setPlusOpen(false); }} active={p.mode === "fix"}>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}><Wrench size={15} /> Fix failing tests in a folder</span>
        </MenuItem>
        {p.pickFolder && (
          <MenuItem onClick={async () => { setPlusOpen(false); const f = await p.pickFolder!(); if (f) { p.setMode("fix"); p.setValue(f); } }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}><FolderOpen size={15} /> Choose a folder…</span>
          </MenuItem>
        )}
        {p.onBrowseAgents && (
          <MenuItem onClick={() => { setPlusOpen(false); p.onBrowseAgents!(); }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}><Bot size={15} /> Browse agents</span>
          </MenuItem>
        )}
      </Menu>
    </div>
  );

  const textarea = (
    <textarea ref={ref} value={p.value} rows={1} placeholder={placeholder} spellCheck={p.mode === "chat"}
      onChange={(e) => p.setValue(e.target.value)}
      onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (canSend) p.onSend(); } }}
      style={{ flex: 1, width: "100%", border: "none", outline: "none", resize: "none", background: "transparent", color: t.text,
        fontSize: 16, lineHeight: 1.5, fontFamily: p.mode === "fix" ? "'JetBrains Mono', Consolas, monospace" : FONT,
        minHeight: home ? 48 : 24, padding: 0 }} />
  );

  const segmented = (
    <div style={{ display: "inline-flex", padding: 2, borderRadius: 9, background: t.hover }}>
      {([["chat", "Chat"], ["fix", "Fix tests"]] as Array<[Mode, string]>).map(([m, label]) => (
        <button key={m} type="button" onClick={() => p.setMode(m)}
          style={{ height: 28, padding: "0 12px", borderRadius: 7, border: "none", fontFamily: FONT, fontSize: 13.5, cursor: "pointer",
            background: p.mode === m ? t.selected : "transparent", color: p.mode === m ? t.text : t.textDim, fontWeight: p.mode === m ? 500 : 400 }}>
          {label}
        </button>
      ))}
    </div>
  );

  const box: React.CSSProperties = {
    background: t.surface, border: `1px solid ${t.borderStrong}`, borderRadius: 18,
    boxShadow: t.id === "dark" ? "0 4px 18px rgba(0,0,0,0.25)" : "0 4px 18px rgba(31,30,27,0.06)",
  };

  if (home) {
    return (
      <div style={{ ...box, padding: "16px 14px 10px 18px" }}>
        {textarea}
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 10, marginLeft: -6 }}>
          {plus}
          {segmented}
          <div style={{ flex: 1 }} />
          {agentPicker}
          {modelPicker}
          {sendButton}
        </div>
      </div>
    );
  }

  return (
    <div>
      <div style={{ ...box, padding: "10px 10px 10px 8px", display: "flex", alignItems: "flex-end", gap: 8 }}>
        {plus}
        <div style={{ flex: 1, display: "flex", padding: "4px 0" }}>{textarea}</div>
        {sendButton}
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 6, paddingLeft: 12, fontSize: 13, color: t.textFaint }}>
        <span style={{ flex: 1 }}>
          {p.mode === "fix" ? "Fix tests: a change is kept only when its proof passes." : "Saleha runs on your computer and can make mistakes. Check its work."}
        </span>
        {agentPicker}
        {modelPicker}
      </div>
    </div>
  );
}
