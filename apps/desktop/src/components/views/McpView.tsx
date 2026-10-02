import { useEffect, useMemo, useState } from "react";
import {
  Server, Plus, Play, Square, Trash2, Search, Download, ChevronDown, ChevronRight, CheckCircle2, AlertCircle,
  RotateCw, X, Wrench, ExternalLink, Globe, TerminalSquare,
} from "lucide-react";
import {
  addMcpServer, callMcpTool, fetchMcpInstalled, fetchMcpUpdates, getJSON, installMcpFromCatalog, installMcpFromRegistry, McpServerStatus,
  McpTool, McpUpdate, RegistryServer, removeMcpServer, searchMcpRegistry, startMcpServer, stopMcpServer, updateMcpServer,
} from "../../services/api";

type Tab = "installed" | "discover" | "catalog";
interface CatalogItem { name: string; description: string; category: string; transport: string; command: string; launch_command_found: boolean }

function parsePairs(text: string, sep: "=" | ":"): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of text.split("\n")) {
    const i = line.indexOf(sep);
    if (i > 0) out[line.slice(0, i).trim()] = line.slice(i + 1).trim();
  }
  return out;
}

// ---- trying one tool -------------------------------------------------------------------
function ToolRunner({ server, tool }: { server: string; tool: McpTool }) {
  const props: Record<string, any> = tool.inputSchema?.properties || {};
  const required: string[] = tool.inputSchema?.required || [];
  const [values, setValues] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [out, setOut] = useState<{ ok: boolean; text: string } | null>(null);

  const run = async () => {
    const args: Record<string, any> = {};
    try {
      for (const [k, spec] of Object.entries(props)) {
        const v = values[k];
        if (v === undefined || v === "") continue;
        const t = spec?.type;
        args[k] = t === "number" || t === "integer" ? Number(v) : t === "boolean" ? v === "true" : t === "object" || t === "array" ? JSON.parse(v) : v;
      }
    } catch (err: any) {
      setOut({ ok: false, text: `A value is not valid JSON: ${err.message}` });
      return;
    }
    setBusy(true);
    try {
      const r = await callMcpTool(server, tool.name, args);
      setOut({ ok: !r.is_error, text: r.text || JSON.stringify(r.result, null, 2) });
    } catch (err: any) {
      setOut({ ok: false, text: err.message });
    }
    setBusy(false);
  };

  return (
    <div className="mcp-tool-runner">
      {Object.entries(props).map(([k, spec]) => (
        <label key={k} className="mcp-tool-field">
          <span><code>{k}</code>{required.includes(k) ? " *" : ""} <span className="text-dim">{spec?.type || ""}{spec?.description ? ` · ${spec.description}` : ""}</span></span>
          {spec?.type === "boolean" ? (
            <select className="form-select" value={values[k] || ""} onChange={(e) => setValues({ ...values, [k]: e.target.value })}>
              <option value="">—</option><option value="true">true</option><option value="false">false</option>
            </select>
          ) : spec?.type === "object" || spec?.type === "array" ? (
            <textarea className="form-textarea" rows={2} placeholder="JSON" value={values[k] || ""} onChange={(e) => setValues({ ...values, [k]: e.target.value })} />
          ) : (
            <input className="form-input" value={values[k] || ""} onChange={(e) => setValues({ ...values, [k]: e.target.value })}
              placeholder={spec?.enum ? spec.enum.join(" | ") : spec?.default !== undefined ? String(spec.default) : ""} />
          )}
        </label>
      ))}
      <button className="action-btn-primary" onClick={run} disabled={busy}>
        {busy ? <RotateCw size={13} className="spinning" /> : <Play size={13} />} Run {tool.name}
      </button>
      {out && <pre className={`mcp-tool-output ${out.ok ? "" : "is-error"}`}>{out.text}</pre>}
    </div>
  );
}

