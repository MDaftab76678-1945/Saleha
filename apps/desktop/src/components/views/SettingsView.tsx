import React, { useEffect, useState } from "react";
import {
  Moon, Sun, Server, CheckCircle2, AlertCircle, HardDrive, Cpu, Globe, Zap, RotateCw, Download, User, Users,
  KeyRound, Palette, Database, Info, LogIn, Trash2, UserPlus, Save, ArrowLeft, Search, Blocks, Keyboard,
  ShieldCheck, Camera, BrainCircuit, SlidersHorizontal,
} from "lucide-react";
import {
  AccountUser, changePassword, createUser, deleteUser, fetchCloudSettings, fetchMemoryEntries, fetchProviders, getApiBaseUrl, listUsers,
  pingEngine, probeLocalOllama, ProviderStatus, saveCloudSettings, saveProviderKey, setUserRole,
} from "../../services/api";
import { Account, accountInitials, accountName, isAdmin } from "../../services/account";
import { NavTab } from "../../types";

type Theme = "dark" | "oled" | "cyber" | "light";
type Section =
  | "account"
  | "usage"
  | "people"
  | "general"
  | "appearance"
  | "shortcuts"
  | "data"
  | "plugins"
  | "models"
  | "engine"
  | "about";

interface SettingsViewProps {
  account: Account | null;
  onOpenProfile: () => void;
  onOpenSignIn: () => void;
  currentTheme: Theme;
  onThemeChange: (theme: Theme) => void;
  serverUrl: string;
  onUpdateServerUrl: (url: string, token: string) => void;
  managed: boolean;
  onBackToApp?: () => void;
  onNavigate?: (tab: NavTab) => void;
}

const MODEL_KEY = "saleha_desktop_model";

function download(name: string, data: unknown) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Notice({ n }: { n: { ok: boolean; text: string } | null }) {
  // A floating toast, never in the layout: showing or hiding it must not
  // move the settings below (that jump is what made options feel unstable).
  if (!n) return null;
  return (
    <div className="notice-toast">
      <div className={n.ok ? "save-banner-ok" : "save-banner-bad"} style={{ marginBottom: 0 }}>
        {n.ok ? <CheckCircle2 size={15} /> : <AlertCircle size={15} />} {n.text}
      </div>
    </div>
  );
}

