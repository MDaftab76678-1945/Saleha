import React, { useEffect, useState } from "react";
import { Play, RotateCw, CheckCircle2, XCircle, MinusCircle, Activity, Zap, ShieldCheck, Cpu } from "lucide-react";
import { fetchRunsOverview, fetchSwarmPlan, getJSON, runSwarm, TeamResult } from "../../services/api";
import { Markdown } from "../Markdown";

const ROLE_COLORS: Record<string, string> = {
  Architect: "#38bdf8", Coder: "#0284c7", SecurityGuard: "#10b981", QALead: "#f59e0b", Reviewer: "#8b5cf6", FinOpsOptimizer: "#f472b6",
};
const ROLE_TEXT: Record<string, string> = {
  Architect: "Designs the solution: a decision record with the pattern and parts.",
  Coder: "Writes the code with a local model.",
  SecurityGuard: "Audits the code for unsafe patterns and hardens it.",
  QALead: "Writes tests for the code and runs them.",
  Reviewer: "Reads the result and approves it or asks for changes.",
  FinOpsOptimizer: "Estimates how many prompt tokens can be saved.",
};

interface HistoryItem { timestamp?: string; goal?: string; model?: string; success?: boolean }

function stageIcon(status: string) {
  const s = status.toLowerCase();
  if (s === "completed" || s === "success" || s === "passed") return <CheckCircle2 size={13} color="var(--accent-ok, #10b981)" />;
  if (s === "failed" || s === "error") return <XCircle size={13} color="#f87171" />;
  return <MinusCircle size={13} color="#94a3b8" />;
}

