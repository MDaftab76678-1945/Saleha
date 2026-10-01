"use client";

import React, { useState, useEffect, useRef } from "react";
import { THEME_PRESETS, ThemeTokens, Modal, Switch, Slider } from "@saleha/ui";
import { AGENT_COUNT } from "@saleha/core";
import { DEFAULT_BASE_URL, apiGet, getStoredToken } from "../lib/api";
import {
  Activity, ArrowUp, BookOpen, CircleStop, FileDiff, FlaskConical, FolderGit2, HardDrive, KeyRound,
  MessageSquare, Mic, Monitor, Network, PanelLeftClose, PanelLeftOpen, Paperclip,
  Puzzle, ScanSearch, Settings, ShieldCheck, SquarePen, SquareTerminal, Wrench,
} from "lucide-react";

interface SwarmNode {
  id: string;
  name: string;
  role: string;
  icon: string;
  status: "idle" | "active" | "success";
  timingMs?: number;
}

/** One stage as /api/v2/swarm/execute actually reports it. */
interface SwarmStage {
  stage_id: string;
  agent_role: string;
  status: string;
  duration_ms: number;
  output_summary: string;
}

interface WebNotebookCell {
  id: string;
  type: "code" | "markdown" | "sql" | "swarm";
  source: string;
  output?: string;
  error?: string;
  isExecuting?: boolean;
}

// The number in AGENT_COUNT and the length of this list must agree; the
// assertion below fails the build rather than letting the header claim one
// number while the grid renders another (which is how "19"/"25"/"27" ended
// up on three surfaces of the same page). The list is the BaseAgent
// subclasses in saleha/agents/: TesterAgent (not a BaseAgent) and the
// issue resolver (saleha/core/github) are not; AGENT_COUNT went to 29 on
// 2026-09-30 without this list, and the page answered 500 until it matched.
const ALL_AGENT_NODES: SwarmNode[] = [
  { id: "arch", name: "ArchitectAgent", role: "ADR & Hexagonal Design", icon: "🏛️", status: "idle" },
  { id: "planner", name: "PlannerAgent", role: "Task Decomposition", icon: "🗺️", status: "idle" },
  { id: "designer", name: "DesignerAgent", role: "UI/UX & Tokens", icon: "🎨", status: "idle" },
  { id: "vision", name: "VisionDesignerAgent", role: "Wireframe-to-Code", icon: "👁️", status: "idle" },
  { id: "web_dev", name: "WebDevAgent", role: "HTML5/CSS3/Three.js", icon: "🌐", status: "idle" },
  { id: "developer", name: "DeveloperAgent", role: "Polyglot Microservices", icon: "👨‍💻", status: "idle" },
  { id: "coder", name: "CoderAgent", role: "AST Valid Synthesis", icon: "⚡", status: "idle" },
  { id: "security", name: "SecurityGuardAgent", role: "SAST & OWASP Audit", icon: "🛡️", status: "idle" },
  { id: "qa", name: "QALeadAgent", role: "Pytest Suite Generator", icon: "🧪", status: "idle" },
  { id: "debugger", name: "DebuggerAgent", role: "Traceback Diagnostics", icon: "🔍", status: "idle" },
  { id: "reviewer", name: "ReviewerAgent", role: "Senior Code Review", icon: "🧐", status: "idle" },
  { id: "refactor", name: "RefactorSpecialistAgent", role: "Modern PEP Typing", icon: "♻️", status: "idle" },
  { id: "finops", name: "FinOpsOptimizerAgent", role: "Token Compression", icon: "💰", status: "idle" },
  { id: "devops", name: "DevOpsAgent", role: "Docker & K8s CI/CD", icon: "🐳", status: "idle" },
  { id: "data_eng", name: "DataEngineerAgent", role: "SQL & Vector DB ETL", icon: "📊", status: "idle" },
  { id: "sre", name: "SREIncidentAgent", role: "Outage Log RCA", icon: "🚨", status: "idle" },
  { id: "doc_gen", name: "DocGeneratorAgent", role: "Architecture & Mermaid", icon: "📚", status: "idle" },
  { id: "researcher", name: "DeepResearcherAgent", role: "Recursive Multi-Hop Research", icon: "🔬", status: "idle" },
  { id: "slides", name: "SlidesArchitectAgent", role: "HTML5/Marp Presentation Deck", icon: "📊", status: "idle" },
  { id: "sheets", name: "SheetsAnalystAgent", role: "Polars/Arrow Columnar Analytics", icon: "📈", status: "idle" },
  { id: "claw", name: "SovereignClawAgent", role: "Autonomous Browser & DOM Agent", icon: "🦅", status: "idle" },
  { id: "nb_architect", name: "NotebookArchitectAgent", role: "Interactive Reactive Notebooks", icon: "📓", status: "idle" },
  { id: "voice", name: "VoiceArchitectAgent", role: "Real-Time Spoken Pair-Programmer", icon: "🎙️", status: "idle" },
  { id: "screen", name: "ScreenCopilotAgent", role: "Visual UI Debugger & WCAG Inspector", icon: "👁️", status: "idle" },
  { id: "chaos", name: "ChaosResilienceAgent", role: "Chaos Engineering & Circuit Breaker", icon: "💥", status: "idle" },
  { id: "db_safety", name: "DatabaseSafetyAgent", role: "Schema & Migration Safety", icon: "🗄️", status: "idle" },
  { id: "polyglot_ts", name: "PolyglotTSAgent", role: "TypeScript Monorepo Specialist", icon: "🟦", status: "idle" },
  { id: "skill_creator", name: "NewSkillCreatorAgent", role: "Creates & Registers New Skills", icon: "🧩", status: "idle" },
  { id: "visual_ui", name: "VisualUIAgent", role: "Visual Layout & Accessibility Check", icon: "🖼️", status: "idle" },
];

if (ALL_AGENT_NODES.length !== AGENT_COUNT) {
  throw new Error(
    `Agent count mismatch: AGENT_COUNT is ${AGENT_COUNT} but the node list has ` +
      `${ALL_AGENT_NODES.length}. Re-measure with ` +
      `grep -l "class.*BaseAgent" saleha/agents/*.py | wc -l and fix both.`
  );
}