// ---- one installed server ----------------------------------------------------------------
function ServerCard({ s, admin, onChanged, update }: { s: McpServerStatus; admin: boolean; onChanged: () => void; update?: McpUpdate }) {
  const [open, setOpen] = useState(false);
  const [tryTool, setTryTool] = useState<string | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const act = async (label: string, fn: () => Promise<unknown>) => {
    setBusy(label);
    setError("");
    try { await fn(); } catch (err: any) { setError(err.message); }
    setBusy("");
    onChanged();
  };

  const where = s.transport === "http" ? s.url : [s.command, ...s.args].join(" ");
  return (
    <div className={`mcp-card ${s.running ? "is-running" : ""}`}>
      <div className="mcp-card-header">
        <div className="mcp-title-group">
          {s.transport === "http" ? <Globe size={18} className="text-accent" /> : <TerminalSquare size={18} className="text-accent" />}
          <div>
            <h3 className="mcp-name">{s.name}</h3>
            <span className="mcp-transport-badge">{s.transport === "http" ? "HTTP" : "STDIO"} · {s.source.startsWith("registry:") ? "MCP Registry" : s.source}</span>
          </div>
        </div>
        <span className={`mcp-status-pill ${s.running ? "connected" : "disconnected"}`}>
          {busy ? <><RotateCw size={12} className="spinning" /> {busy}…</> : s.running ? <><CheckCircle2 size={12} /> Running · {s.tools.length} tools</> : s.error ? <><AlertCircle size={12} /> Failed</> : "Stopped"}
        </span>
      </div>
      {(s.server_info?.title || s.server_info?.name || s.description) && (
        <p className="plugin-desc">{s.server_info?.title || s.server_info?.name ? `${s.server_info.title || s.server_info.name} ${s.server_info.version || ""} · ` : ""}{s.description}</p>
      )}
      <code className="mcp-command-code" title={where}>{where}</code>
      {(error || (!s.running && s.error)) && (
        <div className="mcp-error">{error || s.error}{s.log.length > 0 && <pre>{s.log.slice(-5).join("\n")}</pre>}</div>
      )}

      {update?.update_available && (
        <div className="mcp-update-banner">
          <span>v{update.current || "?"} → v{update.latest} on the Registry</span>
          {admin && <button className="action-btn-primary" disabled={!!busy} onClick={() => act("Updating", () => updateMcpServer(s.name))}><Download size={12} /> Update</button>}
        </div>
      )}
      <div className="mcp-actions">
        {admin && (s.running
          ? <button className="action-btn-subtle" disabled={!!busy} onClick={() => act("Stopping", () => stopMcpServer(s.name))}><Square size={12} /> Stop</button>
          : <button className="action-btn-primary" disabled={!!busy} onClick={() => act("Starting", () => startMcpServer(s.name))}><Play size={12} /> Start</button>)}
        {s.running && (
          <button className="action-btn-subtle" onClick={() => setOpen(!open)}>
            {open ? <ChevronDown size={12} /> : <ChevronRight size={12} />} Tools ({s.tools.length})
          </button>
        )}
        {admin && (
          <button className="action-btn-subtle" disabled={!!busy} title="Remove"
            onClick={() => { if (confirm(`Remove the MCP server '${s.name}'?`)) act("Removing", () => removeMcpServer(s.name)); }}>
            <Trash2 size={12} />
          </button>
        )}
      </div>

      {open && s.running && (
        <div className="mcp-tool-list">
          {s.tools.map((t) => (
            <div key={t.name} className="mcp-tool-item">
              <div className="mcp-tool-head" onClick={() => setTryTool(tryTool === t.name ? null : t.name)}>
                <Wrench size={12} /> <strong>{t.name}</strong>
                <span className="text-dim">{t.description}</span>
                <span className="mcp-try">{tryTool === t.name ? "Close" : "Try"}</span>
              </div>
              {tryTool === t.name && <ToolRunner server={s.name} tool={t} />}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ---- add a server by hand ------------------------------------------------------------------
function AddServerModal({ onClose, onAdded }: { onClose: () => void; onAdded: () => void }) {
  const [f, setF] = useState({ name: "", transport: "stdio", command: "npx", args: "-y @modelcontextprotocol/server-everything", url: "", env: "", headers: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      await addMcpServer({
        name: f.name.trim(), transport: f.transport, command: f.command, args: f.args, url: f.url,
        env: parsePairs(f.env, "="), headers: parsePairs(f.headers, ":"), start: true,
      });
      onAdded();
      onClose();
    } catch (err: any) {
      setError(err.message);
      onAdded();
    }
    setBusy(false);
  };
  return (
    <div className="modal-backdrop-overlay" onClick={onClose}>
      <div className="workspace-modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header-row">
          <div className="modal-title-with-icon"><Plus size={18} className="text-cyan" /><div>
            <h3 className="modal-title">Add an MCP server</h3>
            <p className="modal-subtitle">A local program (stdio) or a remote URL (Streamable HTTP).</p></div></div>
          <button className="icon-close-btn" onClick={onClose}><X size={16} /></button>
        </div>
        <div className="mcp-form">
          <label>Name<input className="form-input" value={f.name} placeholder="e.g. github" onChange={(e) => setF({ ...f, name: e.target.value.toLowerCase() })} /></label>
          <div className="auth-tabs">
            <button className={f.transport === "stdio" ? "active" : ""} onClick={() => setF({ ...f, transport: "stdio" })}>Local program</button>
            <button className={f.transport === "http" ? "active" : ""} onClick={() => setF({ ...f, transport: "http" })}>Remote URL</button>
          </div>
          {f.transport === "stdio" ? (
            <>
              <label>Command<input className="form-input" value={f.command} onChange={(e) => setF({ ...f, command: e.target.value })} placeholder="npx, uvx, python, docker…" /></label>
              <label>Arguments<input className="form-input" value={f.args} onChange={(e) => setF({ ...f, args: e.target.value })} /></label>
              <label>Environment variables <span className="text-dim">(one per line, KEY=value)</span>
                <textarea className="form-textarea" rows={3} value={f.env} onChange={(e) => setF({ ...f, env: e.target.value })} placeholder="GITHUB_PERSONAL_ACCESS_TOKEN=ghp_…" /></label>
            </>
          ) : (
            <>
              <label>URL<input className="form-input" value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} placeholder="https://example.com/mcp" /></label>
              <label>Headers <span className="text-dim">(one per line, Name: value)</span>
                <textarea className="form-textarea" rows={3} value={f.headers} onChange={(e) => setF({ ...f, headers: e.target.value })} placeholder="Authorization: Bearer …" /></label>
            </>
          )}
          {error && <div className="auth-error"><AlertCircle size={14} /> {error}</div>}
          <button className="action-btn-primary" onClick={submit} disabled={busy || !f.name.trim()}>
            {busy ? <><RotateCw size={14} className="spinning" /> Starting… (the first start can download the server)</> : <><Plus size={14} /> Add and start</>}
          </button>
        </div>
      </div>
    </div>
  );
}

// ---- install from the MCP Registry ---------------------------------------------------------
function InstallModal({ entry, onClose, onInstalled }: { entry: RegistryServer; onClose: () => void; onInstalled: () => void }) {
  const firstOk = Math.max(0, entry.options.findIndex((o) => o.available));
  const [option, setOption] = useState(firstOk);
  const [name, setName] = useState(entry.name.split("/").pop()!.toLowerCase().replace(/[^a-z0-9_-]+/g, "-").slice(0, 48));
  const [values, setValues] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const opt = entry.options[option];

  const install = async () => {
    setBusy(true);
    setError("");
    try {
      await installMcpFromRegistry(entry, option, name, values);
      onInstalled();
      onClose();
    } catch (err: any) {
      setError(err.message);
      onInstalled();
    }
    setBusy(false);
  };

  return (
    <div className="modal-backdrop-overlay" onClick={onClose}>
      <div className="workspace-modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header-row">
          <div className="modal-title-with-icon"><Download size={18} className="text-cyan" /><div>
            <h3 className="modal-title">Install {entry.title}</h3>
            <p className="modal-subtitle">{entry.name} · v{entry.version}</p></div></div>
          <button className="icon-close-btn" onClick={onClose}><X size={16} /></button>
        </div>
        <div className="mcp-form">
          <p className="section-desc">{entry.description}</p>
          <label>How to run it</label>
          <div className="mcp-options">
            {entry.options.map((o, i) => (
              <label key={i} className={`mcp-option ${o.available ? "" : "is-off"}`}>
                <input type="radio" checked={option === i} disabled={!o.available} onChange={() => { setOption(i); setValues({}); }} />
                <span><strong>{o.kind}</strong> {o.transport === "http" ? o.url : [o.command, ...o.args].join(" ")}
                  {!o.available && <em> — {o.reason}</em>}</span>
              </label>
            ))}
          </div>
          <label>Name on this engine<input className="form-input" value={name} onChange={(e) => setName(e.target.value.toLowerCase())} /></label>
          {opt?.inputs.map((inp) => (
            <label key={`${inp.kind}-${inp.name}`}>
              {inp.name}{inp.required ? " *" : ""} <span className="text-dim">{inp.kind === "env" ? "environment variable" : inp.kind === "header" ? "header value" : "argument"}{inp.description ? ` · ${inp.description}` : ""}</span>
              <input className="form-input" type={inp.secret ? "password" : "text"} placeholder={inp.default}
                value={values[inp.name] || ""} onChange={(e) => setValues({ ...values, [inp.name]: e.target.value })} />
            </label>
          ))}
          {error && <div className="auth-error"><AlertCircle size={14} /> {error}</div>}
          <button className="action-btn-primary" onClick={install} disabled={busy || !opt?.available}>
            {busy ? <><RotateCw size={14} className="spinning" /> Installing and starting…</> : <><Download size={14} /> Install and start</>}
          </button>
          {entry.repository && <a className="mcp-link" href={entry.repository} target="_blank" rel="noreferrer"><ExternalLink size={12} /> Source code</a>}
        </div>
      </div>
    </div>
  );
}

/** MCP servers: what is installed (start, stop, try tools), the official MCP Registry, and Saleha's catalog. */
export function McpView({ admin }: { admin: boolean }) {
  const [tab, setTab] = useState<Tab>("installed");
  const [installed, setInstalled] = useState<McpServerStatus[] | null>(null);
  const [loadError, setLoadError] = useState("");
  const [adding, setAdding] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<RegistryServer[] | null>(null);
  const [cursor, setCursor] = useState("");
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [installing, setInstalling] = useState<RegistryServer | null>(null);
  const [updates, setUpdates] = useState<Record<string, McpUpdate> | null>(null);
  const [checkingUpdates, setCheckingUpdates] = useState(false);
  const [catalog, setCatalog] = useState<CatalogItem[] | null>(null);
  const [catalogBusy, setCatalogBusy] = useState("");
  const [catalogMsg, setCatalogMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const load = async () => {
    try { setInstalled(await fetchMcpInstalled()); setLoadError(""); } catch (err: any) { setLoadError(err.message); }
  };
  useEffect(() => { load(); }, []);
  useEffect(() => {
    if (tab === "catalog" && !catalog) getJSON<{ servers: CatalogItem[] }>("/api/mcp/servers").then((d) => setCatalog(d.servers)).catch(() => setCatalog([]));
    if (tab === "discover" && !results && !searching) runSearch("", false);
  }, [tab]); // eslint-disable-line react-hooks/exhaustive-deps

  const runSearch = async (q: string, more: boolean) => {
    setSearching(true);
    setSearchError("");
    try {
      const r = await searchMcpRegistry(q, more ? cursor : "");
      setResults(more ? [...(results || []), ...r.servers] : r.servers);
      setCursor(r.next_cursor);
    } catch (err: any) {
      setSearchError(err.message);
    }
    setSearching(false);
  };

  const installedNames = useMemo(() => new Set((installed || []).map((s) => s.name)), [installed]);
  const running = (installed || []).filter((s) => s.running).length;

  return (
    <div className="view-page-container">
      <div className="view-header">
        <div>
          <h2 className="view-title">MCP servers</h2>
          <p className="view-subtitle">
            Connect Saleha to other tools through the Model Context Protocol. Running servers' tools join Saleha's tool list.
            {installed ? ` ${installed.length} installed, ${running} running.` : ""}
          </p>
        </div>
        {admin && <button className="action-btn-primary" onClick={() => setAdding(true)}><Plus size={15} /> Add server</button>}
      </div>

      <div className="capabilities-subtabs-row" style={{ marginBottom: 16 }}>
        <button className={`subtab-btn ${tab === "installed" ? "active" : ""}`} onClick={() => setTab("installed")}><Server size={14} /><span>Installed{installed ? ` (${installed.length})` : ""}</span></button>
        <button className={`subtab-btn ${tab === "discover" ? "active" : ""}`} onClick={() => setTab("discover")}><Search size={14} /><span>Discover (MCP Registry)</span></button>
        <button className={`subtab-btn ${tab === "catalog" ? "active" : ""}`} onClick={() => setTab("catalog")}><Download size={14} /><span>Saleha catalog</span></button>
      </div>

      {!admin && <div className="table-empty-notice">Only an admin can add, start or remove servers. You can use the tools of running servers.</div>}

      {tab === "installed" && (
        <>
          {loadError && <div className="table-empty-notice">{loadError}</div>}
          {installed && installed.length === 0 && (
            <div className="table-empty-notice">No MCP servers yet. Find one in Discover, install one from the Saleha catalog, or add your own.</div>
          )}
          {(installed || []).some((s) => s.source.startsWith("registry:")) && (
            <div className="plugins-toolbar-row">
              <button
                className="action-btn-subtle"
                disabled={checkingUpdates}
                onClick={async () => {
                  setCheckingUpdates(true);
                  try {
                    const list = await fetchMcpUpdates();
                    setUpdates(Object.fromEntries(list.map((u) => [u.name, u])));
                  } catch { setUpdates({}); }
                  setCheckingUpdates(false);
                }}
              >
                {checkingUpdates ? <RotateCw size={13} className="spinning" /> : <Download size={13} />}
                <span>{checkingUpdates ? "Checking the Registry…" : updates ? "Check again" : "Check for updates"}</span>
              </button>
              {updates && Object.values(updates).some((u) => u.update_available) && (
                <span className="slider-hint">Updates available — see the cards below.</span>
              )}
            </div>
          )}
          <div className="mcp-cards-grid">
            {(installed || []).map((s) => <ServerCard key={s.name} s={s} admin={admin} onChanged={load} update={updates?.[s.name]} />)}
          </div>
        </>
      )}

      {tab === "discover" && (
        <>
          <form className="plugins-toolbar-row" onSubmit={(e) => { e.preventDefault(); runSearch(query, false); }}>
            <div className="plugins-search-box" style={{ flex: 1 }}>
              <Search size={14} className="text-dim" />
              <input className="plugin-search-input" placeholder="Search thousands of MCP servers: github, postgres, slack, browser…" value={query} onChange={(e) => setQuery(e.target.value)} />
            </div>
            <button className="action-btn-primary" type="submit" disabled={searching}>{searching ? <RotateCw size={14} className="spinning" /> : <Search size={14} />} Search</button>
          </form>
          <p className="slider-hint">From the official MCP Registry (registry.modelcontextprotocol.io). It can be slow to answer.</p>
          {searchError && <div className="table-empty-notice">{searchError}</div>}
          {results && results.length === 0 && !searching && <div className="table-empty-notice">Nothing found.</div>}
          <div className="plugins-grid">
            {(results || []).map((r) => (
              <div key={`${r.name}@${r.version}`} className="plugin-card">
                <div className="plugin-card-header">
                  <div className="plugin-icon-wrap"><Server size={18} className="text-cyan" /></div>
                  <div className="plugin-info">
                    <div className="plugin-title-row"><h3 className="plugin-title">{r.title}</h3><span className="plugin-version">v{r.version}</span></div>
                    <span className="plugin-author">{r.name}</span>
                  </div>
                </div>
                <p className="plugin-desc">{r.description}</p>
                <div className="plugin-card-footer">
                  <div className="plugin-meta">
                    {r.options.map((o, i) => <span key={i} className={`plugin-cat-tag ${o.available ? "" : "is-off"}`} title={o.reason}>{o.kind}</span>)}
                  </div>
                  {admin && (
                    <button className="plugin-install-btn install" disabled={!r.options.some((o) => o.available)}
                      title={r.options.some((o) => o.available) ? "" : r.options[0]?.reason} onClick={() => setInstalling(r)}>
                      <Download size={13} /><span>Install</span>
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
          {cursor && results && results.length > 0 && (
            <button className="action-btn-secondary" style={{ marginTop: 12 }} onClick={() => runSearch(query, true)} disabled={searching}>Load more</button>
          )}
        </>
      )}

      {tab === "catalog" && (
        <>
          <p className="slider-hint">Well-known servers Saleha knows how to start. Many need a key (set it after installing, or add the server by hand with its environment variables).</p>
          {catalogMsg && <div className={catalogMsg.ok ? "save-banner-ok" : "save-banner-bad"}>{catalogMsg.ok ? <CheckCircle2 size={15} /> : <AlertCircle size={15} />} {catalogMsg.text}</div>}
          <div className="mcp-cards-grid">
            {(catalog || []).map((c) => (
              <div key={c.name} className="mcp-card">
                <div className="mcp-card-header">
                  <div className="mcp-title-group"><Server size={18} className="text-accent" />
                    <div><h3 className="mcp-name">{c.name}</h3><span className="mcp-transport-badge">{c.category}</span></div></div>
                  {installedNames.has(c.name) ? <span className="mcp-status-pill connected"><CheckCircle2 size={12} /> Installed</span>
                    : admin && (
                      <button className="plugin-install-btn install" disabled={!!catalogBusy || !c.launch_command_found}
                        title={c.launch_command_found ? "" : "Its launch command is not installed on the engine's computer"}
                        onClick={async () => {
                          setCatalogBusy(c.name);
                          setCatalogMsg(null);
                          try {
                            const s = await installMcpFromCatalog(c.name);
                            setCatalogMsg({ ok: true, text: `${c.name} is running with ${s.tools.length} tools.` });
                          } catch (err: any) {
                            setCatalogMsg({ ok: false, text: `${c.name}: ${err.message}` });
                          }
                          setCatalogBusy("");
                          load();
                        }}>
                        {catalogBusy === c.name ? <RotateCw size={13} className="spinning" /> : <Download size={13} />}<span>{catalogBusy === c.name ? "Installing…" : "Install"}</span>
                      </button>
                    )}
                </div>
                <p className="plugin-desc">{c.description}</p>
                <code className="mcp-command-code">{c.command}</code>
              </div>
            ))}
          </div>
        </>
      )}

      {adding && <AddServerModal onClose={() => setAdding(false)} onAdded={load} />}
      {installing && <InstallModal entry={installing} onClose={() => setInstalling(null)} onInstalled={load} />}
    </div>
  );
}
