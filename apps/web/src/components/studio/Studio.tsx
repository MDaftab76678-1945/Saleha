"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { THEME_PRESETS } from "@saleha/ui";
import { AgentInfo, getJSON, Health, HistoryItem, StudioConnection } from "./api";
import { FONT, ThemeContext } from "./ui";
import { Sidebar } from "./Sidebar";
import { HomeView } from "./HomeView";
import { TeamRunView } from "./TeamRunView";
import { FixView } from "./FixView";
import { AgentsView, AgentView } from "./AgentsView";
import { HistoryView, HistoryItemView } from "./HistoryView";
import { SettingsView } from "./SettingsView";

export type Route =
  | { name: "home" }
  | { name: "fix" }
  | { name: "agents" }
  | { name: "agent"; agent: AgentInfo; task?: string }
  | { name: "team"; goal: string }
  | { name: "history" }
  | { name: "historyItem"; item: HistoryItem }
  | { name: "settings" };

export interface StudioProps {
  connection: StudioConnection;
  /** Web: Settings can change where the backend is. Desktop: the app manages it. */
  onConnectionChange?: (c: StudioConnection) => void;
  /** Desktop: the bundled engine's state while it starts. */
  engine?: { ready: boolean; message: string };
  /** Desktop: a native folder picker. */
  pickFolder?: () => Promise<string | null>;
}

const THEME_KEY = "saleha.studio.theme";
const MODEL_KEY = "saleha.studio.model";

function readPref(key: string, fallback: string): string {
  try { return window.localStorage.getItem(key) || fallback; } catch { return fallback; }
}
function writePref(key: string, value: string): void {
  try { window.localStorage.setItem(key, value); } catch { /* blocked storage costs only the preference */ }
}

export function Studio({ connection, onConnectionChange, engine, pickFolder }: StudioProps) {
  const [stack, setStack] = useState<Route[]>([{ name: "home" }]);
  const route = stack[stack.length - 1];
  const [themeKey, setThemeKey] = useState("paper");
  const [model, setModel] = useState("");
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState("");
  const [recent, setRecent] = useState<HistoryItem[]>([]);
  const [collapsed, setCollapsed] = useState(false);

  useEffect(() => { setThemeKey(readPref(THEME_KEY, "paper")); setModel(readPref(MODEL_KEY, "")); }, []);
  const theme = THEME_PRESETS[themeKey] || THEME_PRESETS.paper;

  const engineReady = engine ? engine.ready : true;

  // Is the backend there? Checked now and every 15 seconds.
  useEffect(() => {
    if (!engineReady || !connection.baseUrl) return;
    let alive = true;
    const check = () => getJSON<Health>(connection, "/api/health")
      .then((h) => { if (alive) { setHealth(h); setHealthError(""); } })
      .catch((e) => { if (alive) { setHealth(null); setHealthError(e.message); } });
    check();
    const id = setInterval(check, 15000);
    return () => { alive = false; clearInterval(id); };
  }, [connection.baseUrl, connection.token, engineReady]);

  const refreshRecent = useCallback(() => {
    if (!health) return;
    getJSON<{ recent?: HistoryItem[] }>(connection, "/api/admin/history?limit=12")
      .then((d) => setRecent(d.recent || []))
      .catch(() => setRecent([]));
  }, [connection, health]);
  useEffect(() => { refreshRecent(); }, [refreshRecent]);

  const go = useCallback((r: Route) => setStack((s) => [...s, r]), []);
  const back = useCallback(() => setStack((s) => (s.length > 1 ? s.slice(0, -1) : s)), []);
  const home = useCallback(() => setStack([{ name: "home" }]), []);
  const setTop = useCallback((r: Route) => setStack([{ name: "home" }, r]), []);

  const ctx = useMemo(() => ({ connection, model, connected: !!health }), [connection, model, health]);

  const view = (() => {
    switch (route.name) {
      case "home": return <HomeView ctx={ctx} go={go} />;
      case "team": return <TeamRunView ctx={ctx} goal={route.goal} back={back} onDone={refreshRecent} />;
      case "fix": return <FixView ctx={ctx} back={stack.length > 1 ? back : undefined} pickFolder={pickFolder} onDone={refreshRecent} />;
      case "agents": return <AgentsView ctx={ctx} go={go} back={stack.length > 1 ? back : undefined} />;
      case "agent": return <AgentView ctx={ctx} agent={route.agent} initialTask={route.task} back={back} onDone={refreshRecent} />;
      case "history": return <HistoryView ctx={ctx} items={recent} go={go} back={stack.length > 1 ? back : undefined} refresh={refreshRecent} />;
      case "historyItem": return <HistoryItemView item={route.item} back={back} />;
      case "settings": return (
        <SettingsView ctx={ctx} back={stack.length > 1 ? back : undefined} health={health} healthError={healthError}
          themeKey={themeKey} setThemeKey={(k) => { setThemeKey(k); writePref(THEME_KEY, k); }}
          model={model} setModel={(m) => { setModel(m); writePref(MODEL_KEY, m); }}
          onConnectionChange={onConnectionChange} managed={!!engine} />
      );
    }
  })();

  return (
    <ThemeContext.Provider value={theme}>
      <div style={{ display: "flex", height: "100vh", background: theme.bgBase, color: theme.textMain, fontFamily: FONT }}>
        <Sidebar route={route} collapsed={collapsed} setCollapsed={setCollapsed} onNew={home}
          onNav={(name) => (name === "home" ? home() : setTop({ name } as Route))}
          recent={recent} onOpenRecent={(item) => go({ name: "historyItem", item })}
          health={health} healthError={healthError} engine={engine} />
        <main style={{ flex: 1, minWidth: 0, overflowY: "auto" }}>
          {engine && !engine.ready ? (
            <div style={{ height: "100%", display: "grid", placeItems: "center", color: theme.textDim, fontSize: 15 }}>
              {engine.message || "Starting the Saleha engine…"}
            </div>
          ) : (
            <div style={{ maxWidth: route.name === "home" ? 820 : 980, margin: "0 auto", padding: route.name === "home" ? "12vh 32px 48px" : "40px 32px 64px" }}>
              {view}
            </div>
          )}
        </main>
      </div>
    </ThemeContext.Provider>
  );
}

export interface ViewContext {
  connection: StudioConnection;
  model: string;
  connected: boolean;
}
