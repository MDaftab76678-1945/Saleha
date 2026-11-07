"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AgentInfo, AgentResult, BackendError, EngineStatus, FixJob, getJSON, Health, postJSON, StudioConnection, TeamResult } from "./api";
import { Chat, loadChats, Message, Mode, newId, saveChats, titleFrom, withHistory } from "./chats";
import { agentLabel, ComposerProps, TEAM_ID } from "./Composer";
import { ChatView } from "./ChatView";
import { HomeView } from "./HomeView";
import { AgentsView } from "./AgentsView";
import { SettingsView, ThemePref } from "./SettingsView";
import { SwarmView } from "./SwarmView";
import { MetricsView } from "./MetricsView";
import { ApiKeysView } from "./ApiKeysView";
import { MillenniumView } from "./MillenniumView";
import { Sidebar, View } from "./Sidebar";
import { ApiKeyModal, ErrorNote, FONT, GetCodeModal, Mark, PALETTES, ThemeContext } from "./ui";
import { SalehaLogo } from "./SalehaLogo";
import { Code2, Key, Moon, Sparkles, Sun } from "lucide-react";

export interface StudioProps {
  connection: StudioConnection;
  /** Web: Settings can change where the backend is. Desktop: the app manages it. */
  onConnectionChange?: (c: StudioConnection) => void;
  /** Web: called when the engine refuses the token; may fix the connection (pairing). */
  onUnauthorized?: () => void;
  /** Desktop: the bundled engine's state while it starts. */
  engine?: { ready: boolean; message: string };
  /** Desktop: a native folder picker. */
  pickFolder?: () => Promise<string | null>;
}

const THEME_KEY = "saleha.studio.themePref";
const MODEL_KEY = "saleha.studio.model";
const DEFAULT_AGENT = "agent_software_engineer";

function readPref(key: string, fallback: string): string {
  try { return window.localStorage.getItem(key) || fallback; } catch { return fallback; }
}
function writePref(key: string, value: string): void {
  try { window.localStorage.setItem(key, value); } catch { /* blocked storage costs only the preference */ }
}

