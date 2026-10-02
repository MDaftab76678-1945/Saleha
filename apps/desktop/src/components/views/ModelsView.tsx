import React, { useState, useEffect } from "react";
import { Cpu, HardDrive, RotateCw, CheckCircle2, AlertCircle, Key, BarChart3 } from "lucide-react";
import { fetchRunsOverview, probeLocalOllama } from "../../services/api";
import { LocalModelTag } from "../../types";

interface ModelStat { model: string; runs: number; wins: number }

export function ModelsView() {
  const [ollamaLoading, setOllamaLoading] = useState(false);
  const [ollamaStatus, setOllamaStatus] = useState<{ running: boolean; activeModel: string; latencyMs: number; models: LocalModelTag[] } | null>(null);
  const [stats, setStats] = useState<ModelStat[] | null>(null);
  const [statsScope, setStatsScope] = useState("");
  const [statsError, setStatsError] = useState("");

  const refresh = async () => {
    setOllamaLoading(true);
    setOllamaStatus(await probeLocalOllama());
    try {
      const o = await fetchRunsOverview();
      const byModel = o?.sections?.runs?.summary?.by_model || {};
      setStats(Object.entries(byModel).map(([model, v]: [string, any]) => ({ model, runs: v.runs || 0, wins: v.wins || 0 }))
        .sort((a, b) => b.runs - a.runs));
      setStatsScope(o?.sections?.runs?.summary_scope || "");
      setStatsError("");
    } catch (err: any) {
      setStats(null);
      setStatsError(err.message);
    }
    setOllamaLoading(false);
  };

  useEffect(() => { refresh(); }, []);

  return (
    <div className="view-page-container">
      <div className="view-header">
        <div>
          <h2 className="view-title">Models</h2>
          <p className="view-subtitle">The local models installed in Ollama, and how each one has done in your past Saleha runs.</p>
        </div>
        <button className="action-btn-primary" onClick={refresh} disabled={ollamaLoading}>
          <RotateCw size={15} className={ollamaLoading ? "spinning" : ""} />
          <span>Refresh</span>
        </button>
      </div>

      <div className="section-card">
        <div className="section-card-header">
          <div className="header-left">
            <Cpu size={18} className="text-accent" />
            <h3 className="section-title">Ollama (localhost:11434)</h3>
          </div>
          <div className="header-right">
            {ollamaStatus === null ? (
              <span className="status-badge-idle">Checking…</span>
            ) : ollamaStatus.running ? (
              <span className="status-badge-online"><CheckCircle2 size={14} /> Running ({ollamaStatus.latencyMs} ms)</span>
            ) : (
              <span className="status-badge-offline"><AlertCircle size={14} /> Not running</span>
            )}
          </div>
        </div>

        {ollamaStatus?.running ? (
          <div className="installed-models-table">
            <div className="table-header-row">
              <span>Model</span>
              <span>Size on disk</span>
              <span>Family</span>
              <span>Saleha runs</span>
            </div>
            {ollamaStatus.models.length > 0 ? (
              ollamaStatus.models.map((m) => (
                <div key={m.name} className="table-data-row">
                  <span className="model-name-text"><HardDrive size={14} /> {m.name}</span>
                  <span className="model-size-text">{m.sizeBytes > 1e6 ? `${(m.sizeBytes / 1024 ** 3).toFixed(2)} GB` : "remote"}</span>
                  <span className="model-family-pill">{m.family}</span>
                  <span className="model-active-tag">{(() => { const st = stats?.find((x) => x.model === m.name); return st ? `${st.runs} run${st.runs === 1 ? "" : "s"}, ${st.wins} won` : "not used yet"; })()}</span>
                </div>
              ))
            ) : (
              <div className="table-empty-notice">Ollama is running but has no models. Install one with `ollama pull qwen2.5-coder:3b`.</div>
            )}
          </div>
        ) : ollamaStatus ? (
          <div className="ollama-help-box">
            <p>Ollama is not answering at <code>http://localhost:11434</code>. Start Ollama so Saleha's agents can use local models.</p>
          </div>
        ) : null}
      </div>

      <div className="section-card">
        <div className="section-card-header">
          <div className="header-left">
            <BarChart3 size={18} className="text-purple" />
            <h3 className="section-title">Results by model</h3>
          </div>
        </div>
        <p className="section-desc">From the engine's run history. A win is a run that ended successfully. {statsScope}</p>
        {statsError && <div className="table-empty-notice">Could not read the run history: {statsError}</div>}
        {stats && stats.length === 0 && <div className="table-empty-notice">No runs recorded yet.</div>}
        {stats && stats.length > 0 && (
          <div className="installed-models-table">
            <div className="table-header-row">
              <span>Model</span>
              <span>Runs</span>
              <span>Wins</span>
              <span>Win rate</span>
            </div>
            {stats.map((s) => (
              <div key={s.model} className="table-data-row">
                <span className="model-name-text"><Cpu size={14} /> {s.model}</span>
                <span>{s.runs}</span>
                <span>{s.wins}</span>
                <span>
                  <span className="winrate-bar"><span style={{ width: `${s.runs ? (s.wins / s.runs) * 100 : 0}%` }} /></span>
                  {s.runs ? `${Math.round((s.wins / s.runs) * 100)}%` : "—"}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="section-card">
        <div className="section-card-header">
          <div className="header-left">
            <Key size={18} className="text-purple" />
            <h3 className="section-title">Cloud models</h3>
          </div>
        </div>
        <p className="section-desc">
          The engine uses a cloud provider when its key is set as an environment variable before Saleha starts:
          <code> GEMINI_API_KEY</code>, <code>ANTHROPIC_API_KEY</code>, <code>OPENAI_API_KEY</code>, <code>OPENROUTER_API_KEY</code> or <code>GROQ_API_KEY</code>.
          Set it in Windows (System → Environment variables), then restart the app.
        </p>
      </div>
    </div>
  );
}
