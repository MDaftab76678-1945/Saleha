import React, { useEffect, useState, useCallback, useRef } from "react";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { Sidebar } from "./components/Sidebar";
import { Header } from "./components/Header";
import { CommandPalette, ReasoningMode } from "./components/CommandPalette";
import { HUDOverlay } from "./components/HUDOverlay";
import { WorkspaceModal, rememberWorkspace } from "./components/WorkspaceModal";
import { UserProfileModal } from "./components/UserProfileModal";
import { TerminalDrawer } from "./components/TerminalDrawer";
import { ChatView } from "./components/views/ChatView";
import { LibraryView } from "./components/views/LibraryView";
import { LabsView } from "./components/views/LabsView";
import { SwarmView } from "./components/views/SwarmView";
import { KanbanView } from "./components/views/KanbanView";
import { PersonasView } from "./components/views/PersonasView";
import { CapabilitiesView } from "./components/views/CapabilitiesView";
import { ToolboxView } from "./components/views/ToolboxView";
import { GatewaysView } from "./components/views/GatewaysView";
import { FormalVerificationView } from "./components/views/FormalVerificationView";
import { MemoryGraphView } from "./components/views/MemoryGraphView";
import { SchedulerView } from "./components/views/SchedulerView";
import { ModelsView } from "./components/views/ModelsView";
import { SettingsView } from "./components/views/SettingsView";
import { McpView } from "./components/views/McpView";
import { setApiConnection, fetchBackendStatus, executeTerminalCommand, fetchMe, signOut, getApiBaseUrl, AccountUser } from "./services/api";
import { Account, accountInitials, isAdmin, clearSession, loadSavedSession, saveSession } from "./services/account";
import { AuthScreen } from "./components/AuthScreen";
import { isTauri } from "./services/files";
import { NavTab, BackendStatus } from "./types";
import "./App.css";
import "./real-data.css";

type Theme = "dark" | "oled" | "cyber" | "light";
const THEMES: Theme[] = ["dark", "oled", "cyber", "light"];
const TABS: NavTab[] = ["chat", "library", "labs", "swarm", "office", "kanban", "personas", "capabilities", "mcp", "toolbox", "gateways", "verification", "memory_graph", "scheduler", "models", "settings"];

function readStored(key: string, fallback: string): string {
  try { return localStorage.getItem(key) || fallback; } catch { return fallback; }
}
function writeStored(key: string, value: string) {
  try { localStorage.setItem(key, value); } catch { /* storage blocked: the setting lasts this session only */ }
}