function teamText(r: TeamResult): string {
  const stages = (r.stages || []).map((s) => `- **${s.agent_role}** — ${s.status}${s.output_summary ? `: ${s.output_summary}` : ""}`).join("\n");
  const head = r.success ? "The team finished the goal." : "The team did not finish the goal.";
  const checks = `Tests ${r.tests_passed ? "passed" : "did not pass"}; security check ${r.security_clean ? "clean" : "found problems"}.`;
  return `${head} ${checks}\n\n${stages}${r.final_code ? `\n\n\`\`\`python\n${r.final_code}\n\`\`\`` : ""}`;
}

export function Studio({ connection, onConnectionChange, onUnauthorized, engine, pickFolder }: StudioProps) {
  const [view, setView] = useState<View>("home");
  const [chats, setChats] = useState<Chat[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [currentId, setCurrentId] = useState("");
  const [draft, setDraft] = useState("");
  const [mode, setMode] = useState<Mode>("chat");
  const [agentId, setAgentId] = useState(DEFAULT_AGENT);
  const [model, setModelState] = useState("");
  const [themePref, setThemePrefState] = useState<ThemePref>("frosted");
  const [systemDark, setSystemDark] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState("");
  const [agents, setAgents] = useState<AgentInfo[] | null>(null);
  const [agentsError, setAgentsError] = useState("");
  const [status, setStatus] = useState<EngineStatus | null>(null);
  const [statusError, setStatusError] = useState("");
  const [focusKey, setFocusKey] = useState(0);
  const [apiKeyModalOpen, setApiKeyModalOpen] = useState(false);
  const [getCodeModalOpen, setGetCodeModalOpen] = useState(false);

  const conn = useRef(connection);
  conn.current = connection;

  // ---- preferences and saved chats ------------------------------------------
  useEffect(() => {
    setThemePrefState(readPref(THEME_KEY, "frosted") as ThemePref);
    setModelState(readPref(MODEL_KEY, ""));
    setChats(loadChats());
    setLoaded(true);
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    if (mq) {
      setSystemDark(mq.matches);
      const on = (e: MediaQueryListEvent) => setSystemDark(e.matches);
      mq.addEventListener?.("change", on);
      return () => mq.removeEventListener?.("change", on);
    }
  }, []);
  useEffect(() => { if (loaded) saveChats(chats); }, [chats, loaded]);

  const dark = themePref === "dark" || (themePref === "system" && systemDark);
  const palette = themePref === "frosted"
    ? PALETTES.frosted
    : themePref === "dark"
      ? PALETTES.dark
      : themePref === "light"
        ? PALETTES.light
        : systemDark ? PALETTES.dark : PALETTES.frosted;
  const setThemePref = (p: ThemePref) => { setThemePrefState(p); writePref(THEME_KEY, p); };
  const setModel = (m: string) => { setModelState(m); writePref(MODEL_KEY, m); };

  // ---- is the engine there, and does it accept us? -----------------------------
  const engineReady = engine ? engine.ready : true;
  const askedToPair = useRef("");
  useEffect(() => {
    if (!engineReady || !connection.baseUrl) return;
    let alive = true;
    const check = () => getJSON<Health>(connection, "/api/health")
      .then((h) => {
        if (!alive) return;
        setHealth(h); setHealthError("");
        const key = `${connection.baseUrl}|${connection.token}`;
        if (h.authorized === false && onUnauthorized && askedToPair.current !== key) {
          askedToPair.current = key;
          onUnauthorized();
        }
      })
      .catch((e) => { if (alive) { setHealth(null); setHealthError(e.message); } });
    check();
    const id = setInterval(check, 15000);
    return () => { alive = false; clearInterval(id); };
  }, [connection.baseUrl, connection.token, engineReady]); // eslint-disable-line react-hooks/exhaustive-deps

  const ok = engineReady && !!health && health.authorized !== false;

  useEffect(() => {
    if (!ok) return;
    getJSON<{ profiles: AgentInfo[] }>(connection, "/api/agents")
      .then((d) => { setAgents(d.profiles || []); setAgentsError(""); })
      .catch((e) => setAgentsError(e.message));
    getJSON<EngineStatus>(connection, "/api/desktop/status")
      .then((s) => { setStatus(s); setStatusError(""); })
      .catch((e) => setStatusError(e.message));
  }, [ok, connection]);

  // ---- chat state helpers --------------------------------------------------------
  const patchChat = useCallback((chatId: string, fn: (c: Chat) => Chat) => {
    setChats((cs) => cs.map((c) => (c.id === chatId ? fn(c) : c)));
  }, []);
  const patchMessage = useCallback((chatId: string, msgId: string, patch: Partial<Message>) => {
    patchChat(chatId, (c) => ({ ...c, updated: Date.now(), messages: c.messages.map((m) => (m.id === msgId ? { ...m, ...patch } : m)) }));
  }, [patchChat]);

  const pollFix = useCallback((chatId: string, msgId: string, jobId: string) => {
    const tick = async () => {
      try {
        const job = await getJSON<FixJob>(conn.current, `/api/fix/${jobId}`);
        if (job.status === "running") {
          patchMessage(chatId, msgId, { fix: job });
          setTimeout(tick, 900);
        } else {
          patchMessage(chatId, msgId, {
            fix: job, status: job.status === "done" ? "done" : "error", seconds: job.seconds,
            error: job.status === "error" ? job.error : undefined, model: job.result?.model || undefined,
          });
        }
      } catch (e: any) {
        if (e instanceof BackendError && e.status === 404) {
          patchMessage(chatId, msgId, { status: "error", error: "This run was lost when Saleha restarted. Retry it." });
        } else {
          setTimeout(tick, 3000); // the engine may be restarting; keep the run
        }
      }
    };
    tick();
  }, [patchMessage]);

  // A fix that was running when the window closed is still running on the engine.
  const resumed = useRef(false);
  useEffect(() => {
    if (!loaded || !ok || resumed.current) return;
    resumed.current = true;
    for (const c of chats) for (const m of c.messages) if (m.status === "pending" && m.fixJobId) pollFix(c.id, m.id, m.fixJobId);
  }, [loaded, ok]); // eslint-disable-line react-hooks/exhaustive-deps

  const run = useCallback(async (chatId: string, msgId: string, kind: Mode, text: string, agent: string, earlier: Message[]) => {
    const started = Date.now();
    try {
      if (kind === "fix") {
        const r = await postJSON<{ job_id: string }>(conn.current, "/api/fix", { repo: text.trim(), model: model || undefined });
        patchMessage(chatId, msgId, { fixJobId: r.job_id });
        pollFix(chatId, msgId, r.job_id);
      } else if (agent === TEAM_ID) {
        const r = await postJSON<TeamResult>(conn.current, "/api/v2/swarm/execute", { goal: withHistory(earlier, text) });
        patchMessage(chatId, msgId, { status: r.success ? "done" : "error", text: teamText(r), error: r.success ? undefined : "The team could not finish this goal.",
          seconds: Math.round((Date.now() - started) / 100) / 10 });
      } else {
        const r = await postJSON<AgentResult>(conn.current, "/api/agents/run", { agent, task: withHistory(earlier, text), model: model || undefined });
        patchMessage(chatId, msgId, {
          status: r.success ? "done" : "error", text: r.content || "", error: r.success ? undefined : r.error || "No answer.",
          checks: r.checks, verified: r.verified, model: r.model_used, seconds: r.seconds,
        });
      }
    } catch (e: any) {
      patchMessage(chatId, msgId, { status: "error", error: e.message || String(e) });
    }
  }, [model, patchMessage, pollFix]);

  const send = () => {
    const text = draft.trim();
    if (!text || !ok) return;
    const now = Date.now();
    const user: Message = { id: newId(), role: "user", text, at: now };
    const name = mode === "fix" ? "Saleha fix" : agentLabel(agents || [], agentId);
    const reply: Message = { id: newId(), role: "assistant", text: "", at: now, status: "pending",
      kind: mode === "fix" ? "fix" : agentId === TEAM_ID ? "team" : "agent", agentName: name };
    let chatId = view === "chat" ? currentId : "";
    let earlier: Message[] = [];
    if (chatId && chats.some((c) => c.id === chatId)) {
      earlier = chats.find((c) => c.id === chatId)!.messages;
      patchChat(chatId, (c) => ({ ...c, agentId, mode, updated: now, messages: [...c.messages, user, reply] }));
    } else {
      chatId = newId();
      const title = mode === "fix" ? `Fix tests in ${text.split(/[\\/]/).filter(Boolean).pop() || text}` : titleFrom(text);
      setChats((cs) => [{ id: chatId, title, agentId, mode, created: now, updated: now, messages: [user, reply] }, ...cs]);
      setCurrentId(chatId);
      setView("chat");
    }
    setDraft("");
    run(chatId, reply.id, mode, text, agentId, earlier);
  };

  const retry = (assistantId: string) => {
    const chat = chats.find((c) => c.id === currentId);
    if (!chat || !ok) return;
    const idx = chat.messages.findIndex((m) => m.id === assistantId);
    const userMsg = [...chat.messages.slice(0, idx)].reverse().find((m) => m.role === "user");
    if (!userMsg) return;
    const old = chat.messages[idx];
    const kind: Mode = old.kind === "fix" ? "fix" : "chat";
    const agent = old.kind === "team" ? TEAM_ID : chat.agentId;
    const earlier = chat.messages.slice(0, chat.messages.indexOf(userMsg));
    patchMessage(chat.id, assistantId, { status: "pending", text: "", error: undefined, checks: undefined, verified: undefined,
      fix: undefined, fixJobId: undefined, at: Date.now(), seconds: undefined });
    run(chat.id, assistantId, kind, userMsg.text, agent, earlier);
  };

  // ---- navigation ------------------------------------------------------------------
  const newChat = (m: Mode = "chat") => { setView("home"); setCurrentId(""); setMode(m); setDraft(""); setFocusKey((k) => k + 1); };
  const openChat = (id: string) => {
    const c = chats.find((x) => x.id === id);
    if (!c) return;
    setCurrentId(id); setView("chat"); setMode(c.mode === "fix" ? "chat" : c.mode); setAgentId(c.agentId || DEFAULT_AGENT); setDraft("");
  };
  const deleteChat = (id: string) => {
    setChats((cs) => cs.filter((c) => c.id !== id));
    if (id === currentId) newChat();
  };

  const current = chats.find((c) => c.id === currentId);
  const composer: ComposerProps = {
    value: draft, setValue: setDraft, onSend: send, mode, setMode, agents: agents || [], agentId, setAgentId,
    models: (status?.llm_status?.models || []).map((m) => m.name), model, setModel,
    variant: view === "chat" ? "thread" : "home", disabled: !ok,
    onBrowseAgents: () => setView("agents"), pickFolder, focusKey: `${focusKey}|${currentId}`,
  };

  const notice = !engineReady ? null
    : health && health.authorized === false
      ? <ErrorNote message="Saleha is running but did not accept this page. Open Settings and enter the token that `saleha serve` printed." />
      : !health && healthError
        ? <ErrorNote message={`Saleha is not running here. Start it with \`saleha serve\`; this page connects by itself once it is up.`} />
        : null;

  const statusLabel = !engineReady ? (engine?.message || "Starting…")
    : ok ? `Local · v${health!.version}` : health ? "Not accepted — see Settings" : "Not connected";

  let main: React.ReactNode;
  if (!engineReady) {
    main = (
      <div style={{ height: "100%", display: "grid", placeItems: "center" }}>
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 16, color: palette.textDim, fontSize: 15.5, textAlign: "center", maxWidth: 460 }}>
          <Mark size={40} busy={!/could not|did not/.test(engine?.message || "")} />
          {engine?.message || "Starting the Saleha engine…"}
        </div>
      </div>
    );
  } else if (view === "swarm") {
    main = (
      <SwarmView
        onStartGoal={(goal) => {
          setDraft(goal);
          setMode("chat");
          setAgentId(TEAM_ID);
          send();
        }}
      />
    );
  } else if (view === "metrics") {
    main = <MetricsView connection={connection} />;
  } else if (view === "millennium") {
    main = <MillenniumView connection={connection} />;
  } else if (view === "apikeys") {
    main = <ApiKeysView />;
  } else if (view === "chat" && current) {
    main = <ChatView chat={current} composer={composer} onRetry={retry}
      onRename={(title) => patchChat(current.id, (c) => ({ ...c, title }))} onDelete={() => deleteChat(current.id)} />;
  } else if (view === "agents") {
    main = <AgentsView agents={agents} error={agentsError || (!ok ? "Connect to Saleha to see its agents." : "")}
      onPick={(id) => { newChat("chat"); setAgentId(id); }} />;
  } else if (view === "settings") {
    main = <SettingsView connection={connection} onConnectionChange={onConnectionChange} managed={!!engine}
      health={health} healthError={healthError} status={status} statusError={statusError}
      model={model} setModel={setModel} themePref={themePref} setThemePref={setThemePref}
      chatCount={chats.length} clearChats={() => { setChats([]); newChat(); }} />;
  } else {
    main = <HomeView composer={composer} notice={notice} />;
  }

  return (
    <ThemeContext.Provider value={palette}>
      <div style={{ display: "flex", height: "100vh", background: palette.bg, color: palette.text, fontFamily: FONT, colorScheme: dark ? "dark" : "light" }}>
        <Sidebar
          collapsed={collapsed}
          setCollapsed={setCollapsed}
          view={view}
          fixMode={mode === "fix"}
          currentChatId={currentId}
          chats={chats}
          onNew={() => newChat("chat")}
          onAgents={() => setView("agents")}
          onFix={() => newChat("fix")}
          onSwarm={() => setView("swarm")}
          onMillennium={() => setView("millennium")}
          onMetrics={() => setView("metrics")}
          onApiKeys={() => setView("apikeys")}
          onSettings={() => setView("settings")}
          onOpenChat={openChat}
          onDeleteChat={deleteChat}
          statusOk={ok}
          statusLabel={statusLabel}
          dark={dark}
          toggleDark={() => setThemePref(dark ? "frosted" : "dark")}
        />

        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", height: "100vh", overflow: "hidden" }}>
          {/* Top Google AI Studio Style App Bar */}
          <header
            style={{
              height: 52,
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              padding: "0 20px",
              borderBottom: `1px solid ${palette.border}`,
              background: palette.isFrosted ? "rgba(255, 255, 255, 0.65)" : palette.sidebar,
              backdropFilter: "blur(14px)",
              WebkitBackdropFilter: "blur(14px)",
              flex: "none",
              zIndex: 10,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              {collapsed && (
                <div style={{ marginRight: 6 }}>
                  <SalehaLogo size="sm" />
                </div>
              )}
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ fontSize: 12.5, color: palette.textFaint, fontWeight: 500, textTransform: "uppercase", letterSpacing: "0.06em" }}>
                  {view === "swarm" ? "Autonomous Swarm" :
                   view === "millennium" ? "Millennium Research OS" :
                   view === "metrics" ? "Telemetry & Safety" :
                   view === "apikeys" ? "Developer Gateway" :
                   view === "agents" ? "Agent Roster" :
                   view === "settings" ? "Configuration" :
                   view === "chat" ? "Prompt Chat" : "Prompt Synthesis"}
                </span>
                <span style={{ color: palette.borderStrong, fontSize: 13 }}>/</span>
                <span style={{ fontSize: 14, fontWeight: 600, color: palette.text }}>
                  {view === "chat" && current ? current.title :
                   view === "swarm" ? "BFT Consensus Topology" :
                   view === "millennium" ? "Formal Prover & CEGIS" :
                   view === "metrics" ? "Command Center" :
                   view === "apikeys" ? "Access Credentials" :
                   view === "agents" ? "Active Specialists" :
                   view === "settings" ? "Preferences" : "Untitled Prompt"}
                </span>
              </div>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              {/* Active Model Pill Badge */}
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 7,
                  padding: "5px 12px",
                  borderRadius: 20,
                  background: palette.isFrosted ? "rgba(37, 99, 235, 0.08)" : palette.surface,
                  border: `1px solid ${palette.border}`,
                  fontSize: 12.5,
                  fontWeight: 500,
                  color: palette.text,
                }}
              >
                <span style={{ width: 7, height: 7, borderRadius: "50%", background: "#10b981", boxShadow: "0 0 8px #10b981" }} />
                <span>{model || (status?.llm_status?.models?.[0]?.name ? status.llm_status.models[0].name : "Saleha-Coder-V1")}</span>
              </div>

              {/* Get API Key Button */}
              <button
                type="button"
                onClick={() => setApiKeyModalOpen(true)}
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                  height: 32,
                  padding: "0 12px",
                  borderRadius: 8,
                  border: `1px solid ${palette.borderStrong}`,
                  background: palette.isFrosted ? "rgba(255, 255, 255, 0.85)" : palette.surface,
                  color: palette.text,
                  fontSize: 13,
                  fontWeight: 500,
                  cursor: "pointer",
                }}
              >
                <Key size={14} style={{ color: palette.accent }} />
                <span>Get API key</span>
              </button>

              {/* Get Code Button */}
              <button
                type="button"
                onClick={() => setGetCodeModalOpen(true)}
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                  height: 32,
                  padding: "0 12px",
                  borderRadius: 8,
                  border: `1px solid ${palette.accent}`,
                  background: palette.accent,
                  color: "#ffffff",
                  fontSize: 13,
                  fontWeight: 600,
                  cursor: "pointer",
                  boxShadow: "0 2px 8px rgba(37, 99, 235, 0.25)",
                }}
              >
                <Code2 size={14} />
                <span>Get code</span>
              </button>

              {/* Theme Cycle Toggle */}
              <button
                type="button"
                title={`Theme: ${themePref}. Click to change.`}
                onClick={() => {
                  const next: ThemePref = themePref === "frosted" ? "dark" : themePref === "dark" ? "light" : "frosted";
                  setThemePref(next);
                }}
                style={{
                  width: 32,
                  height: 32,
                  display: "grid",
                  placeItems: "center",
                  borderRadius: 8,
                  border: `1px solid ${palette.border}`,
                  background: palette.isFrosted ? "rgba(255, 255, 255, 0.85)" : palette.surface,
                  color: palette.textDim,
                  cursor: "pointer",
                }}
              >
                {palette.id === "dark" ? <Moon size={15} /> : palette.id === "frosted" ? <Sparkles size={15} style={{ color: "#2563eb" }} /> : <Sun size={15} />}
              </button>

              {/* Profile Avatar */}
              <div
                title="Aftab Alam (Lead Engineer)"
                style={{
                  width: 32,
                  height: 32,
                  borderRadius: "50%",
                  background: "linear-gradient(135deg, #2563eb, #06b6d4)",
                  color: "#ffffff",
                  display: "grid",
                  placeItems: "center",
                  fontSize: 12,
                  fontWeight: 700,
                  letterSpacing: "0.03em",
                  border: "2px solid #ffffff",
                  boxShadow: "0 2px 6px rgba(0, 0, 0, 0.1)",
                  cursor: "pointer",
                }}
              >
                AA
              </div>
            </div>
          </header>

          <main style={{ flex: 1, minWidth: 0, overflowY: view === "chat" ? "hidden" : "auto" }}>
            {main}
          </main>
        </div>

        <ApiKeyModal open={apiKeyModalOpen} onClose={() => setApiKeyModalOpen(false)} />
        <GetCodeModal
          open={getCodeModalOpen}
          onClose={() => setGetCodeModalOpen(false)}
          promptText={draft || (current?.messages.find((m) => m.role === "user")?.text) || "Synthesize an asynchronous FastAPI microservice with Pydantic validation"}
          model={model || "qwen2.5-coder:3b"}
        />
      </div>
    </ThemeContext.Provider>
  );
}
