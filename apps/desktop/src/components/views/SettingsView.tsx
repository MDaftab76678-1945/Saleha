import React, { useEffect, useState } from "react";
import {
  Moon, Sun, Server, CheckCircle2, AlertCircle, HardDrive, Cpu, Globe, Zap, RotateCw, Download, User, Users,
  KeyRound, Palette, Database, Info, LogIn, Trash2, UserPlus, Save,
} from "lucide-react";
import {
  AccountUser, changePassword, createUser, deleteUser, fetchCloudSettings, fetchMemoryEntries, fetchProviders, getApiBaseUrl, listUsers,
  pingEngine, probeLocalOllama, ProviderStatus, saveCloudSettings, saveProviderKey, setUserRole,
} from "../../services/api";
import { Account, accountName, isAdmin } from "../../services/account";

type Theme = "dark" | "oled" | "cyber" | "light";
type Section = "account" | "people" | "models" | "appearance" | "engine" | "data" | "about";

interface SettingsViewProps {
  account: Account | null;
  onOpenProfile: () => void;
  onOpenSignIn: () => void;
  currentTheme: Theme;
  onThemeChange: (theme: Theme) => void;
  serverUrl: string;
  onUpdateServerUrl: (url: string, token: string) => void;
  managed: boolean;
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

/** Settings: account, people, models and keys, look, engine, data. */
export function SettingsView(p: SettingsViewProps) {
  const admin = isAdmin(p.account);
  const [section, setSection] = useState<Section>("account");
  const [backendUrl, setBackendUrl] = useState(getApiBaseUrl() || p.serverUrl);
  const [isPinging, setIsPinging] = useState(false);
  const [pingResult, setPingResult] = useState<{ ok: boolean; message: string } | null>(null);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  const flash = (text: string, ok = true) => {
    setNotice({ ok, text });
    setTimeout(() => setNotice(null), 3500);
  };

  const sections: Array<[Section, string, React.ReactNode, boolean]> = [
    ["account", "Account", <User size={15} />, true],
    ["people", "People", <Users size={15} />, admin],
    ["models", "Models & keys", <Cpu size={15} />, true],
    ["appearance", "Appearance", <Palette size={15} />, true],
    ["engine", "Engine", <Server size={15} />, true],
    ["data", "Your data", <Database size={15} />, true],
    ["about", "About", <Info size={15} />, true],
  ];

  const themes: Array<[Theme, string, React.ReactNode]> = [
    ["dark", "Dark", <Moon size={15} />],
    ["oled", "OLED black", <HardDrive size={15} />],
    ["cyber", "Cyber", <Cpu size={15} />],
    ["light", "Light", <Sun size={15} />],
  ];

  return (
    <div className="view-page-container">
      <div className="view-header">
        <div>
          <h2 className="view-title">Settings</h2>
          <p className="view-subtitle">Signed in as {accountName(p.account)}{admin ? " (admin)" : ""} on {getApiBaseUrl()}.</p>
        </div>
      </div>

      <div className="settings-layout">
        <nav className="settings-nav">
          {sections.filter(([, , , show]) => show).map(([id, label, icon]) => (
            <button key={id} className={`settings-nav-btn ${section === id ? "active" : ""}`} onClick={() => setSection(id)}>
              {icon}<span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="settings-cards-list">
          <Notice n={notice} />

          {section === "account" && (
            <div className="section-card">
              <h3 className="section-title">Account</h3>
              {p.account?.mode === "user" ? (
                <>
                  <div className="account-summary">
                    <div className="people-avatar big">{(p.account.user.display_name || p.account.user.username).slice(0, 2).toUpperCase()}</div>
                    <div>
                      <strong>{p.account.user.display_name || p.account.user.username}</strong>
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
                      ? "You are using owner access: this app started the engine, so it has full control without an account. Sign in to use your own account (for example on a shared Saleha server)."
                      : "Not signed in."}
                  </p>
                  <button className="action-btn-primary" onClick={p.onOpenSignIn}><LogIn size={14} /> Sign in or create an account</button>
                </>
              )}
            </div>
          )}

          {section === "people" && admin && <PeopleSection me={p.account} />}
          {section === "models" && <ModelsSection admin={admin} />}

          {section === "appearance" && (
            <div className="section-card">
              <h3 className="section-title">Appearance</h3>
              <p className="section-desc">Applies right away and is remembered.</p>
              <div className="theme-toggle-row">
                {themes.map(([id, label, icon]) => (
                  <button key={id} className={`theme-chip ${p.currentTheme === id ? "active" : ""}`} onClick={() => p.onThemeChange(id)}>
                    {icon} {label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {section === "engine" && (
            <div className="section-card">
              <h3 className="section-title">Engine</h3>
              <p className="section-desc">
                {p.managed
                  ? "The desktop app starts its own Saleha engine. Point it at your Saleha server instead to work there; you will sign in on that server."
                  : "This window talks to `saleha serve` or a Saleha server."}
              </p>
              <label className="form-label">Engine address</label>
              <div className="directory-input-group">
                <Globe size={14} className="input-icon-dim text-cyan" />
                <input type="text" className="styled-directory-input" value={backendUrl} onChange={(e) => setBackendUrl(e.target.value)} placeholder="https://saleha.example.com" />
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
          )}

          {section === "data" && (
            <div className="section-card">
              <h3 className="section-title">Your data</h3>
              <p className="section-desc">Chats are kept in this app. Memory entries live in the engine's store.</p>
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
          )}

          {section === "about" && (
            <div className="section-card">
              <h3 className="section-title">About</h3>
              <p className="section-desc">Saleha desktop. Engine: {getApiBaseUrl()}.</p>
              <p className="section-desc">Keyboard: Ctrl+K commands · Ctrl+N new chat · Alt+B files · Alt+A artifacts · Alt+T terminal · Alt+←/→ back/forward.</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
