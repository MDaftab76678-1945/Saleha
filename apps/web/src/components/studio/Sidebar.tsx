"use client";

import React, { useMemo, useState } from "react";
import { Activity, BarChart3, Bot, ChevronsUpDown, Compass, Key, Moon, MoreHorizontal, PanelLeft, Plus, Search, Settings, Sun, Trash2, Wrench, X } from "lucide-react";
import type { Chat } from "./chats";
import { FONT, IconButton, Mark, Menu, MenuItem, useTheme } from "./ui";
import { SalehaLogo } from "./SalehaLogo";

export type View = "home" | "chat" | "swarm" | "metrics" | "apikeys" | "agents" | "settings" | "millennium";

function NavRow({ icon, label, active, onClick, strong }: { icon: React.ReactNode; label: string; active?: boolean; onClick: () => void; strong?: boolean }) {
  const t = useTheme();
  const [hover, setHover] = useState(false);
  return (
    <button type="button" onClick={onClick} onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}
      style={{ width: "100%", display: "flex", alignItems: "center", gap: 10, height: 34, padding: "0 10px", borderRadius: 8, border: "none",
        background: active ? t.selected : hover ? t.hover : "transparent", color: active ? t.accent : t.text, fontFamily: FONT, fontSize: 14,
        fontWeight: strong || active ? 600 : 400, cursor: "pointer", textAlign: "left" }}>
      <span style={{ width: 20, display: "grid", placeItems: "center", color: active ? t.accent : hover ? t.text : t.textDim }}>{icon}</span>
      {label}
    </button>
  );
}

function ChatRow({ chat, active, onOpen, onDelete }: { chat: Chat; active: boolean; onOpen: () => void; onDelete: () => void }) {
  const t = useTheme();
  const [hover, setHover] = useState(false);
  const [menu, setMenu] = useState(false);
  const running = chat.messages.some((m) => m.status === "pending");
  return (
    <div onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)} style={{ position: "relative" }}>
      <button type="button" onClick={onOpen} title={chat.title}
        style={{ width: "100%", display: "flex", alignItems: "center", gap: 10, height: 34, padding: "0 32px 0 10px", borderRadius: 8, border: "none",
          background: active ? t.selected : hover ? t.hover : "transparent", color: t.text, fontFamily: FONT, fontSize: 13.5, cursor: "pointer", textAlign: "left" }}>
        <span style={{ width: 20, display: "grid", placeItems: "center", flex: "none" }}>
          {running ? <Mark size={13} busy /> : <span style={{ width: 7, height: 7, borderRadius: "50%", border: `1.5px solid ${t.textFaint}` }} />}
        </span>
        <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{chat.title}</span>
      </button>
      {(hover || menu) && (
        <div style={{ position: "absolute", right: 4, top: 3 }}>
          <IconButton title="More" size={28} onClick={() => setMenu(!menu)}><MoreHorizontal size={16} /></IconButton>
          <Menu open={menu} onClose={() => setMenu(false)} style={{ right: 0, top: 30, minWidth: 160 }}>
            <MenuItem danger onClick={() => { setMenu(false); onDelete(); }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}><Trash2 size={14} /> Delete</span>
            </MenuItem>
          </Menu>
        </div>
      )}
    </div>
  );
}

