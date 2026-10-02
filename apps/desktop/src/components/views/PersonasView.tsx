import React, { useEffect, useState } from "react";
import { BrainCircuit, Check, Sliders, FileText, Lock, RotateCw, Users2 } from "lucide-react";
import { fetchSouls, activateSoul } from "../../services/api";
import { isTauri, readText } from "../../services/files";

interface Soul {
  name: string;
  display_name: string;
  version?: string;
  archetype: string;
  description: string;
  tags: string[];
  cognitive_params: Record<string, number>;
  allowed_tools: string[];
  path: string;
}

/** The souls (personas) installed with Saleha, from /api/souls. "Use" makes one the active soul. */
export function PersonasView() {
  const [souls, setSouls] = useState<Soul[]>([]);
  const [active, setActive] = useState("");
  const [selected, setSelected] = useState("");
  const [tab, setTab] = useState<"config" | "soul">("config");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [switching, setSwitching] = useState(false);
  const [soulText, setSoulText] = useState<{ name: string; text: string; error: string } | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const data = await fetchSouls();
      setSouls(data.souls as Soul[]);
      setActive(data.active);
      setSelected((s) => s || data.active || data.souls[0]?.name || "");
      setError("");
    } catch (err: any) {
      setError(err.message);
    }
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  const soul = souls.find((s) => s.name === selected);

  useEffect(() => {
    if (tab !== "soul" || !soul || soulText?.name === soul.name) return;
    const sep = soul.path.includes("\\") ? "\\" : "/";
    readText(`${soul.path}${sep}SOUL.md`, 40000)
      .then((text) => setSoulText({ name: soul.name, text, error: "" }))
      .catch((err) => setSoulText({ name: soul.name, text: "", error: String(err?.message || err) }));
  }, [tab, soul, soulText]);

  const makeActive = async () => {
    if (!soul) return;
    setSwitching(true);
    try {
      setActive(await activateSoul(soul.name));
    } catch (err: any) {
      setError(err.message);
    }
    setSwitching(false);
  };

  return (
    <div className="view-page-container">
      <div className="view-header">
        <div>
          <h2 className="view-title">Personas</h2>
          <p className="view-subtitle">
            The souls installed with Saleha. The active soul sets the agents' tone, sampling settings and allowed tools.
          </p>
        </div>

        <div className="capabilities-subtabs-row">
          <button className={`subtab-btn ${tab === "config" ? "active" : ""}`} onClick={() => setTab("config")}>
            <Sliders size={14} /><span>Settings</span>
          </button>
          <button className={`subtab-btn ${tab === "soul" ? "active" : ""}`} onClick={() => setTab("soul")}>
            <FileText size={14} /><span>SOUL.md</span>
          </button>
          <button className="subtab-btn" onClick={load} title="Reload"><RotateCw size={14} className={loading ? "spinning" : ""} /></button>
        </div>
      </div>

      {error && <div className="table-empty-notice">Could not read the souls: {error}</div>}
      {!error && !loading && souls.length === 0 && <div className="table-empty-notice">No souls are installed.</div>}

      {souls.length > 0 && (
        <div className="personas-layout-grid">
          <div className="personas-sidebar-list">
            {souls.map((p) => (
              <div key={p.name} className={`persona-card-item ${p.name === selected ? "selected" : ""}`} onClick={() => setSelected(p.name)}>
                <div className="persona-card-icon"><BrainCircuit size={20} className="text-accent" /></div>
                <div className="persona-card-info">
                  <div className="persona-card-name">{p.display_name}</div>
                  <div className="persona-card-role">{p.archetype}</div>
                </div>
                {p.name === active && <span className="badge-active-profile">Active</span>}
              </div>
            ))}
          </div>

          {soul && (
            <div className="persona-editor-card">
              <div className="editor-card-header">
                <div className="editor-title-group">
                  <Users2 size={20} className="text-accent" />
                  <div>
                    <h3 className="editor-persona-name">{soul.display_name}</h3>
                    <span className="editor-persona-tag">{soul.archetype}{soul.version ? ` · v${soul.version}` : ""}</span>
                  </div>
                </div>
                {soul.name === active ? (
                  <span className="badge-active-profile"><Check size={12} /> Active soul</span>
                ) : (
                  <button className="action-btn-primary" onClick={makeActive} disabled={switching}>
                    {switching ? "Switching…" : "Use this soul"}
                  </button>
                )}
              </div>

              {tab === "config" ? (
                <>
                  <p className="editor-persona-desc">{soul.description}</p>

                  {soul.tags.length > 0 && (
                    <div className="memory-tags-tray" style={{ marginBottom: 14 }}>
                      {soul.tags.map((t) => <span key={t} className="memory-tag-chip">{t}</span>)}
                    </div>
                  )}

                  <div className="editor-form-group">
                    <label className="form-label">Sampling settings</label>
                    <div className="soul-params-grid">
                      {Object.entries(soul.cognitive_params).map(([k, v]) => (
                        <div key={k} className="metric-box">
                          <span className="metric-name">{k.replace(/_/g, " ")}</span>
                          <span className="metric-val">{v}</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="editor-form-group">
                    <label className="form-label"><Lock size={14} /> Tools this soul may use</label>
                    <div className="tools-whitelist-grid">
                      {soul.allowed_tools.map((tool) => (
                        <div key={tool} className="tool-toggle-chip allowed">
                          <div className="toggle-checkbox"><Check size={12} /></div>
                          <span>{tool}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                  <span className="slider-hint">Edit these in {soul.path}\soul.json.</span>
                </>
              ) : (
                <div className="soul-editor-pane">
                  {!isTauri() && <p className="section-desc">Reading SOUL.md works in the desktop app only.</p>}
                  {soulText?.name === soul.name && soulText.error && <p className="section-desc">Could not read SOUL.md: {soulText.error}</p>}
                  {soulText?.name === soul.name && soulText.text && (
                    <pre className="code-editor-input soul-file-view">{soulText.text}</pre>
                  )}
                  <span className="slider-hint">{soul.path}\SOUL.md</span>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
