import React, { useEffect, useState } from "react";
import { Wrench, Server, CheckCircle2, AlertCircle, Search, Users2, Lock, RotateCw, Download, Plus, X } from "lucide-react";
import { fetchAgentProfiles, fetchAgentSkill, fetchToolsList, getJSON, importAgentSkill } from "../../services/api";

interface McpServer {
  name: string;
  description: string;
  category: string;
  transport: string;
  command: string;
  launch_command_found: boolean;
}

interface AgentProfile { id: string; name: string; summary: string; goals: string[]; tools: string[] }

type Tab = "agents" | "tools";

/** What Saleha can do, as the engine reports it: its agents and its tools (MCP servers have their own page). */
export function CapabilitiesView({ admin }: { admin: boolean }) {
  const [tab, setTab] = useState<Tab>("agents");
  const [search, setSearch] = useState("");
  const [agents, setAgents] = useState<AgentProfile[] | null>(null);
  const [tools, setTools] = useState<any[] | null>(null);
  const [errors, setErrors] = useState<Partial<Record<Tab, string>>>({});
  const [loading, setLoading] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [importText, setImportText] = useState("");
  const [importBusy, setImportBusy] = useState(false);
  const [importMsg, setImportMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const load = async () => {
    setLoading(true);
    const errs: Partial<Record<Tab, string>> = {};
    await Promise.all([
      fetchAgentProfiles().then(setAgents).catch((e) => { errs.agents = e.message; }),
      fetchToolsList().then(setTools).catch((e) => { errs.tools = e.message; }),
    ]);
    setErrors(errs);
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  const q = search.trim().toLowerCase();
  const has = (...parts: string[]) => !q || parts.join(" ").toLowerCase().includes(q);

  return (
    <div className="view-page-container">
      <div className="view-header">
        <div>
          <h2 className="view-title">Capabilities</h2>
          <p className="view-subtitle">Everything below comes from the running engine.</p>
        </div>

        <div className="capabilities-subtabs-row">
          <button className={`subtab-btn ${tab === "agents" ? "active" : ""}`} onClick={() => setTab("agents")}>
            <Users2 size={14} /><span>Agents{agents ? ` (${agents.length})` : ""}</span>
          </button>
          <button className={`subtab-btn ${tab === "tools" ? "active" : ""}`} onClick={() => setTab("tools")}>
            <Wrench size={14} /><span>Tools{tools ? ` (${tools.length})` : ""}</span>
          </button>
          <button className="subtab-btn" onClick={load} title="Reload"><RotateCw size={14} className={loading ? "spinning" : ""} /></button>
        </div>
      </div>

      <div className="plugins-toolbar-row">
        <div className="plugins-search-box">
          <Search size={14} className="text-dim" />
          <input type="text" placeholder="Search…" value={search} onChange={(e) => setSearch(e.target.value)} className="plugin-search-input" />
        </div>
        {admin && tab === "agents" && (
          <button className="action-btn-subtle" onClick={() => { setImportOpen(true); setImportText(""); setImportMsg(null); }}>
            <Plus size={13} /><span>Import SKILL.md</span>
          </button>
        )}
      </div>

      {errors[tab] && <div className="table-empty-notice">Could not read this from the engine: {errors[tab]}</div>}

      {tab === "agents" && agents && (
        <div className="plugins-grid">
          {agents.filter((a) => has(a.name, a.summary, a.goals.join(" "))).map((a) => (
            <div key={a.id} className="plugin-card installed">
              <div className="plugin-card-header">
                <div className="plugin-icon-wrap"><Users2 size={20} className="text-cyan" /></div>
                <div className="plugin-info">
                  <div className="plugin-title-row"><h3 className="plugin-title">{a.name}</h3>
                    <button
                      className="action-btn-subtle"
                      style={{ padding: "3px 8px", fontSize: 11, flexShrink: 0 }}
                      title="Download as SKILL.md (works in Claude Code, Copilot, OpenCode)"
                      onClick={async () => {
                        try {
                          const skill = await fetchAgentSkill(a.id);
                          const blob = new Blob([skill], { type: "text/markdown;charset=utf-8" });
                          const url = URL.createObjectURL(blob);
                          const el = document.createElement("a");
                          el.href = url;
                          el.download = `${a.id}.skill.md`;
                          document.body.appendChild(el);
                          el.click();
                          el.remove();
                          setTimeout(() => URL.revokeObjectURL(url), 5000);
                        } catch (err: any) { setErrors((e) => ({ ...e, agents: err.message })); }
                      }}
                    >
                      <Download size={11} /> SKILL.md
                    </button>
                  </div>
                  <span className="plugin-author">{a.id}</span>
                </div>
              </div>
              <p className="plugin-desc">{a.summary || a.goals[0]}</p>
              <div className="plugin-card-footer">
                <div className="plugin-meta">
                  {a.tools.slice(0, 4).map((t) => <span key={t} className="plugin-cat-tag">{t}</span>)}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "tools" && tools && (
        <>
          <div className="pane-info-banner">
            <Lock size={16} className="text-ok" />
            <span>Tools registered in the engine's tool registry. Agents call these while they work.</span>
          </div>
          <div className="tools-grid-simple">
            {tools.filter((t) => has(t.name || "", t.description || "")).map((t) => (
              <div key={t.name} className="simple-tool-box">
                <span className="tool-title">{t.name}</span>
                <p>{t.description}</p>
                <p className="text-dim" style={{ fontSize: 11 }}>
                  Parameters: {Object.keys(t.parameters?.properties || {}).join(", ") || "none"}
                </p>
              </div>
            ))}
          </div>
        </>
      )}

      {importOpen && (
        <div className="modal-backdrop-overlay" onClick={() => setImportOpen(false)}>
          <div className="workspace-modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header-row">
              <div className="modal-title-with-icon">
                <div>
                  <h3 className="modal-title">Import SKILL.md</h3>
                  <p className="modal-subtitle">Paste a skill from Claude Code, Copilot or any SKILL.md file.</p>
                </div>
              </div>
              <button className="icon-action-btn" onClick={() => setImportOpen(false)}><X size={14} /></button>
            </div>
            <textarea className="form-textarea" rows={10} placeholder={"---\nname: My Helper\ndescription: What it does.\n---\n\nInstructions…"}
              value={importText} onChange={(e) => setImportText(e.target.value)} />
            {importMsg && <div className={importMsg.ok ? "save-banner-ok" : "save-banner-bad"}>{importMsg.text}</div>}
            <div className="approval-actions-row">
              <div />
              <div className="approval-right-btns">
                <button className="action-btn-primary" disabled={importBusy || !importText.trim()}
                  onClick={async () => {
                    setImportBusy(true);
                    setImportMsg(null);
                    try {
                      const a = await importAgentSkill(importText);
                      setImportMsg({ ok: true, text: `Installed as ${a.id}.` });
                      setImportText("");
                      load();
                    } catch (err: any) {
                      setImportMsg({ ok: false, text: err.message });
                    }
                    setImportBusy(false);
                  }}>
                  {importBusy ? "Installing…" : "Install agent"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
