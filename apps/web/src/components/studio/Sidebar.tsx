"use client";

import React from "react";
import { Bot, History, Home, PanelLeftClose, PanelLeftOpen, Settings, SquarePen, Wrench } from "lucide-react";
import { Health, HistoryItem } from "./api";
import type { Route } from "./Studio";
import { SERIF, timeAgo, useTheme } from "./ui";

type NavName = "home" | "fix" | "agents" | "history" | "settings";

const NAV: Array<{ name: NavName; label: string; icon: any }> = [
  { name: "home", label: "Home", icon: Home },
  { name: "fix", label: "Fix tests", icon: Wrench },
  { name: "agents", label: "Agents", icon: Bot },
  { name: "history", label: "History", icon: History },
];

function activeNav(route: Route): NavName {
  switch (route.name) {
    case "fix": return "fix";
    case "agents": case "agent": return "agents";
    case "history": case "historyItem": return "history";
    case "settings": return "settings";
    default: return "home";
  }
}

export function Sidebar({ route, collapsed, setCollapsed, onNew, onNav, recent, onOpenRecent, health, healthError, engine }: {
  route: Route; collapsed: boolean; setCollapsed: (v: boolean) => void; onNew: () => void;
  onNav: (name: NavName) => void; recent: HistoryItem[]; onOpenRecent: (item: HistoryItem) => void;
  health: Health | null; healthError: string; engine?: { ready: boolean; message: string };
}) {
  const t = useTheme();
  const current = activeNav(route);
  const item = (name: NavName, label: string, Icon: any) => {
    const on = current === name;
    return (
      <button key={name} onClick={() => onNav(name)} title={label}
        style={{ display: "flex", alignItems: "center", gap: 10, padding: collapsed ? "9px 0" : "8px 10px", justifyContent: collapsed ? "center" : "flex-start",
          borderRadius: 9, border: "none", cursor: "pointer", fontSize: 14, fontFamily: "inherit", textAlign: "left",
          background: on ? t.bgElevated : "transparent", color: on ? t.textBright : t.textMain, fontWeight: on ? 600 : 500 }}>
        <Icon size={17} strokeWidth={1.75} />
        {!collapsed && label}
      </button>
    );
  };
  const status = engine && !engine.ready
    ? { color: t.accentAmber, text: "Starting engine" }
    : health ? { color: t.accentGreen, text: `Connected · v${health.version}` }
      : { color: t.accentRed, text: healthError ? "Not connected" : "Connecting…" };

  return (
    <aside style={{ width: collapsed ? 64 : 260, flex: "none", borderRight: `1px solid ${t.borderSubtle}`, background: t.bgSurface,
      display: "flex", flexDirection: "column", padding: "14px 10px", transition: "width .2s ease" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: collapsed ? "center" : "space-between", padding: "2px 4px 14px" }}>
        <button onClick={onNew} title="Home" style={{ display: "flex", alignItems: "center", gap: 10, border: "none", background: "transparent", cursor: "pointer", padding: 0 }}>
          <span style={{ width: 30, height: 30, borderRadius: 8, background: t.textBright, color: t.bgBase, display: "grid", placeItems: "center",
            fontFamily: SERIF, fontStyle: "italic", fontSize: 19 }}>S</span>
          {!collapsed && <span style={{ fontSize: 17, fontWeight: 600, letterSpacing: "-0.02em", color: t.textBright }}>Saleha</span>}
        </button>
        {!collapsed && (
          <button onClick={() => setCollapsed(true)} title="Collapse sidebar" style={{ border: "none", background: "transparent", color: t.textDim, cursor: "pointer", display: "flex" }}>
            <PanelLeftClose size={17} strokeWidth={1.75} />
          </button>
        )}
      </div>
      {collapsed && (
        <button onClick={() => setCollapsed(false)} title="Expand sidebar" style={{ border: "none", background: "transparent", color: t.textDim, cursor: "pointer", display: "flex", justifyContent: "center", paddingBottom: 10 }}>
          <PanelLeftOpen size={17} strokeWidth={1.75} />
        </button>
      )}

      <button onClick={onNew} title="New task"
        style={{ display: "flex", alignItems: "center", justifyContent: collapsed ? "center" : "flex-start", gap: 10, padding: collapsed ? "9px 0" : "9px 12px",
          borderRadius: 10, border: `1px solid ${t.borderSubtle}`, background: t.bgBase, color: t.textBright, cursor: "pointer",
          fontSize: 14, fontWeight: 600, fontFamily: "inherit", marginBottom: 12 }}>
        <SquarePen size={16} strokeWidth={1.75} />
        {!collapsed && "New task"}
      </button>

      <nav style={{ display: "flex", flexDirection: "column", gap: 2 }}>
        {NAV.map((n) => item(n.name, n.label, n.icon))}
      </nav>

      {!collapsed && (
        <div style={{ marginTop: 22, display: "flex", flexDirection: "column", minHeight: 0, flex: 1 }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: t.textDim, padding: "0 10px 6px" }}>Recent</div>
          <div style={{ overflowY: "auto", display: "flex", flexDirection: "column", gap: 1 }}>
            {recent.length === 0 && <div style={{ fontSize: 13, color: t.textDim, padding: "4px 10px" }}>No runs yet</div>}
            {recent.slice(0, 10).map((r, i) => (
              <button key={`${r.timestamp}-${i}`} onClick={() => onOpenRecent(r)} title={r.goal}
                style={{ display: "flex", alignItems: "center", gap: 9, padding: "7px 10px", border: "none", borderRadius: 8,
                  background: "transparent", color: t.textMain, cursor: "pointer", fontSize: 13.5, fontFamily: "inherit", textAlign: "left" }}>
                <span style={{ width: 6, height: 6, borderRadius: "50%", flex: "none", background: r.success ? t.accentGreen : t.accentRed }} />
                <span style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{r.goal}</span>
                <span style={{ fontSize: 11.5, color: t.textDim, flex: "none" }}>{timeAgo(r.timestamp)}</span>
              </button>
            ))}
          </div>
        </div>
      )}
      {collapsed && <div style={{ flex: 1 }} />}

      <div style={{ borderTop: `1px solid ${t.borderSubtle}`, paddingTop: 10, marginTop: 10, display: "flex", flexDirection: "column", gap: 4 }}>
        {item("settings", "Settings", Settings)}
        <div title={healthError || status.text}
          style={{ display: "flex", alignItems: "center", gap: 8, padding: collapsed ? "6px 0" : "6px 10px", justifyContent: collapsed ? "center" : "flex-start", fontSize: 12.5, color: t.textDim }}>
          <span style={{ width: 8, height: 8, borderRadius: "50%", background: status.color, flex: "none" }} />
          {!collapsed && status.text}
        </div>
      </div>
    </aside>
  );
}