/** The agent team: real run statistics, the stages a goal will go through, and real runs. */
export function SwarmView() {
  const [teamGoal, setTeamGoal] = useState("");
  const [plan, setPlan] = useState<string[]>([]);
  const [selectedRole, setSelectedRole] = useState<string>("");
  const [overview, setOverview] = useState<any>(null);
  const [agentCount, setAgentCount] = useState<number | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [statsError, setStatsError] = useState("");
  const [isRunning, setIsRunning] = useState(false);
  const [result, setResult] = useState<TeamResult | null>(null);
  const [runError, setRunError] = useState("");
  const [elapsed, setElapsed] = useState(0);

  const loadStats = async () => {
    try {
      const [o, s, h] = await Promise.all([
        fetchRunsOverview(),
        getJSON<any>("/api/status"),
        getJSON<{ recent?: HistoryItem[] }>("/api/admin/history?limit=30"),
      ]);
      setOverview(o?.sections?.runs?.summary || null);
      setAgentCount(s?.agent_profiles_count ?? null);
      setHistory(h.recent || []);
      setStatsError("");
    } catch (err: any) {
      setStatsError(err.message);
    }
  };

  useEffect(() => { loadStats(); }, []);

  // The stage sequence the engine's router picks for the typed goal.
  useEffect(() => {
    const goal = teamGoal.trim() || "Build a small Python module with tests";
    const id = setTimeout(() => {
      fetchSwarmPlan(goal).then((p) => { setPlan(p); setSelectedRole((r) => (p.includes(r) ? r : p[0] || "")); }).catch(() => setPlan([]));
    }, 400);
    return () => clearTimeout(id);
  }, [teamGoal]);

  useEffect(() => {
    if (!isRunning) return;
    const start = Date.now();
    const id = setInterval(() => setElapsed(Math.round((Date.now() - start) / 1000)), 1000);
    return () => clearInterval(id);
  }, [isRunning]);

  const handleLaunch = async () => {
    if (!teamGoal.trim() || isRunning) return;
    setIsRunning(true);
    setElapsed(0);
    setResult(null);
    setRunError("");
    try {
      setResult(await runSwarm(teamGoal.trim()));
    } catch (err: any) {
      setRunError(err.message);
    }
    setIsRunning(false);
    loadStats();
  };

  const roles = result ? result.stages.map((s) => s.agent_role) : plan;
  const stageOf = (role: string) => result?.stages.find((s) => s.agent_role === role);
  const W = 540;
  const nodes = roles.map((role, i) => ({
    role,
    x: 60 + (i * (W - 120)) / Math.max(roles.length - 1, 1),
    y: i % 2 ? 150 : 80,
    color: ROLE_COLORS[role] || "#94a3b8",
  }));
  const sel = nodes.find((n) => n.role === selectedRole) || nodes[0];
  const selStage = sel ? stageOf(sel.role) : undefined;

  const done = result ? result.stages.filter((s) => ["completed", "success", "passed"].includes(s.status.toLowerCase())).length : 0;
  const pct = result && result.stages.length ? Math.round((done / result.stages.length) * 100) : null;
  const recentWins = history.slice(0, 20).reverse().map((h) => (h.success ? 1 : 0));

  const kpis = [
    { label: "Agents", value: agentCount ?? "—", sub: "Registered with the engine", icon: <Activity size={16} className="text-cyan" /> },
    { label: "Run success", value: overview ? `${overview.success_rate}%` : "—", sub: overview ? `${overview.successful_runs} of ${overview.total_runs} recorded runs` : "No run history", icon: <Zap size={16} className="text-blue" /> },
    { label: "Average attempts", value: overview ? overview.avg_attempts : "—", sub: "Per run, before success or giving up", icon: <ShieldCheck size={16} className="text-ok" /> },
    { label: "Average run time", value: overview ? `${overview.avg_duration_sec}s` : "—", sub: "Across recorded runs", icon: <Cpu size={16} className="text-purple" /> },
  ];

  return (
    <div className="view-page-container">
      <div className="view-header">
        <div>
          <h2 className="view-title">Agent team</h2>
          <p className="view-subtitle">
            Give the team one goal. Saleha picks the roles it needs, runs them in order on your computer and reports each step.
          </p>
        </div>
      </div>

      {statsError && <div className="table-empty-notice">Run statistics unavailable: {statsError}</div>}

      <div className="cyber-kpi-grid">
        {kpis.map((k, i) => (
          <div key={k.label} className="cyber-kpi-card">
            <div className="kpi-top"><span className="kpi-label">{k.label}</span>{k.icon}</div>
            <div className="kpi-value-row">
              <span className="kpi-value">{k.value}</span>
              {i === 1 && recentWins.length > 1 && (
                <div className="kpi-sparkline-box" title="Last runs: up = success, down = failure">
                  <svg width="100" height="32" viewBox="0 0 100 32">
                    <polyline fill="none" stroke="#0284c7" strokeWidth="2"
                      points={recentWins.map((w, j) => `${(j / (recentWins.length - 1)) * 100},${w ? 6 : 26}`).join(" ")} />
                  </svg>
                </div>
              )}
            </div>
            <div className="kpi-sub-text">{k.sub}</div>
          </div>
        ))}
      </div>

      <div className="section-card" style={{ marginBottom: 20 }}>
        <h3 className="section-title">Goal</h3>
        <div style={{ display: "flex", gap: 12, marginTop: 10 }}>
          <input type="text" className="form-input" style={{ flex: 1 }} value={teamGoal}
            placeholder="e.g. A Python function that parses ISO dates, with tests"
            onChange={(e) => setTeamGoal(e.target.value)} onKeyDown={(e) => e.key === "Enter" && handleLaunch()} />
          <button className="action-btn-primary" disabled={isRunning || !teamGoal.trim()} onClick={handleLaunch}>
            {isRunning ? <><RotateCw size={15} className="spinning" /><span>Running… {elapsed}s</span></> : <><Play size={15} /><span>Run the team</span></>}
          </button>
        </div>
      </div>

      <div className="cyber-centerpiece-grid">
        <div className="cyber-topology-panel">
          <div className="panel-header-row">
            <div>
              <h3 className="panel-title">{result ? "Last run" : "Stages for this goal"}</h3>
              <p className="panel-desc">{result ? `${result.execution_id} · ${(result.total_duration_ms / 1000).toFixed(1)}s` : "Planned by the engine's router. Nothing has run yet."}</p>
            </div>
          </div>

          <div className="topology-canvas-container">
            {nodes.length === 0 ? (
              <div className="table-empty-notice">Could not get a plan from the engine.</div>
            ) : (
              <svg className="topology-svg" viewBox={`0 0 ${W} 230`}>
                {nodes.slice(1).map((n, i) => (
                  <line key={n.role} x1={nodes[i].x} y1={nodes[i].y} x2={n.x} y2={n.y} stroke="rgba(148,163,184,0.45)" strokeWidth="2" strokeDasharray="4 4" />
                ))}
                {nodes.map((n, i) => {
                  const st = stageOf(n.role);
                  const isSel = sel?.role === n.role;
                  const ring = st ? (["completed", "success", "passed"].includes(st.status.toLowerCase()) ? "#10b981" : st.status.toLowerCase() === "failed" ? "#f87171" : "#94a3b8") : n.color;
                  return (
                    <g key={n.role} onClick={() => setSelectedRole(n.role)} style={{ cursor: "pointer" }}>
                      <circle cx={n.x} cy={n.y} r={isSel ? 24 : 20} fill="var(--bg-surface, rgba(8,14,28,0.85))" stroke={ring} strokeWidth={isSel ? 3 : 2} />
                      <text x={n.x} y={n.y + 4} textAnchor="middle" fontSize="11" fontWeight="700" fill={n.color}>{i + 1}</text>
                      <text x={n.x} y={n.y + 40} textAnchor="middle" fill="currentColor" fontSize="11" fontWeight="600" className="graph-node-label">{n.role}</text>
                    </g>
                  );
                })}
              </svg>
            )}

            {sel && (
              <div className="node-inspector-flyout">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span style={{ fontSize: 13, fontWeight: 700, color: sel.color }}>{sel.role}</span>
                  <span className="status-pill idle">{selStage ? selStage.status.toUpperCase() : "NOT RUN"}</span>
                </div>
                <div style={{ fontSize: 11.5, marginTop: 4 }} className="text-dim">{ROLE_TEXT[sel.role] || "A stage of the team pipeline."}</div>
                {selStage?.output_summary && <div style={{ fontSize: 11.5, marginTop: 6 }}>{selStage.output_summary}</div>}
                {selStage && <div style={{ fontSize: 10.5, marginTop: 6 }} className="text-dim">{(selStage.duration_ms / 1000).toFixed(1)}s</div>}
              </div>
            )}
          </div>
        </div>

        <div className="cyber-side-widgets-col">
          <div className="cyber-gauge-panel">
            <h3 className="panel-title">Last run result</h3>
            <p className="panel-desc">{result ? "From the run you started here" : "Run the team to see a result"}</p>
            <div className="radial-gauge-container">
              <svg width="130" height="130" viewBox="0 0 120 120" className="radial-gauge-svg">
                <circle cx="60" cy="60" r="48" fill="none" stroke="rgba(148,163,184,0.15)" strokeWidth="10" />
                {pct !== null && (
                  <circle cx="60" cy="60" r="48" fill="none" stroke={result?.success ? "#10b981" : "#f59e0b"} strokeWidth="10"
                    strokeDasharray="301.59" strokeDashoffset={301.59 * (1 - pct / 100)} strokeLinecap="round" transform="rotate(-90 60 60)" />
                )}
              </svg>
              <div className="gauge-center-content">
                <span className="gauge-val">{pct === null ? "—" : `${pct}%`}</span>
                <span className="gauge-sub">{pct === null ? "NO RUN" : "STAGES DONE"}</span>
              </div>
            </div>
            {result && (
              <div className="gauge-checks-list">
                <div className="gauge-check-row"><span>Goal finished</span><span className={result.success ? "check-tag-ok" : "check-tag-bad"}>{result.success ? "✓ yes" : "✕ no"}</span></div>
                <div className="gauge-check-row"><span>Tests</span><span className={result.tests_passed ? "check-tag-ok" : "check-tag-bad"}>{result.tests_passed ? "✓ passed" : "✕ did not pass"}</span></div>
                <div className="gauge-check-row"><span>Security check</span><span className={result.security_clean ? "check-tag-ok" : "check-tag-bad"}>{result.security_clean ? "✓ clean" : "✕ problems"}</span></div>
              </div>
            )}
          </div>

          <div className="cyber-alerts-panel">
            <h4 className="panel-title" style={{ marginBottom: 10 }}>Recent runs</h4>
            <div className="alerts-list">
              {history.length === 0 && <div className="text-dim" style={{ fontSize: 12 }}>No runs recorded.</div>}
              {history.slice(0, 5).map((h, i) => (
                <div key={i} className="alert-item">
                  <div className={`alert-icon-dot ${h.success ? "bg-ok" : "bg-bad"}`} />
                  <div className="alert-info">
                    <div className="alert-title">{(h.goal || "").slice(0, 60) || "(no goal)"}</div>
                    <div className="alert-time">{h.success ? "Succeeded" : "Failed"} · {h.model || "?"} · {h.timestamp}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {(result || runError) && (
        <div className="section-card">
          <h3 className="section-title">Run output</h3>
          {runError && <div className="table-empty-notice">The run did not finish: {runError}</div>}
          {result && (
            <>
              <div className="swarm-stage-list">
                {result.stages.map((s) => (
                  <div key={s.stage_id} className="swarm-stage-row">
                    {stageIcon(s.status)}
                    <strong>{s.agent_role}</strong>
                    <span className="text-dim">{s.status} · {(s.duration_ms / 1000).toFixed(1)}s</span>
                    <span>{s.output_summary}</span>
                  </div>
                ))}
              </div>
              {result.final_code && <Markdown text={`\`\`\`python\n${result.final_code}\n\`\`\``} />}
            </>
          )}
        </div>
      )}
    </div>
  );
}

export { SwarmView as OfficeView };
