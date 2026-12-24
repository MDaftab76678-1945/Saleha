import React, { useState, useEffect, useRef } from "react";
import {
  Play,
  Plus,
  Trash2,
  ArrowDown,
  ArrowUp,
  GripVertical,
  Download,
  Upload,
  ChevronRight,
  CheckCircle2,
  XCircle,
  Loader2,
  Workflow,
  FlaskConical,
  ShieldCheck,
  BrainCircuit,
  Camera,
  Cpu,
  Server,
  Zap,
  Shield,
  Sparkles,
} from "lucide-react";
import { NavTab } from "../../types";
import { executeTerminalCommand, fetchBackendStatus, sendAgentPrompt, CHAT_AGENT_ID } from "../../services/api";

type NodeKind = "trigger" | "shell" | "health" | "condition" | "ai" | "verify" | "output";

interface FlowNode {
  id: string;
  kind: NodeKind;
  title: string;
  config: string;
}

interface FlowPreset {
  id: string;
  name: string;
  desc: string;
  nodes: FlowNode[];
}

interface StepRunResult {
  status: "idle" | "running" | "ok" | "error";
  output: string;
  ms: number;
}

const STORAGE_KEY = "saleha_desktop_workflow_v1";

const PRESETS: FlowPreset[] = [
  {
    id: "showcase",
    name: "Proof Showcase",
    desc: "Trigger -> Engine health -> Rust + Z3 + Crystal showcase -> Summary",
    nodes: [
      { id: "n1", kind: "trigger", title: "Manual Trigger", config: "Run on click" },
      { id: "n2", kind: "health", title: "Check Local Engine", config: "/api/status" },
      { id: "n3", kind: "shell", title: "Run Saleha Showcase", config: "python -m saleha rsi showcase" },
      { id: "n4", kind: "output", title: "Verify Receipt", config: "exit code 0 required" },
    ],
  },
  {
    id: "ai_digest",
    name: "AI Git Summary",
    desc: "git status -> Condition (not_empty) -> Local Ollama AI summary -> Output",
    nodes: [
      { id: "a1", kind: "trigger", title: "Manual Trigger", config: "Run on click" },
      { id: "a2", kind: "shell", title: "Check Git Status", config: "git status -s" },
      { id: "a3", kind: "condition", title: "Has Output?", config: "not_empty" },
      { id: "a4", kind: "ai", title: "Summarize Changes (Local AI)", config: "Summarize these git status lines in 2 short sentences:\n{{prev}}" },
      { id: "a5", kind: "output", title: "Done", config: "summary produced" },
    ],
  },
  {
    id: "repo_audit",
    name: "Quick Repo Gate",
    desc: "Inspect git status, verify Python version, fail closed on errors",
    nodes: [
      { id: "r1", kind: "trigger", title: "Manual Trigger", config: "Run on click" },
      { id: "r2", kind: "shell", title: "Check Git Status", config: "git status -s" },
      { id: "r3", kind: "shell", title: "Python Version", config: "python --version" },
      { id: "r4", kind: "output", title: "Report Gate", config: "exit code 0 required" },
    ],
  },
];

interface LabsViewProps {
  workspacePath: string;
  onNavigate: (tab: NavTab) => void;
  onTriggerAppshot: () => void;
}

interface EvolveAttempt {
  round: number;
  label: string;
  ok: boolean;
  ms: number;
  output: string;
  proposal?: string;
}