// ---- People (admin) ----------------------------------------------------------------------
function PeopleSection({ me }: { me: Account | null }) {
  const [users, setUsers] = useState<AccountUser[] | null>(null);
  const [sessions, setSessions] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [nu, setNu] = useState({ username: "", password: "", role: "user" });
  const [resetFor, setResetFor] = useState<string | null>(null);
  const [resetPw, setResetPw] = useState("");

  const load = async () => {
    try {
      const d = await listUsers();
      setUsers(d.users);
      setSessions(d.active_sessions);
      setError("");
    } catch (err: any) {
      setError(err.message);
    }
  };
  useEffect(() => { load(); }, []);

  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); setNotice({ ok: true, text: ok }); load(); } catch (err: any) { setNotice({ ok: false, text: err.message }); }
  };

  return (
    <>
      <div className="section-card">
        <h3 className="section-title">People on this engine</h3>
        <p className="section-desc">{users ? `${users.length} account(s), ${sessions} signed in now.` : "Loading…"} Admins can add people, set API keys and manage the server.</p>
        <Notice n={notice} />
        {error && <div className="table-empty-notice">{error}</div>}
        {users && users.length === 0 && <div className="table-empty-notice">No accounts yet. Add the first one below, or create one from the sign-in screen.</div>}
        {users && users.length > 0 && (
          <div className="people-table">
            {users.map((u) => {
              const self = me?.mode === "user" && me.user.username === u.username;
              return (
                <div key={u.id} className="people-row">
                  <div className="people-avatar">{(u.display_name || u.username).slice(0, 2).toUpperCase()}</div>
                  <div className="people-info">
                    <strong>{u.display_name || u.username}{self ? " (you)" : ""}</strong>
                    <span>@{u.username}{u.email ? ` · ${u.email}` : ""} · last sign-in {u.last_login_at ? new Date(u.last_login_at).toLocaleString() : "never"}</span>
                  </div>
                  <select className="form-select people-role" value={u.role}
                    onChange={(e) => act(() => setUserRole(u.username, e.target.value), `@${u.username} is now ${e.target.value}.`)}>
                    <option value="user">Member</option>
                    <option value="admin">Admin</option>
                  </select>
                  <button className="action-btn-subtle" onClick={() => { setResetFor(resetFor === u.username ? null : u.username); setResetPw(""); }}>
                    <KeyRound size={13} /> Password
                  </button>
                  <button className="action-btn-subtle" disabled={self} title={self ? "You cannot delete yourself" : "Delete account"}
                    onClick={() => { if (confirm(`Delete @${u.username}? Their sessions end at once.`)) act(() => deleteUser(u.username), `Deleted @${u.username}.`); }}>
                    <Trash2 size={13} />
                  </button>
                  {resetFor === u.username && (
                    <div className="people-reset">
                      <input className="form-input" type="password" placeholder="New password (10+ characters)" value={resetPw} onChange={(e) => setResetPw(e.target.value)} />
                      <button className="action-btn-primary" disabled={!resetPw}
                        onClick={() => act(() => changePassword(resetPw, u.username), `Password for @${u.username} changed; their sessions were ended.`).then(() => setResetFor(null))}>
                        Set password
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="section-card">
        <h3 className="section-title"><UserPlus size={15} /> Add a person</h3>
        <div className="editor-params-row">
          <div className="editor-form-group"><label className="form-label">Username</label>
            <input className="form-input" value={nu.username} onChange={(e) => setNu({ ...nu, username: e.target.value })} /></div>
          <div className="editor-form-group"><label className="form-label">Temporary password</label>
            <input className="form-input" type="password" value={nu.password} onChange={(e) => setNu({ ...nu, password: e.target.value })} placeholder="10+ characters" /></div>
          <div className="editor-form-group"><label className="form-label">Role</label>
            <select className="form-select" value={nu.role} onChange={(e) => setNu({ ...nu, role: e.target.value })}>
              <option value="user">Member</option><option value="admin">Admin</option>
            </select></div>
        </div>
        <div className="drawer-actions-row">
          <button className="action-btn-primary" disabled={!nu.username || !nu.password}
            onClick={() => act(() => createUser(nu.username, nu.password, nu.role), `Added @${nu.username.trim().toLowerCase()}.`).then(() => setNu({ username: "", password: "", role: "user" }))}>
            <UserPlus size={14} /> Add
          </button>
        </div>
        <p className="slider-hint">People can also sign themselves up if the server is started with SALEHA_ALLOW_SIGNUP=1.</p>
      </div>
    </>
  );
}

// ---- Models & keys ---------------------------------------------------------------------
function ModelsSection({ admin }: { admin: boolean }) {
  const [models, setModels] = useState<string[]>([]);
  const [ollamaUp, setOllamaUp] = useState<boolean | null>(null);
  const [model, setModel] = useState(() => localStorage.getItem(MODEL_KEY) || "");
  const [providers, setProviders] = useState<ProviderStatus[] | null>(null);
  const [keys, setKeys] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [error, setError] = useState("");
  const [cloudOn, setCloudOn] = useState(true);
  const [cloudModels, setCloudModels] = useState<Record<string, string>>({});
  const CLOUD_IDS = ["groq", "openai", "openrouter", "deepseek", "gemini"];
  const FREE_HINTS: Record<string, string> = {
    openrouter: "Free key: openrouter.ai/keys. Free models end with :free ($0).",
    gemini: "Free quota: aistudio.google.com/apikey. Flash models are free within quota.",
  };

  useEffect(() => {
    probeLocalOllama().then((o) => { setModels(o.models.map((m) => m.name)); setOllamaUp(o.running); });
    fetchProviders().then(setProviders).catch((e) => setError(e.message));
    fetchCloudSettings().then((c) => { setCloudOn(c.enabled); setCloudModels(c.models || {}); }).catch(() => { /* old engine */ });
  }, []);

  const saveCloud = async (enabled: boolean, models: Record<string, string>) => {
    try {
      const c = await saveCloudSettings(enabled, models);
      setCloudOn(c.enabled);
      setCloudModels(c.models || {});
      setNotice({ ok: true, text: enabled ? "Cloud fallback on: a failing local model retries with your keys." : "Cloud fallback off: only local models answer." });
    } catch (err: any) {
      setNotice({ ok: false, text: err.message });
    }
  };

  const save = async (id: string, value: string) => {
    try {
      const p = await saveProviderKey(id, value);
      setProviders((list) => (list || []).map((x) => (x.id === id ? p : x)));
      setKeys((k) => ({ ...k, [id]: "" }));
      setNotice({ ok: true, text: value ? `${p.label} key saved. The engine uses it from now on.` : `${p.label} key removed.` });
    } catch (err: any) {
      setNotice({ ok: false, text: err.message });
    }
  };

  return (
    <>
      <div className="section-card">
        <h3 className="section-title">Default model</h3>
        <p className="section-desc">Used for chats, the HUD and the task board. Auto lets Saleha pick per task.</p>
        <select className="form-select" style={{ maxWidth: 360 }} value={model}
          onChange={(e) => { setModel(e.target.value); localStorage.setItem(MODEL_KEY, e.target.value); setNotice({ ok: true, text: `Default model: ${e.target.value || "Auto"}.` }); }}>
          <option value="">Auto (Saleha picks)</option>
          {models.map((m) => <option key={m} value={m}>{m}</option>)}
          {model && !models.includes(model) && <option value={model}>{model}</option>}
        </select>
        {ollamaUp === false && <p className="slider-hint">Ollama is not running, so no local models are listed.</p>}
      </div>

      <div className="section-card">
        <h3 className="section-title"><KeyRound size={15} /> Cloud model keys</h3>
        <p className="section-desc">
          {admin ? "Stored encrypted on the engine and used right away. Keys never come back to the app; you only see that one is set." : "Only an admin can change these."}
        </p>
        <Notice n={notice} />
        {error && <div className="table-empty-notice">{error}</div>}
        <div className="provider-list">
          {(providers || []).map((p) => (
            <div key={p.id} className="provider-row">
              <div className="provider-info">
                <strong>{p.label}</strong>
                <span className={p.configured ? "text-ok" : "text-dim"}>
                  {p.configured ? `Set${p.source === "environment" ? " in the server's environment" : ""} · ${p.preview}` : "Not set"}
                </span>
              </div>
              {admin && (
                <>
                  <input className="form-input" type="password" placeholder={`${p.env}`} value={keys[p.id] || ""}
                    onChange={(e) => setKeys({ ...keys, [p.id]: e.target.value })} />
                  <button className="action-btn-primary" disabled={!keys[p.id]} onClick={() => save(p.id, keys[p.id])}><Save size={13} /> Save</button>
                  {p.configured && p.source === "settings" && (
                    <button className="action-btn-subtle" onClick={() => save(p.id, "")} title="Remove"><Trash2 size={13} /></button>
                  )}
                </>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="section-card">
        <h3 className="section-title"><Zap size={15} /> Cloud fallback</h3>
        <p className="section-desc">
          When the local model fails, the engine retries with your own cloud keys above — newest first.
          The answer shows which cloud model replied. {admin ? "" : "Only an admin can change this."}
        </p>
        <Notice n={notice} />
        <label className="check-row">
          <input type="checkbox" checked={cloudOn} disabled={!admin}
            onChange={(e) => saveCloud(e.target.checked, cloudModels)} />
          <span>Fall back to cloud when local fails</span>
        </label>
        <div className="provider-list" style={{ marginTop: 8 }}>
          {CLOUD_IDS.map((id) => {
            const p = (providers || []).find((x) => x.id === id);
            return (
              <div key={id} className="provider-row">
                <div className="provider-info">
                  <strong>{p ? p.label : id}</strong>
                  <span className={p?.configured ? "text-ok" : "text-dim"}>
                    {p?.configured ? "Key set" : "No key — add it above to enable"}
                  </span>
                  {FREE_HINTS[id] && (
                    <span className="text-dim" style={{ display: "block", marginTop: 4 }}>
                      {FREE_HINTS[id]}
                    </span>
                  )}
                </div>
                {admin && (
                  <input className="form-input" placeholder="Model (empty = default)"
                    value={cloudModels[id] || ""}
                    onChange={(e) => setCloudModels({ ...cloudModels, [id]: e.target.value })}
                    onBlur={() => saveCloud(cloudOn, cloudModels)} />
                )}
              </div>
            );
          })}
          {admin && (
            <div className="slider-hint" style={{ marginTop: 8 }}>
              Free picks (click to use):
              {["qwen/qwen3.8-27b:free", "google/gemma-4-31b-it:free", "nvidia/nemotron-3.5-lightning:free"].map((m) => (
                <button key={m} className="composer-mode-btn" style={{ marginLeft: 6 }}
                  onClick={() => { const next = { ...cloudModels, openrouter: m }; setCloudModels(next); saveCloud(cloudOn, next); }}>
                  {m}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}

const PLUGIN_PREFS_KEY = "saleha_plugin_toggles_v1";

function loadPluginPrefs(): Record<string, boolean> {
  try {
    const raw = localStorage.getItem(PLUGIN_PREFS_KEY);
    if (raw) return JSON.parse(raw) as Record<string, boolean>;
  } catch { /* ignore */ }
  return {
    appshot: true,
    z3_gate: true,
    crystal_core: true,
    computer_approval: true,
    workflow_dryrun: true,
    mcp_isolation: true,
  };
}

function estimateLocalStorageKB(): string {
  try {
    let bytes = 0;
    for (let i = 0; i < localStorage.length; i += 1) {
      const k = localStorage.key(i) || "";
      bytes += (k.length + (localStorage.getItem(k) || "").length) * 2;
    }
    return `${(bytes / 1024).toFixed(1)} KB`;
  } catch {
    return "0 KB";
  }
}

/** Full-window ChatGPT-style Settings shell: Account, App, Privacy, Plugins, Coding. */
export function SettingsView(p: SettingsViewProps) {
  const admin = isAdmin(p.account);
  const [section, setSection] = useState<Section>("plugins");
  const [navQuery, setNavQuery] = useState("");
  const [pluginQuery, setPluginQuery] = useState("");
  const [pluginTab, setPluginTab] = useState<"plugins" | "features" | "mcps">("plugins");
  const [pluginPrefs, setPluginPrefs] = useState<Record<string, boolean>>(() => loadPluginPrefs());
  const [backendUrl, setBackendUrl] = useState(getApiBaseUrl() || p.serverUrl);
  const [isPinging, setIsPinging] = useState(false);
  const [pingResult, setPingResult] = useState<{ ok: boolean; message: string } | null>(null);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  const flash = (text: string, ok = true) => {
    setNotice({ ok, text });
    setTimeout(() => setNotice(null), 3500);
  };

  const togglePlugin = (id: string, label: string) => {
    setPluginPrefs((prev) => {
      const next = { ...prev, [id]: !prev[id] };
      try { localStorage.setItem(PLUGIN_PREFS_KEY, JSON.stringify(next)); } catch { /* ignore */ }
      flash(`${label}: ${next[id] ? "enabled" : "disabled"}.`);
      return next;
    });
  };

  const navGroups: { group: string; items: { id: Section; label: string; icon: React.ReactNode; show: boolean }[] }[] = [
    {
      group: "Account",
      items: [
        { id: "account", label: "Account", icon: <User size={15} />, show: true },
        { id: "usage", label: "Usage & billing", icon: <Zap size={15} />, show: true },
        { id: "people", label: "People", icon: <Users size={15} />, show: admin },
      ],
    },
    {
      group: "App",
      items: [
        { id: "general", label: "General", icon: <SlidersHorizontal size={15} />, show: true },
        { id: "appearance", label: "Appearance", icon: <Palette size={15} />, show: true },
        { id: "shortcuts", label: "Keyboard shortcuts", icon: <Keyboard size={15} />, show: true },
      ],
    },
    {
      group: "Data & Privacy",
      items: [
        { id: "data", label: "Device storage", icon: <Database size={15} />, show: true },
      ],
    },
    {
      group: "Integrations",
      items: [
        { id: "plugins", label: "Plugins", icon: <Blocks size={15} />, show: true },
      ],
    },
    {
      group: "Coding",
      items: [
        { id: "models", label: "Model Providers", icon: <Cpu size={15} />, show: true },
        { id: "engine", label: "Connections", icon: <Server size={15} />, show: true },
        { id: "about", label: "About", icon: <Info size={15} />, show: true },
      ],
    },
  ];

  const pluginCatalog: { id: string; tab: "plugins" | "features" | "mcps"; name: string; desc: string; icon: React.ReactNode; accent: string }[] = [
    { id: "z3_gate", tab: "plugins", name: "Z3 Formal Gate", desc: "Mathematical division and AST invariant verification", icon: <ShieldCheck size={18} />, accent: "emerald" },
    { id: "crystal_core", tab: "plugins", name: "Crystal Core", desc: "0-token reuse for verified parametric solutions", icon: <Zap size={18} />, accent: "cyan" },
    { id: "appshot", tab: "features", name: "Appshots (@screen)", desc: "Local active-window snapshot capture (0 cloud bytes)", icon: <Camera size={18} />, accent: "amber" },
    { id: "computer_approval", tab: "features", name: "Computer Use Approvals", desc: "Ask before every click, type, or shell command", icon: <ShieldCheck size={18} />, accent: "purple" },
    { id: "workflow_dryrun", tab: "features", name: "Workflow Dry-Run", desc: "Simulate pipeline steps safely before running", icon: <BrainCircuit size={18} />, accent: "blue" },
    { id: "mcp_isolation", tab: "mcps", name: "Isolated MCP Runtime", desc: "Run npx stdio servers outside pnpm workspace", icon: <Blocks size={18} />, accent: "rose" },
  ];

  const filteredPlugins = pluginCatalog.filter((it) => {
    if (it.tab !== pluginTab && pluginTab !== "plugins") return false;
    const q = pluginQuery.trim().toLowerCase();
    return !q || it.name.toLowerCase().includes(q) || it.desc.toLowerCase().includes(q);
  });

  const themes: Array<[Theme, string, React.ReactNode]> = [
    ["dark", "Dark", <Moon size={15} />],
    ["oled", "OLED black", <HardDrive size={15} />],
    ["cyber", "Cyber", <Cpu size={15} />],
    ["light", "Light", <Sun size={15} />],
  ];

  const qNav = navQuery.trim().toLowerCase();

  return (
    <div className="stg-shell">
      <aside className="stg-sidebar">
        <button type="button" className="stg-back-btn" onClick={() => p.onBackToApp?.()}>
          <ArrowLeft size={15} />
          <span>Back to app</span>
        </button>

        <div className="stg-search">
          <Search size={14} />
          <input
            type="text"
            placeholder="Search"
            value={navQuery}
            onChange={(e) => setNavQuery(e.target.value)}
          />
        </div>

        <button type="button" className="stg-profile-card" onClick={() => setSection("account")}>
          <div className="stg-avatar">{accountInitials(p.account)}</div>
          <div className="stg-profile-meta">
            <strong>{accountName(p.account)}</strong>
            <span>{p.account?.mode === "user" ? `@${p.account.user.username}` : "Local owner"}</span>
          </div>
        </button>

        <div className="stg-nav-scroll">
          {navGroups.map((g) => {
            const visible = g.items.filter((i) => i.show && (!qNav || i.label.toLowerCase().includes(qNav)));
            if (!visible.length) return null;
            return (
              <div key={g.group} className="stg-group">
                <div className="stg-group-label">{g.group}</div>
                {visible.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className={`stg-nav-item ${section === item.id ? "active" : ""}`}
                    onClick={() => setSection(item.id)}
                  >
                    {item.icon}
                    <span>{item.label}</span>
                  </button>
                ))}
              </div>
            );
          })}
        </div>
      </aside>

      <div className="stg-content">
        <Notice n={notice} />

        {section === "plugins" && (
          <div className="stg-pane">
            <div className="stg-pane-head">
              <div>
                <h1>Plugins</h1>
                <p>Manage plugins, safety gates, and MCPs.</p>
              </div>
              <div className="stg-head-actions">
                <button type="button" className="action-btn-secondary" onClick={() => p.onNavigate?.("mcp")}>
                  Browse MCPs
                </button>
                <button type="button" className="action-btn-primary" onClick={() => p.onNavigate?.("labs")}>
                  Workflows
                </button>
              </div>
            </div>

            <div className="stg-plugin-bar">
              <div className="stg-plugin-tabs">
                <button type="button" className={`lib-pill ${pluginTab === "plugins" ? "active" : ""}`} onClick={() => setPluginTab("plugins")}>
                  Plugins <span>{pluginCatalog.length}</span>
                </button>
                <button type="button" className={`lib-pill ${pluginTab === "features" ? "active" : ""}`} onClick={() => setPluginTab("features")}>
                  OS Features <span>{pluginCatalog.filter((x) => x.tab === "features").length}</span>
                </button>
                <button type="button" className={`lib-pill ${pluginTab === "mcps" ? "active" : ""}`} onClick={() => setPluginTab("mcps")}>
                  MCPs <span>{pluginCatalog.filter((x) => x.tab === "mcps").length}</span>
                </button>
              </div>
              <div className="lib-search-box">
                <Search size={13} />
                <input
                  type="text"
                  placeholder="Search plugins"
                  value={pluginQuery}
                  onChange={(e) => setPluginQuery(e.target.value)}
                />
              </div>
            </div>

            <div className="stg-plugin-list">
              {filteredPlugins.map((pl) => {
                const on = pluginPrefs[pl.id] !== false;
                return (
                  <div key={pl.id} className="stg-plugin-row">
                    <div className={`stg-plugin-icon acc-${pl.accent}`}>{pl.icon}</div>
                    <div className="stg-plugin-info">
                      <strong>{pl.name}</strong>
                      <span>{pl.desc}</span>
                    </div>
                    <button
                      type="button"
                      role="switch"
                      aria-checked={on}
                      className={`stg-switch ${on ? "on" : ""}`}
                      onClick={() => togglePlugin(pl.id, pl.name)}
                    >
                      <span className="stg-switch-knob" />
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {section === "account" && (
          <div className="stg-pane">
            <div className="stg-pane-head">
              <div>
                <h1>Account</h1>
                <p>Manage your local profile and sign-in session.</p>
              </div>
            </div>
            <div className="section-card">
              {p.account?.mode === "user" ? (
                <>
                  <div className="account-summary">
                    <div className="people-avatar big">{accountInitials(p.account)}</div>
                    <div>
                      <strong>{accountName(p.account)}</strong>
                      <div className="text-dim">@{p.account.user.username} · {p.account.user.role === "admin" ? "Admin" : "Member"}{p.account.user.email ? ` · ${p.account.user.email}` : ""}</div>
                    </div>
                  </div>
                  <div className="drawer-actions-row" style={{ justifyContent: "flex-start" }}>
                    <button className="action-btn-primary" onClick={p.onOpenProfile}>Edit profile, password, sign out</button>
                  </div>
                </>
              ) : (
                <>
                  <p className="section-desc">
                    {p.account?.mode === "owner"
                      ? "Owner access active: this desktop app started the local engine with full control and zero cloud login."
                      : "Not signed in."}
                  </p>
                  <button className="action-btn-primary" onClick={p.onOpenSignIn}><LogIn size={14} /> Sign in or create an account</button>
                </>
              )}
            </div>
          </div>
        )}

        {section === "usage" && (
          <div className="stg-pane">
            <div className="stg-pane-head">
              <div>
                <h1>Usage &amp; billing</h1>
                <p>Local-first execution means zero per-token API charges.</p>
              </div>
            </div>
            <div className="section-card">
              <div className="stg-stat-grid">
                <div className="stg-stat"><span>Local API Cost</span><strong>$0.00</strong></div>
                <div className="stg-stat"><span>Cloud Egress</span><strong>0 bytes</strong></div>
                <div className="stg-stat"><span>Device Storage</span><strong>{estimateLocalStorageKB()}</strong></div>
              </div>
              <p className="section-desc" style={{ marginTop: 12 }}>Cloud charges apply only if you explicitly enable and configure a cloud provider key under Model Providers.</p>
            </div>
          </div>
        )}

        {section === "general" && (
          <div className="stg-pane">
            <div className="stg-pane-head">
              <div>
                <h1>General</h1>
                <p>Core desktop behavior and local engine status.</p>
              </div>
            </div>
            <div className="section-card">
              <p className="section-desc">Active engine: <code>{getApiBaseUrl()}</code></p>
              <p className="section-desc">Mode: {p.managed ? "Managed desktop sidecar / dev .venv backend" : "Browser connected to local server"}</p>
            </div>
          </div>
        )}

        {section === "shortcuts" && (
          <div className="stg-pane">
            <div className="stg-pane-head">
              <div>
                <h1>Keyboard shortcuts</h1>
                <p>System-wide and in-app shortcuts.</p>
              </div>
            </div>
            <div className="section-card">
              <div className="stg-shortcut-list">
                {[
                  ["Alt+Shift+Space", "Global summon overlay anywhere in Windows"],
                  ["Alt+Shift+G", "Local window snapshot (@screen Appshot)"],
                  ["Ctrl+K", "Open universal command palette"],
                  ["Ctrl+N", "Start a new chat"],
                  ["Alt+B", "Toggle files & chats drawer"],
                  ["Alt+A", "Toggle artifacts preview"],
                  ["Alt+T", "Toggle terminal drawer"],
                  ["Alt+Left / Right", "Navigate back / forward"],
                ].map(([keys, desc]) => (
                  <div key={keys} className="stg-shortcut-row">
                    <span>{desc}</span>
                    <kbd className="kbd-shortcut">{keys}</kbd>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {section === "people" && admin && <div className="stg-pane"><PeopleSection me={p.account} /></div>}
        {section === "models" && <div className="stg-pane"><ModelsSection admin={admin} /></div>}

        {section === "appearance" && (
          <div className="stg-pane">
            <div className="stg-pane-head">
              <div>
                <h1>Appearance</h1>
                <p>Choose your surface theme — saved locally.</p>
              </div>
            </div>
            <div className="section-card">
              <div className="theme-toggle-row">
                {themes.map(([id, label, icon]) => (
                  <button key={id} className={`theme-chip ${p.currentTheme === id ? "active" : ""}`} onClick={() => p.onThemeChange(id)}>
                    {icon} {label}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {section === "engine" && (
          <div className="stg-pane">
            <div className="stg-pane-head">
              <div>
                <h1>Connections</h1>
                <p>{p.managed ? "Desktop app starts its own local engine automatically." : "Connected to `saleha serve`."}</p>
              </div>
            </div>
            <div className="section-card">
              <label className="form-label">Engine address</label>
              <div className="directory-input-group">
                <Globe size={14} className="input-icon-dim text-cyan" />
                <input type="text" className="styled-directory-input" value={backendUrl} onChange={(e) => setBackendUrl(e.target.value)} placeholder="http://127.0.0.1:8000" />
                <button type="button" className="directory-open-btn" disabled={isPinging}
                  onClick={async () => { setIsPinging(true); setPingResult(await pingEngine(backendUrl)); setIsPinging(false); }}>
                  {isPinging ? <RotateCw size={12} className="spinning" /> : <Zap size={12} />}<span>Test</span>
                </button>
              </div>
              {pingResult && (
                <span className="slider-hint" style={{ color: pingResult.ok ? "#34d399" : "#f87171", marginTop: 6, display: "inline-flex", gap: 6, alignItems: "center" }}>
                  {pingResult.ok ? <CheckCircle2 size={12} /> : <AlertCircle size={12} />} {pingResult.message}
                </span>
              )}
              <div className="drawer-actions-row" style={{ justifyContent: "flex-start" }}>
                <button className="action-btn-primary" onClick={() => { p.onUpdateServerUrl(backendUrl.trim().replace(/\/+$/, ""), ""); flash(`Now using ${backendUrl.trim()}.`); }}>
                  <Server size={14} /> Connect
                </button>
              </div>
            </div>
          </div>
        )}

        {section === "data" && (
          <div className="stg-pane">
            <div className="stg-pane-head">
              <div>
                <h1>Device storage</h1>
                <p>Everything stays on your device ({estimateLocalStorageKB()} used in app storage).</p>
              </div>
            </div>
            <div className="section-card">
              <div className="danger-zone-actions">
                <button className="action-btn-secondary" onClick={() => {
                  const sessions = JSON.parse(localStorage.getItem("saleha_desktop_sessions") || "[]");
                  download(`saleha-chats-${new Date().toISOString().slice(0, 10)}.json`, sessions);
                  flash(`Exported ${sessions.length} chat(s).`);
                }}><Download size={14} /> Export chats (JSON)</button>
                <button className="action-btn-secondary" onClick={async () => {
                  try {
                    const entries = await fetchMemoryEntries();
                    download(`saleha-memory-${new Date().toISOString().slice(0, 10)}.json`, entries);
                    flash(`Exported ${entries.length} memory entries.`);
                  } catch (err: any) { flash(`Could not read the memory store: ${err.message}`, false); }
                }}><Download size={14} /> Export memory (JSON)</button>
              </div>
            </div>
          </div>
        )}

        {section === "about" && (
          <div className="stg-pane">
            <div className="stg-pane-head">
              <div>
                <h1>About Saleha</h1>
                <p>Local-first autonomous software engineering desktop.</p>
              </div>
            </div>
            <div className="section-card">
              <p className="section-desc">Engine: <code>{getApiBaseUrl()}</code></p>
              <p className="section-desc">License: MIT · Privacy: 0 cloud bytes by default</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