export function Sidebar(p: {
  collapsed: boolean; setCollapsed: (v: boolean) => void; view: View; fixMode: boolean; currentChatId: string; chats: Chat[];
  onNew: () => void; onAgents: () => void; onFix: () => void; onSwarm: () => void; onMetrics: () => void; onApiKeys: () => void; onSettings: () => void;
  onMillennium: () => void;
  onOpenChat: (id: string) => void; onDeleteChat: (id: string) => void;
  statusOk: boolean; statusLabel: string; dark: boolean; toggleDark: () => void;
}) {
  const t = useTheme();
  const [searching, setSearching] = useState(false);
  const [q, setQ] = useState("");
  const [account, setAccount] = useState(false);
  const chats = useMemo(() => {
    const s = q.trim().toLowerCase();
    return [...p.chats].sort((a, b) => b.updated - a.updated).filter((c) => !s || c.title.toLowerCase().includes(s));
  }, [p.chats, q]);

  const topIcons = (
    <IconButton title={p.collapsed ? "Open sidebar" : "Close sidebar"} onClick={() => p.setCollapsed(!p.collapsed)}>
      <PanelLeft size={18} strokeWidth={1.7} />
    </IconButton>
  );

  if (p.collapsed) {
    return (
      <aside style={{ width: 56, flex: "none", background: t.sidebar, borderRight: `1px solid ${t.border}`, display: "flex", flexDirection: "column", alignItems: "center", gap: 6, padding: "10px 0" }}>
        {topIcons}
        <IconButton title="New chat" onClick={p.onNew}><Plus size={18} strokeWidth={1.8} /></IconButton>
        <IconButton title="Swarm DAG" active={p.view === "swarm"} onClick={p.onSwarm}><Bot size={18} strokeWidth={1.7} /></IconButton>
        <IconButton title="Millennium OS" active={p.view === "millennium"} onClick={p.onMillennium}><Compass size={18} strokeWidth={1.7} /></IconButton>
        <IconButton title="Metrics & Safety" active={p.view === "metrics"} onClick={p.onMetrics}><BarChart3 size={18} strokeWidth={1.7} /></IconButton>
        <IconButton title="API Keys" active={p.view === "apikeys"} onClick={p.onApiKeys}><Key size={18} strokeWidth={1.7} /></IconButton>
        <IconButton title="Fix tests" onClick={p.onFix}><Wrench size={17} strokeWidth={1.7} /></IconButton>
        <div style={{ flex: 1 }} />
        <IconButton title="Settings" active={p.view === "settings"} onClick={p.onSettings}><Settings size={18} strokeWidth={1.7} /></IconButton>
      </aside>
    );
  }

  return (
    <aside style={{ width: 280, flex: "none", background: t.sidebar, borderRight: `1px solid ${t.border}`, display: "flex", flexDirection: "column", fontFamily: FONT }}>
      <div style={{ height: 56, display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 12px" }}>
        <SalehaLogo size="sm" />
        {topIcons}
      </div>

      <nav style={{ padding: "8px 10px", display: "flex", flexDirection: "column", gap: 2 }}>
        <NavRow strong icon={<span style={{ width: 22, height: 22, borderRadius: "50%", background: t.selected, display: "grid", placeItems: "center" }}><Plus size={15} strokeWidth={2} /></span>}
          label="New prompt" active={p.view === "home" && !p.fixMode} onClick={p.onNew} />
        <NavRow icon={<Bot size={17} strokeWidth={1.7} />} label="Autonomous Swarm" active={p.view === "swarm"} onClick={p.onSwarm} />
        <NavRow icon={<Compass size={17} strokeWidth={1.7} />} label="Millennium OS" active={p.view === "millennium"} onClick={p.onMillennium} />
        <NavRow icon={<BarChart3 size={17} strokeWidth={1.7} />} label="Metrics & Telemetry" active={p.view === "metrics"} onClick={p.onMetrics} />
        <NavRow icon={<Key size={17} strokeWidth={1.7} />} label="API Keys & Gateway" active={p.view === "apikeys"} onClick={p.onApiKeys} />
        <NavRow icon={<Wrench size={17} strokeWidth={1.7} />} label="Fix repository" active={p.view === "home" && p.fixMode} onClick={p.onFix} />
      </nav>

      <div style={{ display: "flex", alignItems: "center", padding: "18px 12px 6px 20px", gap: 4 }}>
        {searching ? (
          <>
            <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search chats"
              style={{ flex: 1, height: 30, borderRadius: 8, border: `1px solid ${t.borderStrong}`, background: t.surface, color: t.text, padding: "0 10px", fontSize: 13.5, fontFamily: FONT, outline: "none" }} />
            <IconButton title="Close search" size={28} onClick={() => { setQ(""); setSearching(false); }}><X size={15} /></IconButton>
          </>
        ) : (
          <>
            <span style={{ flex: 1, fontSize: 13, color: t.textDim }}>Chats</span>
            <IconButton title="Search chats" size={28} onClick={() => setSearching(true)}><Search size={15} strokeWidth={1.8} /></IconButton>
          </>
        )}
      </div>
      <div style={{ flex: 1, overflowY: "auto", padding: "0 10px 10px" }}>
        {chats.map((c) => (
          <ChatRow key={c.id} chat={c} active={p.view === "chat" && c.id === p.currentChatId}
            onOpen={() => p.onOpenChat(c.id)} onDelete={() => p.onDeleteChat(c.id)} />
        ))}
        {chats.length === 0 && <div style={{ padding: "6px 10px", fontSize: 13.5, color: t.textFaint }}>{q ? "No chat matches." : "Your chats will show up here."}</div>}
      </div>

      <div style={{ padding: 10, borderTop: `1px solid ${t.border}`, position: "relative" }}>
        <button type="button" onClick={() => setAccount(!account)}
          style={{ width: "100%", display: "flex", alignItems: "center", gap: 10, padding: "8px 8px", borderRadius: 10, border: "none",
            background: account ? t.hover : "transparent", color: t.text, fontFamily: FONT, cursor: "pointer", textAlign: "left" }}>
          <span style={{ width: 30, height: 30, borderRadius: "50%", background: t.selected, display: "grid", placeItems: "center", fontSize: 13, fontWeight: 600 }}>S</span>
          <span style={{ flex: 1, minWidth: 0 }}>
            <span style={{ display: "block", fontSize: 14, fontWeight: 500 }}>Saleha</span>
            <span style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5, color: t.textDim }}>
              <span style={{ width: 6, height: 6, borderRadius: "50%", background: p.statusOk ? t.ok : t.bad }} />
              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{p.statusLabel}</span>
            </span>
          </span>
          <ChevronsUpDown size={15} style={{ color: t.textDim }} />
        </button>
        <Menu open={account} onClose={() => setAccount(false)} style={{ left: 10, right: 10, bottom: 64 }}>
          <MenuItem onClick={() => { setAccount(false); p.onSettings(); }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}><Settings size={15} /> Settings</span>
          </MenuItem>
          <MenuItem onClick={() => { setAccount(false); p.toggleDark(); }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>{p.dark ? <Sun size={15} /> : <Moon size={15} />} {p.dark ? "Light mode" : "Dark mode"}</span>
          </MenuItem>
          <MenuItem onClick={() => { setAccount(false); window.open("https://github.com/MDaftab76678-1945/Saleha/issues", "_blank"); }}>Report a problem</MenuItem>
        </Menu>
      </div>
    </aside>
  );
}