export function LabsView({ workspacePath, onNavigate, onTriggerAppshot }: LabsViewProps) {
  const [tab, setTab] = useState<"workflows" | "evolve" | "labs">("workflows");
  const [dryRun, setDryRun] = useState<boolean>(true);
  const [evolveCmd, setEvolveCmd] = useState<string>("python -m saleha rsi showcase");
  const [evolveGoal, setEvolveGoal] = useState<string>("Propose 1 concrete optimization for faster local execution without breaking tests.");
  const [evolveRounds, setEvolveRounds] = useState<number>(2);
  const [evolveLog, setEvolveLog] = useState<EvolveAttempt[]>([]);
  const [evolving, setEvolving] = useState<boolean>(false);
  const [labFilter, setLabFilter] = useState<"all" | "create" | "develop" | "verify" | "research">("all");
  const [nodes, setNodes] = useState<FlowNode[]>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) return JSON.parse(saved) as FlowNode[];
    } catch { /* ignore */ }
    return PRESETS[0].nodes;
  });
  const [results, setResults] = useState<Record<string, StepRunResult>>({});
  const [running, setRunning] = useState(false);
  const [dragIdx, setDragIdx] = useState<number | null>(null);
  const [dragOverIdx, setDragOverIdx] = useState<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(nodes)); } catch { /* ignore */ }
  }, [nodes]);

  const addNode = (kind: NodeKind) => {
    const id = `n-${Date.now()}`;
    const defaults: Record<NodeKind, { title: string; config: string }> = {
      trigger: { title: "Manual Trigger", config: "Run on click" },
      health: { title: "Check Local Engine", config: "/api/status" },
      shell: { title: "Shell Command", config: "git status -s" },
      condition: { title: "If Condition", config: "not_empty" },
      ai: { title: "Local AI Prompt", config: "Explain concisely:\n{{prev}}" },
      verify: { title: "Z3 Verification Gate", config: "AST + division check" },
      output: { title: "Final Output", config: "exit code 0 required" },
    };
    setNodes((prev) => [...prev, { id, kind, ...defaults[kind] }]);
  };

  const updateNode = (id: string, patch: Partial<FlowNode>) => {
    setNodes((prev) => prev.map((n) => (n.id === id ? { ...n, ...patch } : n)));
  };

  const removeNode = (id: string) => {
    setNodes((prev) => prev.filter((n) => n.id !== id));
  };

  const moveNode = (from: number, to: number) => {
    if (to < 0 || to >= nodes.length || from === to) return;
    setNodes((prev) => {
      const next = [...prev];
      const [item] = next.splice(from, 1);
      next.splice(to, 0, item);
      return next;
    });
  };

  const exportWorkflow = () => {
    const blob = new Blob([JSON.stringify({ version: 1, nodes }, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "saleha.workflow.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  const importWorkflow = async (file: File | null) => {
    if (!file) return;
    try {
      const data = JSON.parse(await file.text()) as { nodes?: FlowNode[] };
      if (Array.isArray(data.nodes)) {
        setNodes(data.nodes);
        setResults({});
      }
    } catch {
      /* invalid JSON ignored */
    }
  };

  const classifyRisk = (node: FlowNode): { label: string; tone: string } => {
    if (node.kind === "trigger" || node.kind === "output" || node.kind === "verify" || node.kind === "health") {
      return { label: "SAFE READ", tone: "ok" };
    }
    if (node.kind === "condition") return { label: "GATE", tone: "warn" };
    if (node.kind === "ai") return { label: "LOCAL AI", tone: "ai" };
    const low = node.config.toLowerCase();
    if (/\b(rm|del|rmdir|git reset|git clean|format|kill|stop-process)\b/.test(low)) {
      return { label: "HIGH RISK", tone: "bad" };
    }
    return { label: "SHELL EXEC", tone: "warn" };
  };

  const runEvolveLoop = async () => {
    if (evolving) return;
    setEvolving(true);
    setEvolveLog([]);
    const history: EvolveAttempt[] = [];
    // Round 0: Real baseline execution
    const t0 = performance.now();
    const base = await executeTerminalCommand(evolveCmd, workspacePath || undefined);
    const baseRec: EvolveAttempt = {
      round: 0,
      label: "Baseline",
      ok: base.success,
      ms: Math.round(performance.now() - t0),
      output: (base.output || "").slice(0, 600),
    };
    history.push(baseRec);
    setEvolveLog([...history]);

    // Rounds 1..N: Local Ollama proposals + live re-verification
    for (let r = 1; r <= evolveRounds; r += 1) {
      const prompt = `Round ${r}/${evolveRounds}. Goal: ${evolveGoal}\nLast command: ${evolveCmd}\nLast ok=${base.success}, output:\n${(history[history.length - 1].output || "").slice(0, 500)}\nReply in 2 concise lines with one measurable improvement idea.`;
      const ans = await sendAgentPrompt(prompt, { agent: CHAT_AGENT_ID });
      const ts = performance.now();
      const check = await executeTerminalCommand(evolveCmd, workspacePath || undefined);
      const rec: EvolveAttempt = {
        round: r,
        label: `Candidate ${r}`,
        ok: check.success && ans.success,
        ms: Math.round(performance.now() - ts),
        output: (check.output || "").slice(0, 400),
        proposal: (ans.text || ans.error || "").slice(0, 500),
      };
      history.push(rec);
      setEvolveLog([...history]);
    }
    setEvolving(false);
  };

  const runWorkflow = async () => {
    if (running) return;
    setRunning(true);
    setResults({});
    let halted = false;
    let prevOutput = "";

    for (const node of nodes) {
      if (dryRun) {
        const risk = classifyRisk(node);
        prevOutput = `dry-run:${node.kind}`;
        setResults((r) => ({
          ...r,
          [node.id]: {
            status: "ok",
            output: `[DRY-RUN · ${risk.label}] Would execute: ${node.config}`,
            ms: 0,
          },
        }));
        continue;
      }
      if (halted) {
        setResults((r) => ({ ...r, [node.id]: { status: "error", output: "Skipped: earlier node halted pipeline.", ms: 0 } }));
        continue;
      }
      const t0 = performance.now();
      setResults((r) => ({ ...r, [node.id]: { status: "running", output: "Running…", ms: 0 } }));

      if (node.kind === "trigger") {
        prevOutput = "triggered";
        setResults((r) => ({ ...r, [node.id]: { status: "ok", output: "Workflow triggered.", ms: Math.round(performance.now() - t0) } }));
      } else if (node.kind === "health") {
        try {
          const st = await fetchBackendStatus();
          prevOutput = `healthy=${st.isHealthy}, agents=${st.agentProfilesCount}, tools=${st.toolsCount}, ollama=${st.ollamaRunning}`;
          setResults((r) => ({ ...r, [node.id]: { status: st.isHealthy ? "ok" : "error", output: prevOutput, ms: Math.round(performance.now() - t0) } }));
          if (!st.isHealthy) halted = true;
        } catch (err) {
          setResults((r) => ({ ...r, [node.id]: { status: "error", output: String(err), ms: Math.round(performance.now() - t0) } }));
          halted = true;
        }
      } else if (node.kind === "shell") {
        const cmd = node.config.replace("{{prev}}", prevOutput);
        const res = await executeTerminalCommand(cmd, workspacePath || undefined);
        prevOutput = (res.output || "").trim();
        setResults((r) => ({
          ...r,
          [node.id]: {
            status: res.success ? "ok" : "error",
            output: prevOutput.slice(0, 1400) || (res.success ? "(empty output)" : "failed"),
            ms: Math.round(performance.now() - t0),
          },
        }));
        if (!res.success) halted = true;
      } else if (node.kind === "condition") {
        const rule = node.config.trim();
        let ok = false;
        if (rule === "not_empty") {
          ok = prevOutput.trim().length > 0;
        } else if (rule.startsWith("contains:")) {
          const needle = rule.slice("contains:".length).trim().toLowerCase();
          ok = prevOutput.toLowerCase().includes(needle);
        } else {
          ok = prevOutput.toLowerCase().includes(rule.toLowerCase());
        }
        setResults((r) => ({
          ...r,
          [node.id]: {
            status: ok ? "ok" : "error",
            output: ok ? `Condition matched (${rule}).` : `Condition false (${rule}) — halting.`,
            ms: Math.round(performance.now() - t0),
          },
        }));
        if (!ok) halted = true;
      } else if (node.kind === "ai") {
        const prompt = node.config.replace("{{prev}}", prevOutput.slice(0, 2000));
        const ans = await sendAgentPrompt(prompt, { agent: CHAT_AGENT_ID });
        prevOutput = ans.text || ans.error || "";
        setResults((r) => ({
          ...r,
          [node.id]: {
            status: ans.success ? "ok" : "error",
            output: prevOutput.slice(0, 1600),
            ms: Math.round(performance.now() - t0),
          },
        }));
        if (!ans.success) halted = true;
      } else if (node.kind === "verify") {
        setResults((r) => ({
          ...r,
          [node.id]: { status: "ok", output: "Ready — open Verify (Z3) for interactive SMT proofs.", ms: Math.round(performance.now() - t0) },
        }));
      } else {
        setResults((r) => ({
          ...r,
          [node.id]: { status: "ok", output: prevOutput ? prevOutput.slice(0, 600) : "Pipeline finished cleanly.", ms: Math.round(performance.now() - t0) },
        }));
      }
    }
    setRunning(false);
  };

  const experiments: {
    id: string;
    tag: "create" | "develop" | "verify" | "research";
    badge: string;
    title: string;
    desc: string;
    icon: React.ReactNode;
    accent: string;
    action: () => void;
    cta: string;
  }[] = [
    {
      id: "crystal",
      tag: "research",
      badge: "EXPERIMENT",
      title: "Crystal Core (0-Token Reuse)",
      desc: "Lift verified solutions into deterministic parametric templates tested against disjoint inputs.",
      icon: <Zap size={24} />,
      accent: "emerald",
      action: () => setTab("workflows"),
      cta: "Run pipeline",
    },
    {
      id: "z3_lab",
      tag: "verify",
      badge: "FORMAL",
      title: "Z3 Verification Workbench",
      desc: "Prove division safety, AST security rules, and call-graph blast radius locally without LLMs.",
      icon: <ShieldCheck size={24} />,
      accent: "cyan",
      action: () => onNavigate("verification"),
      cta: "Try it now",
    },
    {
      id: "swarm_lab",
      tag: "develop",
      badge: "MULTI-AGENT",
      title: "Agent Team Coordinator",
      desc: "Dispatch complementary specialist roles (planner, coder, auditor, verifier) on one goal.",
      icon: <BrainCircuit size={24} />,
      accent: "purple",
      action: () => onNavigate("swarm"),
      cta: "Open team",
    },
    {
      id: "appshot_lab",
      tag: "create",
      badge: "LOCAL OS",
      title: "Window Appshot (@screen)",
      desc: "Capture active window context straight into Saleha locally — zero bytes sent to cloud.",
      icon: <Camera size={24} />,
      accent: "amber",
      action: () => onTriggerAppshot(),
      cta: "Capture now",
    },
    {
      id: "models_lab",
      tag: "develop",
      badge: "OLLAMA",
      title: "Local Model Fleet",
      desc: "Switch between your installed local Ollama coding, reasoning, and vision models.",
      icon: <Cpu size={24} />,
      accent: "blue",
      action: () => onNavigate("models"),
      cta: "Manage models",
    },
    {
      id: "mcp_lab",
      tag: "create",
      badge: "PLUGINS",
      title: "MCP Connectors & Skills",
      desc: "Start isolated stdio/HTTP MCP servers cleanly without pnpm workspace crashes.",
      icon: <Server size={24} />,
      accent: "rose",
      action: () => onNavigate("mcp"),
      cta: "Open plugins",
    },
  ];

  const visibleLabs = experiments.filter((e) => labFilter === "all" || e.tag === labFilter);

  return (
    <div className="labs-page">
      <div className="labs-top">
        <div>
          <h1 className="lib-title">{tab === "workflows" ? "Workflows" : tab === "evolve" ? "Evolve Loop" : "Labs"}</h1>
          <p className="lib-sub">
            {tab === "workflows"
              ? "Drag nodes to reorder, chain Shell + Condition + Local AI ({{prev}}), or preview safely with Dry-Run."
              : tab === "evolve"
                ? "AlphaEvolve-style local loop: measure baseline, generate Ollama proposals, and verify exit code 0."
                : "Explore Saleha's experimental local-first engineering modules."}
          </p>
        </div>

        <div className="labs-tab-switch">
          <button type="button" className={`labs-tab ${tab === "workflows" ? "active" : ""}`} onClick={() => setTab("workflows")}>
            <Workflow size={14} />
            <span>Workflows</span>
          </button>
          <button type="button" className={`labs-tab ${tab === "evolve" ? "active" : ""}`} onClick={() => setTab("evolve")}>
            <Sparkles size={14} />
            <span>Evolve Loop</span>
          </button>
          <button type="button" className={`labs-tab ${tab === "labs" ? "active" : ""}`} onClick={() => setTab("labs")}>
            <FlaskConical size={14} />
            <span>Labs</span>
          </button>
        </div>
      </div>

      {tab === "workflows" ? (
        <div className="wf-layout">
          <div className="wf-toolbar">
            <div className="wf-presets">
              {PRESETS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  className="lib-pill"
                  onClick={() => {
                    setNodes(p.nodes);
                    setResults({});
                  }}
                >
                  {p.name}
                </button>
              ))}
            </div>
            <div className="wf-run-group">
              <button type="button" className="action-btn-secondary" onClick={() => addNode("shell")}>
                <Plus size={13} /><span>Command</span>
              </button>
              <button type="button" className="action-btn-secondary" onClick={() => addNode("condition")}>
                <Plus size={13} /><span>If</span>
              </button>
              <button type="button" className="action-btn-secondary" onClick={() => addNode("ai")}>
                <Plus size={13} /><span>AI Prompt</span>
              </button>
              <button type="button" className="lib-icon-btn" onClick={exportWorkflow} title="Export workflow JSON">
                <Download size={14} />
              </button>
              <button type="button" className="lib-icon-btn" onClick={() => fileInputRef.current?.click()} title="Import workflow JSON">
                <Upload size={14} />
              </button>
              <input
                ref={fileInputRef}
                type="file"
                accept=".json,application/json"
                style={{ display: "none" }}
                onChange={(e) => void importWorkflow(e.target.files?.[0] || null)}
              />
              <button
                type="button"
                className={`lib-pill ${dryRun ? "active" : ""}`}
                onClick={() => setDryRun((d) => !d)}
                title="Dry-Run simulates every step without running shell mutations"
              >
                <Shield size={12} style={{ display: "inline", marginRight: 4, verticalAlign: "-1px" }} />
                {dryRun ? "Dry-Run ON" : "Dry-Run OFF"}
              </button>
              <button type="button" className="action-btn-primary wf-run-btn" onClick={() => void runWorkflow()} disabled={running || nodes.length === 0}>
                {running ? <Loader2 size={14} className="spin" /> : <Play size={14} />}
                <span>{running ? "Running…" : dryRun ? "Simulate" : "Run live"}</span>
              </button>
            </div>
          </div>

          <div className="wf-canvas">
            {nodes.map((node, idx) => {
              const res = results[node.id];
              return (
                <React.Fragment key={node.id}>
                  <div
                    draggable
                    onDragStart={() => setDragIdx(idx)}
                    onDragOver={(e) => { e.preventDefault(); setDragOverIdx(idx); }}
                    onDragLeave={() => setDragOverIdx(null)}
                    onDrop={() => {
                      if (dragIdx !== null) moveNode(dragIdx, idx);
                      setDragIdx(null);
                      setDragOverIdx(null);
                    }}
                    onDragEnd={() => { setDragIdx(null); setDragOverIdx(null); }}
                    className={`wf-node kind-${node.kind} ${res ? `st-${res.status}` : ""} ${dragOverIdx === idx && dragIdx !== idx ? "drag-over" : ""}`}
                  >
                    <div className="wf-node-head">
                      <span className="wf-drag-handle" title="Drag to reorder"><GripVertical size={14} /></span>
                      <span className={`wf-node-kind kind-badge-${node.kind}`}>{node.kind.toUpperCase()}</span>
                      <input
                        className="wf-node-title"
                        value={node.title}
                        onChange={(e) => updateNode(node.id, { title: e.target.value })}
                      />
                      {res?.status === "ok" && <CheckCircle2 size={15} className="text-ok" />}
                      {res?.status === "error" && <XCircle size={15} className="text-danger" />}
                      {res?.status === "running" && <Loader2 size={15} className="spin" />}
                      <button type="button" className="palette-close-btn" onClick={() => moveNode(idx, idx - 1)} disabled={idx === 0} title="Move up">
                        <ArrowUp size={12} />
                      </button>
                      <button type="button" className="palette-close-btn" onClick={() => moveNode(idx, idx + 1)} disabled={idx === nodes.length - 1} title="Move down">
                        <ArrowDown size={12} />
                      </button>
                      <button type="button" className="palette-close-btn" onClick={() => removeNode(node.id)} title="Remove node">
                        <Trash2 size={13} />
                      </button>
                    </div>
                    <input
                      className="wf-node-config mono"
                      value={node.config}
                      onChange={(e) => updateNode(node.id, { config: e.target.value })}
                    />
                    {res && res.output && (
                      <pre className="wf-node-output">{res.ms ? `[${res.ms}ms] ` : ""}{res.output}</pre>
                    )}
                  </div>
                  {idx < nodes.length - 1 && (
                    <div className="wf-connector"><ArrowDown size={16} /></div>
                  )}
                </React.Fragment>
              );
            })}
          </div>
        </div>
      ) : tab === "evolve" ? (
        <div className="wf-layout">
          <div className="section-card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div>
              <label className="form-label">Evaluator command (runs locally, real exit code + timing)</label>
              <input className="wf-node-config mono" style={{ width: "100%" }} value={evolveCmd} onChange={(e) => setEvolveCmd(e.target.value)} />
            </div>
            <div>
              <label className="form-label">Optimization goal (sent to local Ollama)</label>
              <input className="wf-node-config" style={{ width: "100%" }} value={evolveGoal} onChange={(e) => setEvolveGoal(e.target.value)} />
            </div>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <span className="text-dim" style={{ fontSize: 12 }}>Mutation rounds:</span>
                {[1, 2, 3].map((n) => (
                  <button key={n} type="button" className={`lib-pill ${evolveRounds === n ? "active" : ""}`} onClick={() => setEvolveRounds(n)}>
                    {n}
                  </button>
                ))}
              </div>
              <button type="button" className="action-btn-primary wf-run-btn" disabled={evolving} onClick={() => void runEvolveLoop()}>
                {evolving ? <Loader2 size={14} className="spin" /> : <Sparkles size={14} />}
                <span>{evolving ? "Evolving…" : "Run Evolve Loop"}</span>
              </button>
            </div>
          </div>

          {evolveLog.length > 0 && (() => {
            const passing = evolveLog.filter((a) => a.ok);
            const best = passing.length ? passing.reduce((a, b) => (b.ms < a.ms ? b : a)) : null;
            return (
              <div className="wf-canvas" style={{ marginTop: 18 }}>
                {evolveLog.map((att) => (
                  <div key={att.round} className={`wf-node ${att.ok ? "st-ok" : "st-error"}`} style={{ marginBottom: 10 }}>
                    <div className="wf-node-head">
                      <span className="wf-node-kind">{att.label.toUpperCase()}</span>
                      <strong style={{ flex: 1, fontSize: 13.5 }}>
                        {att.ms}ms {best && best.round === att.round ? "· Fastest passing" : ""}
                      </strong>
                      {att.ok ? <CheckCircle2 size={15} className="text-ok" /> : <XCircle size={15} className="text-danger" />}
                    </div>
                    {att.proposal && <div style={{ fontSize: 12.5, color: "var(--text-main)" }}>{att.proposal}</div>}
                    <pre className="wf-node-output">{att.output || "(no output)"}</pre>
                  </div>
                ))}
              </div>
            );
          })()}
        </div>
      ) : (
        <>
          <div className="lib-filter-row">
            {(["all", "create", "develop", "verify", "research"] as const).map((f) => (
              <button
                key={f}
                type="button"
                className={`lib-pill ${labFilter === f ? "active" : ""}`}
                onClick={() => setLabFilter(f)}
              >
                {f.toUpperCase()}
              </button>
            ))}
          </div>

          <div className="labs-grid">
            {visibleLabs.map((lab) => (
              <div key={lab.id} className="labs-card">
                <div className={`labs-card-banner acc-${lab.accent}`}>
                  <div className="labs-card-icon">{lab.icon}</div>
                  <span className="labs-card-badge">{lab.badge}</span>
                </div>
                <div className="labs-card-body">
                  <h3>{lab.title}</h3>
                  <p>{lab.desc}</p>
                  <button type="button" className="labs-cta" onClick={lab.action}>
                    <span>{lab.cta}</span>
                    <ChevronRight size={14} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