export function DesktopApp() {
  const managed = isTauri();

  // ---- navigation with back/forward -------------------------------------------------
  const [nav, setNav] = useState<{ stack: NavTab[]; index: number }>(() => {
    const saved = readStored("saleha_active_tab", "chat") as NavTab;
    return { stack: [TABS.includes(saved) ? saved : "chat"], index: 0 };
  });
  const activeTab = nav.stack[nav.index];
  useEffect(() => { writeStored("saleha_active_tab", activeTab); }, [activeTab]);

  const navigateToTab = useCallback((tab: NavTab) => {
    setNav((prev) => {
      if (prev.stack[prev.index] === tab) return prev;
      const stack = [...prev.stack.slice(0, prev.index + 1), tab];
      return { stack, index: stack.length - 1 };
    });
  }, []);
  const canGoBack = nav.index > 0;
  const canGoForward = nav.index < nav.stack.length - 1;
  const handleGoBack = useCallback(() => setNav((p) => (p.index > 0 ? { ...p, index: p.index - 1 } : p)), []);
  const handleGoForward = useCallback(() => setNav((p) => (p.index < p.stack.length - 1 ? { ...p, index: p.index + 1 } : p)), []);

  const [backendStatus, setBackendStatus] = useState<BackendStatus | null>(null);

  // ---- who is using the app ---------------------------------------------------------
  // launchToken: the engine's own token (this app started it, or paired with a local
  // one). With it the app has owner access; a signed-in account replaces it.
  const launchToken = useRef<string>("");
  const [account, setAccount] = useState<Account | null>(null);
  const [authOpen, setAuthOpen] = useState(false);

  const resolveAccount = useCallback(async (base: string) => {
    const saved = loadSavedSession();
    if (saved) {
      try {
        const user = await fetchMe(base, saved.token);
        setApiConnection(base, saved.token);
        setAccount({ mode: "user", user, token: saved.token });
        setAuthOpen(false);
        return;
      } catch {
        clearSession(); // expired or revoked: fall through
      }
    }
    if (launchToken.current) {
      setApiConnection(base, launchToken.current);
      setAccount({ mode: "owner" });
      setAuthOpen(false);
    } else {
      setAccount(null);
      setAuthOpen(true); // a server that needs an account
    }
  }, []);

  // ---- the folder Saleha works in, and its real git branch -------------------------
  const [workspacePath, setWorkspacePath] = useState<string>(() => readStored("saleha_workspace_path", ""));
  const [currentBranch, setCurrentBranch] = useState<string>("");

  const engineUp = !!backendStatus?.isHealthy;
  useEffect(() => {
    if (!workspacePath || !engineUp) { setCurrentBranch(""); return; }
    let alive = true;
    executeTerminalCommand("git rev-parse --abbrev-ref HEAD", workspacePath).then((res) => {
      if (alive) setCurrentBranch(res.success ? res.output.trim().split("\n")[0] : "");
    });
    return () => { alive = false; };
  }, [workspacePath, engineUp]);

  const handleSelectWorkspace = (newPath: string) => {
    setWorkspacePath(newPath);
    writeStored("saleha_workspace_path", newPath);
    rememberWorkspace(newPath);
  };

  // ---- modals and drawers -------------------------------------------------------------
  const [isWorkspaceModalOpen, setIsWorkspaceModalOpen] = useState(false);
  const [isUserProfileModalOpen, setIsUserProfileModalOpen] = useState(false);
  const [showTerminal, setShowTerminal] = useState(false);
  const [showFileTree, setShowFileTree] = useState(false);
  const [showArtifacts, setShowArtifacts] = useState(false);
  const [hudMode, setHudMode] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [appshotTrigger, setAppshotTrigger] = useState(0);
  const [backendError, setBackendError] = useState<string>("");
  const [summonHotkeyLabel, setSummonHotkeyLabel] = useState("Alt+Shift+Space");
  const [reasoningMode, setReasoningMode] = useState<ReasoningMode>(() => {
    const saved = readStored("saleha_reasoning_mode", "deep_proof");
    return saved === "instant" || saved === "balanced" || saved === "deep_proof" ? saved : "deep_proof";
  });
  const handleReasoningModeChange = useCallback((mode: ReasoningMode) => {
    setReasoningMode(mode);
    writeStored("saleha_reasoning_mode", mode);
    window.dispatchEvent(new CustomEvent("saleha:reasoning-mode", { detail: { mode } }));
  }, []);
  const [newChatSignal, setNewChatSignal] = useState(0);

  const startNewChat = useCallback(() => {
    navigateToTab("chat");
    setNewChatSignal((n) => n + 1);
  }, [navigateToTab]);

  // ---- read answers aloud -----------------------------------------------------------
  const [ttsEnabled, setTtsEnabled] = useState<boolean>(() => readStored("saleha_tts_enabled", "false") === "true");
  const toggleTts = () => {
    setTtsEnabled((prev) => {
      const next = !prev;
      writeStored("saleha_tts_enabled", String(next));
      if (!next && "speechSynthesis" in window) window.speechSynthesis.cancel();
      return next;
    });
  };

  // ---- theme ------------------------------------------------------------------------
  const [currentTheme, setCurrentTheme] = useState<Theme>(() => {
    const t = readStored("saleha_theme", "dark") as Theme;
    return THEMES.includes(t) ? t : "dark";
  });
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", currentTheme);
    writeStored("saleha_theme", currentTheme);
  }, [currentTheme]);
  const cycleTheme = () => setCurrentTheme((t) => THEMES[(THEMES.indexOf(t) + 1) % THEMES.length]);

  // ---- engine address ---------------------------------------------------------------
  const [serverUrl, setServerUrl] = useState<string>(() => readStored("saleha_server_url", "http://127.0.0.1:8000"));
  const handleUpdateServerUrl = async (url: string, token: string) => {
    setServerUrl(url);
    writeStored("saleha_server_url", url);
    // A different engine: its launch token is known only if given, or if it pairs (same computer).
    let launch = token;
    if (!launch) {
      try {
        const res = await fetch(`${url}/api/studio/pair`);
        if (res.ok) launch = (await res.json()).token || "";
      } catch { /* not local, or not reachable */ }
    }
    launchToken.current = launch;
    setApiConnection(url, launch);
    await resolveAccount(url);
    fetchBackendStatus().then(setBackendStatus);
  };

  const handleSignedIn = (token: string, user: AccountUser) => {
    saveSession(token, user.username);
    setApiConnection(getApiBaseUrl(), token);
    setAccount({ mode: "user", user, token });
    setAuthOpen(false);
    fetchBackendStatus().then(setBackendStatus);
  };

  const handleSignOut = async () => {
    try { await signOut(); } catch { /* already gone on the server */ }
    clearSession();
    setIsUserProfileModalOpen(false);
    if (launchToken.current) {
      setApiConnection(getApiBaseUrl(), launchToken.current);
      setAccount({ mode: "owner" });
    } else {
      setApiConnection(getApiBaseUrl(), "");
      setAccount(null);
      setAuthOpen(true);
    }
  };

  const useOwnerAccess = () => {
    clearSession();
    setApiConnection(getApiBaseUrl(), launchToken.current);
    setAccount({ mode: "owner" });
    setIsUserProfileModalOpen(false);
    setAuthOpen(false);
  };

  // ---- start the engine and keep its status fresh (runs once) ---------------------
  useEffect(() => {
    let cancelled = false;
    let pollId: ReturnType<typeof setInterval> | null = null;

    const syncStatus = async () => {
      const status = await fetchBackendStatus();
      if (!cancelled) setBackendStatus(status);
    };

    const pollHealth = () => {
      if (pollId) clearInterval(pollId);
      pollId = setInterval(async () => {
        try {
          const healthy = await invoke<boolean>("backend_health");
          if (!cancelled && healthy) {
            if (pollId) clearInterval(pollId);
            const status = await invoke<{ base_url: string; token: string }>("start_backend");
            if (cancelled) return;
            launchToken.current = status.token;
            setApiConnection(status.base_url, status.token);
            await resolveAccount(status.base_url);
            await syncStatus();
          }
        } catch {
          // keep polling until the engine finishes booting
        }
      }, 700);
    };

    (async () => {
      if (!managed) {
        // Plain browser tab (vite dev): pair with `saleha serve` on this computer.
        const base = readStored("saleha_server_url", "http://127.0.0.1:8000");
        try {
          const res = await fetch(`${base}/api/studio/pair`);
          const data = await res.json();
          if (!cancelled) launchToken.current = data.token || "";
        } catch {
          if (!cancelled) launchToken.current = "";
        }
        if (cancelled) return;
        setApiConnection(base, launchToken.current);
        await resolveAccount(base);
        if (!cancelled) await syncStatus();
        return;
      }
      try {
        const status = await invoke<{ is_running: boolean; base_url: string; token: string }>("start_backend");
        if (cancelled) return;
        setBackendError("");
        launchToken.current = status.token;
        setApiConnection(status.base_url, status.token);
        pollHealth();
      } catch (err) {
        if (!cancelled) {
          setBackendError(String(err || "Failed to start local Saleha backend."));
          await syncStatus();
        }
      }
    })();

    const unlistenPromise = managed
      ? listen<{ attempt: number; will_retry: boolean }>("backend-crashed", (event) => {
          if (cancelled) return;
          setBackendStatus((s) => (s ? { ...s, isHealthy: false } : s));
          if (event.payload.will_retry) pollHealth();
        })
      : Promise.resolve(() => {});

    const unlistenSummon = managed
      ? listen("global-summon", () => {
          if (!cancelled) setPaletteOpen(true);
        })
      : Promise.resolve(() => {});

    const unlistenAppshot = managed
      ? listen("global-appshot", () => {
          if (!cancelled) {
            setPaletteOpen(true);
            setAppshotTrigger((n) => n + 1);
          }
        })
      : Promise.resolve(() => {});

    if (managed) {
      invoke<{ summon_hotkey: string }>("get_native_capabilities")
        .then((caps) => {
          if (!cancelled && caps?.summon_hotkey) setSummonHotkeyLabel(caps.summon_hotkey);
        })
        .catch(() => {});
    }

    const telemetryInterval = setInterval(syncStatus, 8000);

    return () => {
      cancelled = true;
      if (pollId) clearInterval(pollId);
      clearInterval(telemetryInterval);
      unlistenPromise.then((unlisten) => unlisten());
      unlistenSummon.then((unlisten) => unlisten());
      unlistenAppshot.then((unlisten) => unlisten());
    };
  }, [managed, resolveAccount]);

  // ---- keyboard shortcuts (Ctrl+K, Ctrl+N, Alt+B/A/T, Alt+Left/Right) ------------------
  useEffect(() => {
    const handleGlobalKeys = (e: KeyboardEvent) => {
      const k = e.key.toLowerCase();
      if ((e.ctrlKey || e.metaKey) && k === "k") { e.preventDefault(); setPaletteOpen((p) => !p); }
      else if (e.altKey && e.shiftKey && k === " ") { e.preventDefault(); setPaletteOpen(true); }
      else if (e.altKey && e.shiftKey && k === "g") { e.preventDefault(); setPaletteOpen(true); setAppshotTrigger((n) => n + 1); }
      else if ((e.ctrlKey || e.metaKey) && k === "n") { e.preventDefault(); startNewChat(); }
      else if (e.altKey && k === "b") { e.preventDefault(); setShowFileTree((p) => !p); }
      else if (e.altKey && k === "a") { e.preventDefault(); setShowArtifacts((p) => !p); }
      else if (e.altKey && k === "t") { e.preventDefault(); setShowTerminal((p) => !p); }
      else if (e.altKey && e.key === "ArrowLeft") { e.preventDefault(); handleGoBack(); }
      else if (e.altKey && e.key === "ArrowRight") { e.preventDefault(); handleGoForward(); }
    };
    window.addEventListener("keydown", handleGlobalKeys);
    return () => window.removeEventListener("keydown", handleGlobalKeys);
  }, [handleGoBack, handleGoForward, startNewChat]);

  const openWorkspace = useRef(() => setIsWorkspaceModalOpen(true)).current;

  return (
    <div className={`desktop-app-container ${activeTab === "settings" ? "settings-fullscreen" : ""}`}>
      {hudMode && <HUDOverlay onClose={() => setHudMode(false)} />}

      <WorkspaceModal
        isOpen={isWorkspaceModalOpen}
        onClose={() => setIsWorkspaceModalOpen(false)}
        currentWorkspace={workspacePath}
        currentBranch={currentBranch}
        onSelectWorkspace={handleSelectWorkspace}
      />

      <UserProfileModal
        isOpen={isUserProfileModalOpen}
        onClose={() => setIsUserProfileModalOpen(false)}
        account={account}
        ownerAvailable={!!launchToken.current}
        onOpenSignIn={() => { setIsUserProfileModalOpen(false); setAuthOpen(true); }}
        onSignOut={handleSignOut}
        onUseOwner={useOwnerAccess}
        onAccountUpdated={(user) => setAccount((a) => (a?.mode === "user" ? { ...a, user } : a))}
        serverUrl={serverUrl}
        onUpdateServerUrl={handleUpdateServerUrl}
        managed={managed}
      />

      {authOpen && (
        <AuthScreen
          baseUrl={getApiBaseUrl()}
          onSignedIn={handleSignedIn}
          onContinueAsOwner={launchToken.current ? useOwnerAccess : undefined}
          onClose={account ? () => setAuthOpen(false) : undefined}
        />
      )}

      <CommandPalette
        isOpen={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onNavigate={(tab) => {
          navigateToTab(tab);
          setPaletteOpen(false);
        }}
        onNewChat={() => {
          startNewChat();
          setPaletteOpen(false);
        }}
        onToggleArtifacts={() => setShowArtifacts((prev) => !prev)}
        onToggleFileTree={() => setShowFileTree((prev) => !prev)}
        reasoningMode={reasoningMode}
        onChangeReasoningMode={handleReasoningModeChange}
        appshotTrigger={appshotTrigger}
        summonHotkeyLabel={summonHotkeyLabel}
      />

      {activeTab !== "settings" && (
        <Sidebar
          activeTab={activeTab}
          onSelectTab={navigateToTab}
          status={backendStatus}
          workspacePath={workspacePath}
          onSelectWorkspace={handleSelectWorkspace}
          onOpenWorkspaceModal={openWorkspace}
        />
      )}

      <div className="desktop-main-column">
        {activeTab !== "settings" && <Header
          status={backendStatus}
          workspacePath={workspacePath}
          currentBranch={currentBranch}
          onOpenWorkspaceModal={openWorkspace}
          canGoBack={canGoBack}
          canGoForward={canGoForward}
          onGoBack={handleGoBack}
          onGoForward={handleGoForward}
          showFileTree={showFileTree}
          onToggleFileTree={() => setShowFileTree((prev) => !prev)}
          showArtifacts={showArtifacts}
          onToggleArtifacts={() => setShowArtifacts((prev) => !prev)}
          showTerminal={showTerminal}
          onToggleTerminal={() => setShowTerminal((prev) => !prev)}
          ttsEnabled={ttsEnabled}
          onToggleTts={toggleTts}
          currentTheme={currentTheme}
          onCycleTheme={cycleTheme}
          onOpenUserProfile={() => setIsUserProfileModalOpen(true)}
          avatarText={accountInitials(account)}
          accountLabel={account?.mode === "user" ? account.user.display_name || account.user.username : account ? "Owner" : "Not signed in"}
          hudMode={hudMode}
          onToggleHudMode={() => setHudMode((prev) => !prev)}
          onOpenCommandPalette={() => setPaletteOpen(true)}
          onNewChat={startNewChat}
        />}

        <main className="desktop-main-workspace">
          {backendError && (
            <div className="backend-error-banner" role="alert">
              <span><strong>Backend unavailable:</strong> {backendError}</span>
              <button type="button" onClick={() => setBackendError("")}>Dismiss</button>
            </div>
          )}
          {activeTab === "chat" && (
            <ChatView
              showFileTree={showFileTree}
              onToggleFileTree={() => setShowFileTree((prev) => !prev)}
              showArtifacts={showArtifacts}
              onToggleArtifacts={() => setShowArtifacts((prev) => !prev)}
              workspacePath={workspacePath}
              ttsEnabled={ttsEnabled}
              onOpenWorkspaceModal={openWorkspace}
              newChatSignal={newChatSignal}
              backendStatus={backendStatus}
              reasoningMode={reasoningMode}
              onChangeReasoningMode={handleReasoningModeChange}
              onNavigate={navigateToTab}
              onTriggerAppshot={() => {
                setPaletteOpen(true);
                setAppshotTrigger((n) => n + 1);
              }}
              summonHotkeyLabel={summonHotkeyLabel}
            />
          )}
          {activeTab === "library" && (
            <LibraryView workspacePath={workspacePath} onOpenWorkspaceModal={openWorkspace} />
          )}
          {activeTab === "labs" && (
            <LabsView
              workspacePath={workspacePath}
              onNavigate={navigateToTab}
              onTriggerAppshot={() => {
                setPaletteOpen(true);
                setAppshotTrigger((n) => n + 1);
              }}
            />
          )}
          {(activeTab === "swarm" || activeTab === "office") && <SwarmView />}
          {activeTab === "kanban" && <KanbanView />}
          {activeTab === "personas" && <PersonasView />}
          {activeTab === "capabilities" && <CapabilitiesView admin={isAdmin(account)} />}
          {activeTab === "mcp" && <McpView admin={isAdmin(account)} />}
          {activeTab === "toolbox" && <ToolboxView />}
          {activeTab === "gateways" && <GatewaysView />}
          {activeTab === "verification" && <FormalVerificationView workspacePath={workspacePath} />}
          {activeTab === "memory_graph" && <MemoryGraphView />}
          {activeTab === "scheduler" && <SchedulerView />}
          {activeTab === "models" && <ModelsView />}
          {activeTab === "settings" && (
            <SettingsView
              account={account}
              onOpenProfile={() => setIsUserProfileModalOpen(true)}
              onOpenSignIn={() => setAuthOpen(true)}
              currentTheme={currentTheme}
              onThemeChange={setCurrentTheme}
              serverUrl={serverUrl}
              onUpdateServerUrl={handleUpdateServerUrl}
              managed={managed}
              onBackToApp={() => (canGoBack ? handleGoBack() : navigateToTab("chat"))}
              onNavigate={navigateToTab}
            />
          )}
        </main>

        <TerminalDrawer isOpen={showTerminal} onClose={() => setShowTerminal(false)} workspacePath={workspacePath} />
      </div>
    </div>
  );
}

export default DesktopApp;