export default function WebStudioPage() {
  const [themeKey, setThemeKey] = useState<string>("paper");
  const theme: ThemeTokens = THEME_PRESETS[themeKey] || THEME_PRESETS.paper;

  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
  const [activeTab, setActiveTab] = useState<"chat" | "topology" | "diff" | "preview" | "events" | "terminal">("chat");
  const [previewViewport, setPreviewViewport] = useState<"desktop" | "tablet" | "mobile">("desktop");
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isPlusMenuOpen, setIsPlusMenuOpen] = useState(false);
  const [nodes, setNodes] = useState<SwarmNode[]>(ALL_AGENT_NODES);

  // Settings
  const [modelBackend, setModelBackend] = useState("ollama");
  const [temperature, setTemperature] = useState(0.2);
  const [contextBudget, setContextBudget] = useState(8192);

  // Execution state
  const [prompt, setPrompt] = useState("");
  const [isExecuting, setIsExecuting] = useState(false);
  const [hasExecuted, setHasExecuted] = useState(false);
  const [generatedCode, setGeneratedCode] = useState<string>("");

  const previewHtml = React.useMemo(() => {
    if (generatedCode && (generatedCode.includes("<html") || generatedCode.includes("<div") || generatedCode.includes("<button") || generatedCode.includes("export default function"))) {
      if (generatedCode.includes("<html")) return generatedCode;
      return `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <style>
    body { margin: 0; padding: 24px; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #09090b; color: #f4f4f5; display: flex; justify-content: center; align-items: center; min-height: 80vh; }
    * { box-sizing: border-box; }
  </style>
</head>
<body>
  ${generatedCode}
</body>
</html>`;
    }
    return `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <style>
    body {
      margin: 0; padding: 32px; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: #09090b; color: #f4f4f5; display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 85vh;
    }
    .card {
      background: rgba(24, 24, 27, 0.85);
      border: 1px solid rgba(255, 255, 255, 0.12);
      backdrop-filter: blur(12px);
      border-radius: 16px;
      padding: 32px;
      max-width: 440px;
      width: 100%;
      box-shadow: 0 20px 40px rgba(0, 0, 0, 0.6);
      text-align: center;
    }
    .badge {
      display: inline-block;
      padding: 4px 12px;
      border-radius: 999px;
      background: rgba(16, 185, 129, 0.15);
      color: #10b981;
      font-size: 0.75rem;
      font-weight: 700;
      margin-bottom: 16px;
    }
    h2 { margin: 0 0 8px 0; font-size: 1.4rem; color: #ffffff; }
    p { margin: 0 0 24px 0; color: #a1a1aa; font-size: 0.88rem; line-height: 1.5; }
    .btn {
      background: linear-gradient(135deg, #38bdf8, #0ea5e9);
      color: #000000;
      border: none;
      padding: 10px 20px;
      border-radius: 8px;
      font-weight: 700;
      cursor: pointer;
      font-size: 0.85rem;
      transition: transform 0.15s, box-shadow 0.15s;
    }
    .btn:hover { transform: translateY(-1px); box-shadow: 0 6px 20px rgba(56, 189, 248, 0.4); }
  </style>
</head>
<body>
  <div class="card">
    <div class="badge">● LIVE SANDBOX ACTIVE</div>
    <h2>Saleha Reactive Canvas</h2>
    <p>Isolated in-browser DOM sandbox with hot runtime evaluation. Enter your UI prompt above and generate production components instantly.</p>
    <button class="btn" onclick="alert('Saleha Component Sandbox Event Fired!')">Interactive Action</button>
  </div>
</body>
</html>`;
  }, [generatedCode]);
  const [terminalOutput, setTerminalOutput] = useState<string>("Saleha Isolated Execution Terminal Ready.\n");
  const [isRunningInSandbox, setIsRunningInSandbox] = useState(false);
  const [selectedSoul, setSelectedSoul] = useState<string>("sovereign");
  const [isListening, setIsListening] = useState<boolean>(false);
  const [isThinkingExpanded, setIsThinkingExpanded] = useState<boolean>(true);
  // Real per-stage results from /api/v2/swarm/execute, empty until a run
  // actually produces them. This used to be four hardcoded strings shown
  // on every page load, under a "4/4 Verified" badge, beside a fake
  // "PBFT Quorum: 16/19 agents reached 97.4% consensus" -- none of it
  // from the backend, all of it rendered before anything had run. The
  // desktop app had the same panel and it was fixed there; this copy was
  // missed.
  const [stages, setStages] = useState<SwarmStage[]>([]);
  const [inspectMode, setInspectMode] = useState<boolean>(false);
  // Recent runs, read from the backend's own task history (/api/admin/history).
  const [recentRuns, setRecentRuns] = useState<Array<{ goal?: string; success?: boolean; timestamp?: string }>>([]);
  useEffect(() => {
    let cancelled = false;
    apiGet<{ recent?: Array<{ goal?: string; success?: boolean; timestamp?: string }> }>("/api/admin/history?limit=8")
      .then((data) => { if (!cancelled) setRecentRuns(data.recent || []); })
      .catch(() => { /* no backend yet: the list says so */ });
    return () => { cancelled = true; };
  }, []);
  const [eventLogs, setEventLogs] = useState<string[]>([]);

  const toggleVoiceRecognition = () => {
    if (typeof window === "undefined") return;
    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRecognition) {
      alert("Web Speech API is not supported in this browser.");
      return;
    }

    if (isListening) {
      setIsListening(false);
      return;
    }

    try {
      const recognition = new SpeechRecognition();
      recognition.continuous = false;
      recognition.interimResults = false;
      recognition.lang = "en-US";

      recognition.onstart = () => setIsListening(true);
      recognition.onend = () => setIsListening(false);
      recognition.onerror = () => setIsListening(false);

      recognition.onresult = (event: any) => {
        const transcript = event.results[0][0].transcript;
        if (transcript) {
          setPrompt((prev) => (prev ? `${prev} ${transcript}` : transcript));
        }
      };

      recognition.start();
    } catch (e) {
      setIsListening(false);
    }
  };

  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  // 3D Neural Particle Visualizer
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animationId: number;
    let width = (canvas.width = canvas.parentElement?.clientWidth || window.innerWidth);
    let height = (canvas.height = canvas.parentElement?.clientHeight || window.innerHeight);

    const particles: { x: number; y: number; vx: number; vy: number; radius: number }[] = [];
    for (let i = 0; i < 35; i++) {
      particles.push({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.6,
        vy: (Math.random() - 0.5) * 0.6,
        radius: Math.random() * 2 + 1,
      });
    }

    const render = () => {
      ctx.clearRect(0, 0, width, height);
      ctx.fillStyle = theme.accent;
      ctx.strokeStyle = "rgba(255, 255, 255, 0.04)";

      for (let i = 0; i < particles.length; i++) {
        const p = particles[i];
        p.x += p.vx;
        p.y += p.vy;

        if (p.x < 0 || p.x > width) p.vx *= -1;
        if (p.y < 0 || p.y > height) p.vy *= -1;

        ctx.beginPath();
        ctx.arc(p.x, p.y, p.radius, 0, Math.PI * 2);
        ctx.fill();

        for (let j = i + 1; j < particles.length; j++) {
          const p2 = particles[j];
          const dist = Math.hypot(p.x - p2.x, p.y - p2.y);
          if (dist < 80) {
            ctx.beginPath();
            ctx.moveTo(p.x, p.y);
            ctx.lineTo(p2.x, p2.y);
            ctx.stroke();
          }
        }
      }
      animationId = requestAnimationFrame(render);
    };
    render();

    const handleResize = () => {
      if (canvas && canvas.parentElement) {
        width = canvas.width = canvas.parentElement.clientWidth;
        height = canvas.height = canvas.parentElement.clientHeight;
      }
    };
    window.addEventListener("resize", handleResize);

    return () => {
      cancelAnimationFrame(animationId);
      window.removeEventListener("resize", handleResize);
    };
  }, [theme]);

  const handleExecuteSwarm = async (customGoal?: string) => {
    const goalToRun = customGoal || prompt;
    if (!goalToRun.trim()) return;

    setIsExecuting(true);
    setHasExecuted(true);
    setGeneratedCode("// [Swarm Pipeline Engine] Initializing DAG execution...\n");
    setEventLogs((prev) => [
      `[${new Date().toLocaleTimeString()}] TaskAssignedEvent: "${goalToRun.slice(0, 45)}..."`,
      ...prev,
    ]);

    // The backend requires an X-Saleha-Token on every /api/* route. Previously
    // this call sent none, always got a 401, and fell through to a timed
    // simulation that reported a synthesized service, "0 CWEs detected" and
    // "5/5 assertions passed" -- a completely fabricated success for a run that
    // never happened. Failures are now reported as failures.
    const fail = (message: string) => {
      setNodes((prev) => prev.map((n) => ({ ...n, status: "idle" })));
      setGeneratedCode(`// Swarm run did not start.\n// ${message}\n`);
      setEventLogs((prev) => [`[${new Date().toLocaleTimeString()}] ${message}`, ...prev]);
      setStages([]);
      setIsExecuting(false);
    };

    try {
      const token = getStoredToken();
      const resp = await fetch(`${DEFAULT_BASE_URL}/api/v2/swarm/execute`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { "X-Saleha-Token": token } : {}),
        },
        body: JSON.stringify({ goal: goalToRun }),
      });

      if (resp.status === 401) {
        fail(
          "Backend rejected the request: no valid token. The server prints one at startup; open /admin to enter it."
        );
        return;
      }
      if (!resp.ok) {
        fail(`Backend returned ${resp.status}.`);
        return;
      }

      const data = await resp.json();
      setGeneratedCode(data.final_code || "// Run completed but returned no code.");
      setNodes((prev) => prev.map((n) => ({ ...n, status: "success" })));
      setStages(Array.isArray(data.stages) ? data.stages : []);
      setEventLogs((prev) => [
        `[${new Date().toLocaleTimeString()}] Swarm pipeline completed: execution ID ${data.execution_id}`,
        `[${new Date().toLocaleTimeString()}] ADR generated: ${data.adr_title}`,
        ...prev,
      ]);
      setIsExecuting(false);
    } catch {
      fail(`Could not reach the backend at ${DEFAULT_BASE_URL}. Start it with: saleha serve`);
    }
  };

  // What Saleha can actually do, as a first step: each card fills the prompt.
  const startCards = [
    { icon: Wrench, title: "Fix failing tests", desc: "Finds the cause, tries small fixes, keeps one only when your tests prove it.",
      prompt: "Fix the failing tests in this repository and show me the proof receipt" },
    { icon: ShieldCheck, title: "Review a change", desc: "A security and quality review of the files you point at.",
      prompt: "Review my latest changes for security and quality issues" },
    { icon: BookOpen, title: "Explain this codebase", desc: "Maps the modules, entry points and how they connect.",
      prompt: "Explain how this codebase is structured" },
    { icon: FlaskConical, title: "Write tests", desc: "Adds tests for a module and runs them.",
      prompt: "Write tests for the billing module and run them" },
  ];

  return (
    <div
      style={{
        backgroundColor: theme.bgBase,
        color: theme.textMain,
        height: "100vh",
        display: "flex",
        fontFamily: "'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif",
        position: "relative",
        overflow: "hidden",
      }}
    >

      {/* Sovereign Navigation Sidebar */}
      <aside
        style={{
          width: isSidebarCollapsed ? "68px" : "240px",
          background: theme.bgSurface,
          borderRight: `1px solid ${theme.borderSubtle}`,
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "1rem 0.75rem",
          zIndex: 20,
          transition: "width 0.25s ease",
          position: "relative",
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          {/* Top Brand Bar */}
          <div style={{ display: "flex", alignItems: "center", justifyContent: isSidebarCollapsed ? "center" : "space-between", padding: "0 0.25rem" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
              <div
                style={{
                  width: "32px",
                  height: "32px",
                  borderRadius: "8px",
                  background: theme.textBright,
                  color: theme.bgBase,
                  fontFamily: "'Newsreader', Georgia, serif",
                  fontSize: "1.2rem",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                }}
              >
                S
              </div>
              {!isSidebarCollapsed && (
                <span style={{ fontWeight: 600, fontSize: "1rem", color: theme.textBright, letterSpacing: "-0.01em" }}>
                  Saleha
                </span>
              )}
            </div>
            <button
              onClick={() => setIsSidebarCollapsed(!isSidebarCollapsed)}
              style={{
                background: "transparent",
                border: "none",
                color: theme.textDim,
                cursor: "pointer",
                fontSize: "1rem",
                padding: "0.2rem",
              }}
              title="Toggle Sidebar"
            >
              {isSidebarCollapsed ? <PanelLeftOpen size={16} strokeWidth={1.75} /> : <PanelLeftClose size={16} strokeWidth={1.75} />}
            </button>
          </div>

          {/* New Chat Button (Ctrl K) */}
          <button
            onClick={() => { setPrompt(""); setHasExecuted(false); setActiveTab("chat"); }}
            style={{
              background: theme.bgElevated,
              border: `1px solid ${theme.borderSubtle}`,
              color: theme.textBright,
              padding: "0.55rem 0.75rem",
              borderRadius: "10px",
              display: "flex",
              alignItems: "center",
              justifyContent: isSidebarCollapsed ? "center" : "space-between",
              cursor: "pointer",
              fontSize: "0.82rem",
              fontWeight: 600,
              transition: "all 0.2s",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <SquarePen size={16} strokeWidth={1.75} />
              {!isSidebarCollapsed && <span>New Session</span>}
            </div>
            {!isSidebarCollapsed && (
              <span style={{ fontSize: "0.68rem", color: theme.textDim, background: theme.bgBase, padding: "0.1rem 0.35rem", borderRadius: "4px", border: `1px solid ${theme.borderSubtle}` }}>
                Ctrl K
              </span>
            )}
          </button>

          {/* Navigation Capabilities */}
          <div style={{ display: "flex", flexDirection: "column", gap: "0.3rem" }}>
            {[
              { id: "chat", label: "Workspace", icon: MessageSquare },
              { id: "topology", label: `Agents (${AGENT_COUNT})`, icon: Network },
              { id: "preview", label: "Preview", icon: Monitor },
              { id: "diff", label: "Code changes", icon: FileDiff },
              { id: "terminal", label: "Terminal", icon: SquareTerminal },
              { id: "events", label: "Activity", icon: Activity },
            ].map((item) => (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id as any)}
                style={{
                  background: activeTab === item.id ? theme.bgElevated : "transparent",
                  border: activeTab === item.id ? `1px solid ${theme.borderSubtle}` : "1px solid transparent",
                  color: activeTab === item.id ? theme.textBright : theme.textDim,
                  padding: "0.5rem 0.65rem",
                  borderRadius: "8px",
                  display: "flex",
                  alignItems: "center",
                  gap: "0.6rem",
                  cursor: "pointer",
                  fontSize: "0.8rem",
                  fontWeight: activeTab === item.id ? 700 : 500,
                  justifyContent: isSidebarCollapsed ? "center" : "flex-start",
                }}
              >
                <item.icon size={16} strokeWidth={1.75} />
                {!isSidebarCollapsed && <span>{item.label}</span>}
              </button>
            ))}
          </div>

          {/* Recent: the backend's real task history */}
          {!isSidebarCollapsed && (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.15rem", marginTop: "0.5rem" }}>
              <div style={{ fontSize: "0.7rem", fontWeight: 600, color: theme.textDim, padding: "0 0.65rem 0.35rem", letterSpacing: "0.02em" }}>Recent</div>
              {recentRuns.length === 0 && (
                <div style={{ fontSize: "0.76rem", color: theme.textDim, padding: "0.2rem 0.65rem" }}>Runs appear here once the backend is running (saleha serve).</div>
              )}
              {recentRuns.slice(0, 7).map((run, i) => (
                <button
                  key={`${run.timestamp || ""}-${i}`}
                  onClick={() => { setPrompt(run.goal || ""); setActiveTab("chat"); }}
                  title={run.goal}
                  style={{
                    background: "transparent",
                    border: "none",
                    color: theme.textMain,
                    padding: "0.4rem 0.65rem",
                    borderRadius: "8px",
                    display: "flex",
                    alignItems: "center",
                    gap: "0.55rem",
                    cursor: "pointer",
                    fontSize: "0.78rem",
                    textAlign: "left",
                    fontFamily: "inherit",
                  }}
                >
                  <span style={{ width: "6px", height: "6px", borderRadius: "50%", flex: "none", background: run.success ? theme.accentGreen : theme.accentRed }} />
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", flex: 1 }}>{run.goal}</span>
                  <span style={{ fontSize: "0.68rem", color: theme.textDim, flex: "none" }}>
                    {run.timestamp ? new Date(run.timestamp.replace(" ", "T")).toLocaleDateString(undefined, { month: "short", day: "numeric" }) : ""}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Sidebar Footer */}
        <div style={{ borderTop: `1px solid ${theme.borderSubtle}`, paddingTop: "0.75rem", display: "flex", alignItems: "center", justifyContent: isSidebarCollapsed ? "center" : "space-between" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", overflow: "hidden" }}>
            <div
              style={{
                width: "26px",
                height: "26px",
                borderRadius: "50%",
                background: theme.bgElevated,
                border: `1px solid ${theme.borderSubtle}`,
                color: theme.textMain,
                fontSize: "0.75rem",
                fontWeight: 600,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <HardDrive size={13} strokeWidth={1.75} />
            </div>
            {!isSidebarCollapsed && (
              <div style={{ display: "flex", flexDirection: "column" }}>
                <span style={{ fontSize: "0.78rem", fontWeight: 600, color: theme.textBright }}>Local workspace</span>
                <span style={{ fontSize: "0.68rem", color: theme.textDim }}>Runs on this machine</span>
              </div>
            )}
          </div>
          {!isSidebarCollapsed && (
            <button
              onClick={() => setIsSettingsOpen(true)}
              style={{
                background: "transparent",
                border: "none",
                color: theme.textDim,
                cursor: "pointer",
                fontSize: "1rem",
                display: "flex",
              }}
              title="Settings"
            >
              <Settings size={16} strokeWidth={1.75} />
            </button>
          )}
        </div>
      </aside>

      {/* MAIN CENTER WORKSPACE */}
      <main style={{ flex: 1, display: "flex", flexDirection: "column", position: "relative", zIndex: 10, overflow: "hidden" }}>
        {/* Top Header Bar */}
        <header
          style={{
            height: "52px",
            borderBottom: `1px solid ${theme.borderSubtle}`,
            padding: "0 1.5rem",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            background: theme.bgBase,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
            <span style={{ fontSize: "0.85rem", fontWeight: 700, color: theme.textBright }}>
              {activeTab === "chat" ? "Workspace" : activeTab === "topology" ? "Agents" : activeTab === "diff" ? "Code changes" : activeTab === "terminal" ? "Terminal" : activeTab === "preview" ? "Preview" : "Activity"}
            </span>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
            <select
              value={themeKey}
              onChange={(e) => setThemeKey(e.target.value)}
              style={{
                background: theme.bgElevated,
                border: `1px solid ${theme.borderSubtle}`,
                color: theme.textBright,
                padding: "0.3rem 0.6rem",
                borderRadius: "6px",
                fontSize: "0.72rem",
                fontWeight: 600,
                outline: "none",
                cursor: "pointer",
              }}
            >
              {Object.entries(THEME_PRESETS).map(([k, v]) => (
                <option key={k} value={k} style={{ background: theme.bgSurface, color: theme.textBright }}>
                  {v.name}
                </option>
              ))}
            </select>
            <button
              onClick={() => setIsSettingsOpen(true)}
              style={{
                background: theme.bgElevated,
                border: `1px solid ${theme.borderSubtle}`,
                color: theme.textBright,
                padding: "0.3rem 0.65rem",
                borderRadius: "6px",
                fontSize: "0.75rem",
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              <Settings size={14} strokeWidth={1.75} style={{ marginRight: 6, verticalAlign: "-2px" }} />
              Settings
            </button>
          </div>
        </header>

        {/* Center Canvas Area */}
        <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", alignItems: "center", padding: "2.5rem 1.5rem 1.5rem" }}>
          {/* Sovereign Brand Hero Title */}
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", marginBottom: "2rem" }}>
            <h1
              style={{
                fontFamily: "'Newsreader', Georgia, serif",
                fontSize: "2.6rem",
                fontWeight: 400,
                color: theme.textBright,
                letterSpacing: "-0.02em",
                margin: 0,
              }}
            >
              What should we work on?
            </h1>
            <p style={{ margin: "0.4rem 0 0", fontSize: "0.85rem", color: theme.textDim, fontWeight: 500 }}>
              Local AI agents for your code. A fix counts only when your tests prove it.
            </p>
          </div>

          {/* Floating Sovereign Omnibox Card */}
          <div
            style={{
              width: "100%",
              maxWidth: "760px",
              background: theme.bgSurface,
              border: `1px solid ${theme.borderSubtle}`,
              borderRadius: "16px",
              padding: "1rem 1.25rem",
              boxShadow: "0 1px 2px rgba(20, 20, 19, 0.04), 0 12px 32px -16px rgba(20, 20, 19, 0.22)",
              display: "flex",
              flexDirection: "column",
              gap: "0.85rem",
              position: "relative",
            }}
          >
            <textarea
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleExecuteSwarm();
                }
              }}
              placeholder="Describe a task, paste an error, or ask about your code"
              style={{
                width: "100%",
                minHeight: "75px",
                background: "transparent",
                border: "none",
                outline: "none",
                color: theme.textBright,
                fontFamily: "inherit",
                fontSize: "0.95rem",
                lineHeight: 1.5,
                resize: "none",
              }}
            />

            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", borderTop: `1px solid ${theme.borderSubtle}`, paddingTop: "0.75rem" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "0.4rem", position: "relative" }}>
                <button
                  onClick={() => setIsPlusMenuOpen(!isPlusMenuOpen)}
                  style={{
                    width: "32px",
                    height: "32px",
                    borderRadius: "8px",
                    background: theme.bgElevated,
                    border: `1px solid ${theme.borderSubtle}`,
                    color: theme.textBright,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    cursor: "pointer",
                    fontSize: "1rem",
                    fontWeight: 500,
                  }}
                  title="Attach Files, Git Repos, or Datasets"
                >
                  +
                </button>

                {/* Plus Menu Flyout */}
                {isPlusMenuOpen && (
                  <div
                    style={{
                      position: "absolute",
                      bottom: "40px",
                      left: 0,
                      width: "210px",
                      background: theme.bgElevated,
                      border: `1px solid ${theme.borderSubtle}`,
                      borderRadius: "10px",
                      padding: "0.4rem",
                      boxShadow: "0 12px 32px -12px rgba(20, 20, 19, 0.28)",
                      zIndex: 100,
                      display: "flex",
                      flexDirection: "column",
                      gap: "0.2rem",
                    }}
                  >
                    {[
                      { icon: Paperclip, label: "Attach a file or mockup", action: () => { setPrompt("Analyze UI wireframe layout"); setIsPlusMenuOpen(false); } },
                      { icon: FolderGit2, label: "Connect a git repository", action: () => { setPrompt("Scan repository for race conditions"); setIsPlusMenuOpen(false); } },
                      { icon: Puzzle, label: "Add a skill", action: () => { setPrompt("Apply BigQuery SQL optimizer skill"); setIsPlusMenuOpen(false); } },
                      { icon: KeyRound, label: "Secrets and .env", action: () => { setPrompt("Audit environment secrets"); setIsPlusMenuOpen(false); } },
                    ].map((m, idx) => (
                      <button
                        key={idx}
                        onClick={m.action}
                        style={{
                          background: "transparent",
                          border: "none",
                          color: theme.textBright,
                          padding: "0.45rem 0.6rem",
                          borderRadius: "6px",
                          display: "flex",
                          alignItems: "center",
                          gap: "0.5rem",
                          fontSize: "0.78rem",
                          cursor: "pointer",
                          textAlign: "left",
                        }}
                      >
                        <m.icon size={15} strokeWidth={1.75} />
                        <span>{m.label}</span>
                      </button>
                    ))}
                  </div>
                )}
                <button
                  onClick={toggleVoiceRecognition}
                  style={{
                    width: "32px",
                    height: "32px",
                    borderRadius: "8px",
                    background: isListening ? theme.accentRed : theme.bgElevated,
                    border: `1px solid ${isListening ? theme.accentRed : theme.borderSubtle}`,
                    color: isListening ? "#ffffff" : theme.textBright,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    cursor: "pointer",
                    fontSize: "0.95rem",
                    boxShadow: "none",
                    transition: "all 0.2s",
                  }}
                  title={isListening ? "Listening... Click to stop" : "Voice-to-Code Dictation (English / Hindi)"}
                >
                  {isListening ? <CircleStop size={16} strokeWidth={1.75} /> : <Mic size={16} strokeWidth={1.75} />}
                </button>
              </div>

              <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                <select
                  value={selectedSoul}
                  onChange={(e) => {
                    const newSoul = e.target.value;
                    setSelectedSoul(newSoul);
                    // Was posting to a relative path (the Next.js origin, which
                    // serves no such route) with no auth token, so the soul was
                    // never actually switched on the backend.
                    fetch(`${DEFAULT_BASE_URL}/api/souls/use`, {
                      method: "POST",
                      headers: {
                        "Content-Type": "application/json",
                        ...(getStoredToken() ? { "X-Saleha-Token": getStoredToken() } : {}),
                      },
                      body: JSON.stringify({ soul: newSoul }),
                    }).catch(() => {});
                  }}
                  style={{
                    fontSize: "0.75rem",
                    color: theme.textMain,
                    background: theme.bgElevated,
                    padding: "0.3rem 0.5rem",
                    borderRadius: "6px",
                    border: `1px solid ${theme.borderSubtle}`,
                    fontWeight: 600,
                    outline: "none",
                    cursor: "pointer",
                  }}
                  title="Active SoulSpec Cognitive Persona"
                >
                  <option value="sovereign">Default</option>
                  <option value="artisan">Artisan</option>
                  <option value="architect">Architect</option>
                  <option value="sentinel">Sentinel</option>
                  <option value="auditor">Auditor</option>
                  <option value="speedrunner">Speedrunner</option>
                  <option value="sage">Sage</option>
                  <option value="sre">SRE</option>
                  <option value="alchemist">Alchemist</option>
                  <option value="minimalist">Minimalist</option>
                </select>

                <span
                  style={{
                    fontSize: "0.75rem",
                    color: theme.textDim,
                    background: theme.bgElevated,
                    padding: "0.3rem 0.65rem",
                    borderRadius: "6px",
                    border: `1px solid ${theme.borderSubtle}`,
                    fontWeight: 600,
                  }}
                >
                  Local model
                </span>

                <button
                  onClick={() => handleExecuteSwarm()}
                  disabled={isExecuting || !prompt.trim()}
                  style={{
                    width: "34px",
                    height: "34px",
                    borderRadius: "50%",
                    background: isExecuting || !prompt.trim() ? theme.bgElevated : theme.textBright,
                    color: isExecuting || !prompt.trim() ? theme.textDim : theme.bgBase,
                    border: "none",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontWeight: 900,
                    fontSize: "1.1rem",
                    cursor: isExecuting || !prompt.trim() ? "not-allowed" : "pointer",
                    boxShadow: "none",
                  }}
                >
                  <ArrowUp size={17} strokeWidth={2} />
                </button>
              </div>
            </div>
          </div>

          {/* Start cards */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "0.75rem", marginTop: "1.5rem", width: "100%", maxWidth: "760px" }}>
            {startCards.map((card) => (
              <button
                key={card.title}
                onClick={() => { setPrompt(card.prompt); setActiveTab("chat"); }}
                style={{
                  background: theme.bgSurface,
                  border: `1px solid ${theme.borderSubtle}`,
                  borderRadius: "12px",
                  padding: "0.95rem 1rem",
                  display: "flex",
                  gap: "0.8rem",
                  alignItems: "flex-start",
                  textAlign: "left",
                  cursor: "pointer",
                  color: theme.textMain,
                  fontFamily: "inherit",
                }}
              >
                <span style={{ width: "30px", height: "30px", flex: "none", borderRadius: "8px", background: theme.bgElevated, display: "flex", alignItems: "center", justifyContent: "center", color: theme.textBright }}>
                  <card.icon size={16} strokeWidth={1.75} />
                </span>
                <span style={{ display: "flex", flexDirection: "column", gap: "0.2rem" }}>
                  <span style={{ fontSize: "0.86rem", fontWeight: 600, color: theme.textBright }}>{card.title}</span>
                  <span style={{ fontSize: "0.78rem", lineHeight: 1.45, color: theme.textDim }}>{card.desc}</span>
                </span>
              </button>
            ))}
            <button
              onClick={() => setInspectMode(!inspectMode)}
              style={{
                gridColumn: "1 / -1",
                justifySelf: "center",
                background: inspectMode ? theme.accentGlow : theme.bgSurface,
                border: `1px solid ${inspectMode ? theme.accent : theme.borderSubtle}`,
                color: inspectMode ? theme.accent : theme.textDim,
                padding: "0.35rem 0.85rem",
                borderRadius: "999px",
                fontSize: "0.78rem",
                fontWeight: 600,
                cursor: "pointer",
                display: "flex",
                alignItems: "center",
                gap: "0.4rem",
                transition: "all 0.2s",
                boxShadow: "none",
              }}
              title="Click-to-Inspect UI Elements to synthesize instant targeted diffs"
            >
              <ScanSearch size={14} strokeWidth={1.75} />
              <span>Inspect UI{inspectMode ? ": on" : ""}</span>
            </button>
          </div>

          {/* DOM Click-to-Inspect Inspector Banner */}
          {inspectMode && (
            <div
              style={{
                width: "100%",
                maxWidth: "760px",
                marginTop: "1rem",
                background: "rgba(56, 189, 248, 0.08)",
                border: `1px dashed ${theme.accent}`,
                borderRadius: "10px",
                padding: "0.75rem 1rem",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "1rem",
                animation: "pulse 2s infinite ease-in-out",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                <span style={{ fontSize: "1.1rem" }}>🎯</span>
                <div>
                  <div style={{ fontSize: "0.8rem", fontWeight: 700, color: theme.accent }}>
                    Click-to-Inspect Active
                  </div>
                  <div style={{ fontSize: "0.72rem", color: theme.textDim }}>
                    Select any UI container to generate AST micro-edits
                  </div>
                </div>
              </div>
              <div style={{ display: "flex", gap: "0.4rem" }}>
                {[
                  { label: "Glassmorphism", prompt: "Add frosted-glass backdrop-filter and subtle gradient border" },
                  { label: "Compact Density", prompt: "Refactor layout for compact high-density data analytics" },
                  { label: "Haptic Feedback", prompt: "Inject micro-interactions and smooth scale hover transitions" },
                ].map((action, i) => (
                  <button
                    key={i}
                    onClick={() => {
                      setPrompt(action.prompt);
                      handleExecuteSwarm(action.prompt);
                    }}
                    style={{
                      background: theme.bgElevated,
                      border: `1px solid ${theme.borderSubtle}`,
                      color: theme.textBright,
                      padding: "0.25rem 0.55rem",
                      borderRadius: "6px",
                      fontSize: "0.7rem",
                      fontWeight: 600,
                      cursor: "pointer",
                    }}
                  >
                    + {action.label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Per-stage results from the last real run. Hidden entirely until
              one has produced stages -- there is nothing honest to show
              before that. */}
          {(isExecuting || stages.length > 0) && (
          <div
            style={{
              width: "100%",
              maxWidth: "760px",
              marginTop: "1.25rem",
              background: theme.bgSurface,
              border: `1px solid ${isExecuting ? theme.accent : theme.borderSubtle}`,
              borderRadius: "12px",
              overflow: "hidden",
              transition: "border-color 0.2s, box-shadow 0.2s",
              boxShadow: isExecuting ? `0 0 15px ${theme.accentGlow}` : "none",
            }}
          >
            <div
              onClick={() => setIsThinkingExpanded(!isThinkingExpanded)}
              style={{
                padding: "0.7rem 1rem",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                cursor: "pointer",
                background: "rgba(255, 255, 255, 0.02)",
                userSelect: "none",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                <span style={{ fontSize: "1rem" }}>{isExecuting ? "🧠" : "✨"}</span>
                <span style={{ fontSize: "0.82rem", fontWeight: 700, color: theme.textBright }}>
                  Pipeline Stages {isExecuting ? "(Running...)" : ""}
                </span>
                {(() => {
                  // Counted from the stages the backend actually reported,
                  // not asserted. A stage the backend did not mark
                  // "success" is not counted as one.
                  const ok = stages.filter((s) => s.status === "success").length;
                  return (
                    <span
                      style={{
                        fontSize: "0.68rem",
                        padding: "0.15rem 0.5rem",
                        borderRadius: "999px",
                        background: isExecuting ? "rgba(56, 189, 248, 0.15)" : "rgba(16, 185, 129, 0.15)",
                        color: isExecuting ? theme.accent : theme.accentGreen,
                        fontWeight: 700,
                      }}
                    >
                      {isExecuting ? "Running" : `${ok}/${stages.length} succeeded`}
                    </span>
                  );
                })()}
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <span style={{ fontSize: "0.72rem", color: theme.textDim }}>
                  {stages.length} stages
                </span>
                <span style={{ fontSize: "0.75rem", color: theme.textDim, transform: isThinkingExpanded ? "rotate(180deg)" : "rotate(0deg)", transition: "transform 0.2s" }}>
                  ▼
                </span>
              </div>
            </div>

            {isThinkingExpanded && (
              <div
                style={{
                  padding: "0.85rem 1rem",
                  borderTop: `1px solid ${theme.borderSubtle}`,
                  display: "flex",
                  flexDirection: "column",
                  gap: "0.5rem",
                  background: "rgba(0, 0, 0, 0.25)",
                }}
              >
                {/* Real stages, exactly as the backend reported them. */}
                <div style={{ display: "flex", flexDirection: "column", gap: "0.4rem" }}>
                  {isExecuting && stages.length === 0 && (
                    <div style={{ fontSize: "0.78rem", color: theme.textDim }}>
                      Waiting for the backend to report stages...
                    </div>
                  )}
                  {stages.map((stage) => (
                    <div
                      key={stage.stage_id}
                      style={{ display: "flex", alignItems: "center", gap: "0.55rem", fontSize: "0.78rem" }}
                    >
                      <span
                        style={{
                          color: stage.status === "success" ? theme.accentGreen : theme.textDim,
                          fontSize: "0.75rem",
                        }}
                      >
                        ●
                      </span>
                      <span style={{ color: theme.textDim }}>[{stage.agent_role}]</span>
                      <span style={{ color: theme.textBright, fontWeight: 500, flex: 1 }}>
                        {stage.output_summary}
                      </span>
                      <span style={{ color: theme.textDim, fontSize: "0.7rem" }}>
                        {stage.duration_ms}ms
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
          )}

          {/* Interactive Workspace Views */}
          <div style={{ width: "100%", maxWidth: "980px", marginTop: "2rem" }}>
            {/* View 1: Agent topology grid with swarm DAG edge animations */}
            {activeTab === "topology" && (
              <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
                <div style={{ background: theme.bgSurface, border: `1px solid ${theme.borderSubtle}`, borderRadius: "12px", padding: "1rem" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
                    <span style={{ fontSize: "0.8rem", color: theme.accent, fontWeight: 700 }}>
                      ⚡ Real-Time Swarm DAG Message Flow & Consensus Pipeline
                    </span>
                    <span style={{ fontSize: "0.68rem", color: theme.accentGreen, background: "rgba(16, 185, 129, 0.15)", padding: "0.15rem 0.5rem", borderRadius: "999px", fontWeight: 700 }}>
                      ● High-Throughput Bus
                    </span>
                  </div>
                  <svg viewBox="0 0 900 120" style={{ width: "100%", height: "100px", background: theme.bgBase, borderRadius: "8px" }}>
                    <defs>
                      <linearGradient id="gradFlow" x1="0%" y1="0%" x2="100%" y2="0%">
                        <stop offset="0%" stopColor="#38bdf8" />
                        <stop offset="50%" stopColor="#10b981" />
                        <stop offset="100%" stopColor="#a855f7" />
                      </linearGradient>
                      <filter id="glow">
                        <feGaussianBlur stdDeviation="3" result="coloredBlur"/>
                        <feMerge>
                          <feMergeNode in="coloredBlur"/>
                          <feMergeNode in="SourceGraphic"/>
                        </feMerge>
                      </filter>
                    </defs>
                    <path d="M 80 60 Q 220 10, 360 60 T 640 60 T 820 60" fill="none" stroke="rgba(255,255,255,0.1)" strokeWidth="3" />
                    <path d="M 80 60 Q 220 10, 360 60 T 640 60 T 820 60" fill="none" stroke="url(#gradFlow)" strokeWidth="3" strokeDasharray="12 8" filter="url(#glow)">
                      <animate attributeName="stroke-dashoffset" from="100" to="0" dur="2s" repeatCount="indefinite" />
                    </path>
                    {[
                      { x: 80, name: "Architect", icon: "🏛️" },
                      { x: 260, name: "Planner", icon: "🗺️" },
                      { x: 440, name: "Coder", icon: "⚡" },
                      { x: 620, name: "Security", icon: "🛡️" },
                      { x: 820, name: "Arbiter", icon: "👑" },
                    ].map((pt, i) => (
                      <g key={i}>
                        <circle cx={pt.x} cy="60" r="22" fill={theme.bgElevated} stroke={theme.accent} strokeWidth="2" />
                        <text x={pt.x} y="66" textAnchor="middle" fontSize="16">{pt.icon}</text>
                        <text x={pt.x} y="102" textAnchor="middle" fill={theme.textDim} fontSize="11" fontWeight="600">{pt.name}</text>
                      </g>
                    ))}
                  </svg>
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))", gap: "0.75rem" }}>
                  {nodes.map((node) => (
                    <div
                      key={node.id}
                      style={{
                        background: theme.bgSurface,
                        border: `1px solid ${node.status === "active" ? theme.accent : node.status === "success" ? theme.accentGreen : theme.borderSubtle}`,
                        borderRadius: "10px",
                        padding: "0.75rem",
                        display: "flex",
                        alignItems: "center",
                        gap: "0.65rem",
                        boxShadow: node.status === "active" ? `0 0 15px ${theme.accentGlow}` : "none",
                      }}
                    >
                      <div style={{ fontSize: "1.5rem" }}>{node.icon}</div>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontWeight: 700, fontSize: "0.82rem", color: theme.textBright, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                          {node.name}
                        </div>
                        <div style={{ fontSize: "0.7rem", color: theme.textDim }}>{node.role}</div>
                      </div>
                      <span
                        style={{
                          fontSize: "0.62rem",
                          padding: "0.15rem 0.4rem",
                          borderRadius: "999px",
                          fontWeight: 700,
                          background: node.status === "success" ? "rgba(16,185,129,0.15)" : node.status === "active" ? "rgba(56,189,248,0.15)" : theme.bgElevated,
                          color: node.status === "success" ? theme.accentGreen : node.status === "active" ? theme.accent : theme.textDim,
                        }}
                      >
                        {node.status === "success" ? "DONE" : node.status === "active" ? "RUN" : "IDLE"}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* View 2: Live In-Browser Sandbox Preview */}
            {activeTab === "preview" && (
              <div style={{ background: theme.bgSurface, border: `1px solid ${theme.borderSubtle}`, borderRadius: "12px", padding: "1rem", display: "flex", flexDirection: "column", gap: "0.85rem" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                    <span style={{ fontSize: "0.82rem", color: theme.accentGreen, fontWeight: 700 }}>
                      🌐 Live Component Sandbox (Zero-Latency iframe)
                    </span>
                    <span style={{ fontSize: "0.68rem", color: theme.textDim, background: theme.bgElevated, padding: "0.15rem 0.45rem", borderRadius: "4px" }}>
                      Isolated VFS
                    </span>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
                    {[
                      { id: "desktop", label: "🖥️ Desktop (100%)", width: "100%" },
                      { id: "tablet", label: "📟 Tablet (768px)", width: "768px" },
                      { id: "mobile", label: "📱 Mobile (375px)", width: "375px" },
                    ].map((vp) => (
                      <button
                        key={vp.id}
                        onClick={() => setPreviewViewport(vp.id as any)}
                        style={{
                          background: previewViewport === vp.id ? theme.accent : theme.bgElevated,
                          color: previewViewport === vp.id ? "#000000" : theme.textDim,
                          border: `1px solid ${theme.borderSubtle}`,
                          borderRadius: "6px",
                          padding: "0.25rem 0.55rem",
                          fontSize: "0.72rem",
                          fontWeight: 600,
                          cursor: "pointer",
                          transition: "all 0.15s",
                        }}
                      >
                        {vp.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div style={{ display: "flex", justifyContent: "center", width: "100%", background: "#09090b", borderRadius: "8px", overflow: "hidden", border: `1px solid ${theme.borderSubtle}`, minHeight: "460px" }}>
                  <iframe
                    srcDoc={previewHtml}
                    title="Saleha Live Component Sandbox"
                    sandbox="allow-scripts allow-modals"
                    style={{
                      width: previewViewport === "mobile" ? "375px" : previewViewport === "tablet" ? "768px" : "100%",
                      height: "500px",
                      border: "none",
                      transition: "width 0.3s ease-in-out",
                      background: "#000000",
                    }}
                  />
                </div>
              </div>
            )}

            {/* View 4: AST Diff */}
            {activeTab === "diff" && (
              <div style={{ background: theme.bgSurface, border: `1px solid ${theme.borderSubtle}`, borderRadius: "12px", padding: "1rem" }}>
                <pre style={{ margin: 0, fontFamily: "monospace", fontSize: "0.85rem", color: theme.textBright, background: theme.bgBase, padding: "1rem", borderRadius: "8px", overflowX: "auto" }}>
                  {generatedCode || "# Enter a prompt above and click ↑ to synthesize AST verified code..."}
                </pre>
              </div>
            )}

            {/* View 5: Live Terminal */}
            {activeTab === "terminal" && (
              <div style={{ background: theme.bgSurface, border: `1px solid ${theme.borderSubtle}`, borderRadius: "12px", padding: "1rem" }}>
                <pre style={{ margin: 0, fontFamily: "monospace", fontSize: "0.82rem", color: theme.textBright, background: theme.bgBase, padding: "1rem", borderRadius: "8px", minHeight: "180px" }}>
                  {terminalOutput}
                </pre>
              </div>
            )}

            {/* View 6: Events */}
            {activeTab === "events" && (
              <div style={{ background: theme.bgSurface, border: `1px solid ${theme.borderSubtle}`, borderRadius: "12px", padding: "1rem" }}>
                <div style={{ display: "flex", flexDirection: "column", gap: "0.45rem" }}>
                  {eventLogs.map((log, idx) => (
                    <div key={idx} style={{ fontFamily: "monospace", fontSize: "0.78rem", color: theme.textBright, background: theme.bgBase, padding: "0.55rem 0.75rem", borderRadius: "6px", borderLeft: `3px solid ${theme.accent}` }}>
                      {log}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </main>

      {/* Settings Modal */}
      <Modal isOpen={isSettingsOpen} onClose={() => setIsSettingsOpen(false)} title="Studio Preferences" theme={theme}>
        <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
          <div>
            <label style={{ fontSize: "0.8rem", color: theme.textDim, fontWeight: 700, textTransform: "uppercase" }}>
              Model Provider Engine
            </label>
            <select
              value={modelBackend}
              onChange={(e) => setModelBackend(e.target.value)}
              style={{
                width: "100%",
                marginTop: "0.35rem",
                background: theme.bgElevated,
                border: `1px solid ${theme.borderSubtle}`,
                color: theme.textBright,
                padding: "0.6rem",
                borderRadius: "8px",
                outline: "none",
              }}
            >
              <option value="ollama">Ollama Local (DeepSeek-R1 / Qwen2.5-Coder) - $0/mo Private</option>
              <option value="deepseek">DeepSeek V3 API (High Speed)</option>
              <option value="anthropic">Sovereign Pro (Ultra-Deep Reasoning)</option>
              <option value="openai">OpenAI GPT-4o</option>
            </select>
          </div>

          <Slider value={temperature} min={0.0} max={1.0} step={0.05} onChange={setTemperature} label="Sampling Temperature" theme={theme} />
          <Slider value={contextBudget} min={2048} max={32768} step={1024} onChange={setContextBudget} label="Context Budget" unit="tokens" theme={theme} />
        </div>
      </Modal>
    </div>
  );
}
