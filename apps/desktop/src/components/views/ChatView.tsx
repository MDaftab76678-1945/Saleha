import React, { useState, useRef, useEffect } from "react";
import {
  Send,
  Terminal,
  CheckCircle2,
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  ShieldCheck,
  Sparkles,
  Paperclip,
  FileCode,
  Mic,
  Cpu,
  Eye,
  MessageSquare,
  FolderTree,
  XCircle,
  Square,
  Target,
  Monitor,
  ClipboardList,
  Camera,
  Lock,
  ArrowUp,
  Zap,
  Scale,
  Shield,
  BrainCircuit,
} from "lucide-react";
import { BackendStatus, ChatMessage, ToolCallExecution, Artifact, ChatSession, NavTab } from "../../types";
import type { ReasoningMode } from "../CommandPalette";
import { ProjectExplorer } from "../ProjectExplorer";
import { SessionsDrawer } from "../SessionsDrawer";
import { ArtifactsCanvas } from "../ArtifactsCanvas";
import { ApprovalModal } from "../ApprovalModal";
import { VoiceModal } from "../VoiceModal";
import { FlightRecorder } from "../FlightRecorder";
import { Markdown } from "../Markdown";
import { sendAgentPrompt, executeTerminalCommand, verifyFunctionSmt, probeLocalOllama, startAgentJob, cancelAgentJob, approveAgentJob, fetchAgentJob, DEFAULT_AGENT_ID, CHAT_AGENT_ID } from "../../services/api";
import { readText } from "../../services/files";

const SESSIONS_KEY = "saleha_desktop_sessions";
const ACTIVE_KEY = "saleha_desktop_active_session";
const ARTIFACTS_KEY = "saleha_desktop_artifacts";
const MODEL_KEY = "saleha_desktop_model";

const HELP_TEXT = [
  "**Commands**",
  "- `!<command>` runs a command on the Saleha engine, after you approve it. Allowed: echo, python, pytest, git, saleha, dir, ls, node, npm. It runs in the open folder.",
  "- `/verify` checks every division in the Python code of your message (or the last code artifact) with the Z3 solver.",
  "- `/model <name>` switches the model, `/model auto` lets Saleha pick.",
  "- `/clear` empties this chat.",
  "- `/help` shows this list.",
  "",
  "Anything else goes to Saleha's software engineer agent. Its code answers are checked by program before you see them.",
].join("\n");

function now(): string {
  return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function newSession(model: string): ChatSession {
  return {
    id: `sess-${Date.now()}`,
    title: "New chat",
    createdAt: new Date().toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }),
    lastMessage: "",
    messageCount: 0,
    model: model || "auto",
    messages: [],
  };
}

function loadJSON<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

function saveJSON(key: string, value: unknown) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* storage full: keep the session in memory */ }
}

/** The first fenced code block of an answer, with its language. */
function firstCodeBlock(text: string): { lang: string; code: string } | null {
  const m = /```([\w+#.-]*)\n([\s\S]*?)```/.exec(text);
  return m && m[2].trim() ? { lang: (m[1] || "text").toLowerCase(), code: m[2].trim() } : null;
}

const EXT: Record<string, string> = {
  python: "py", py: "py", javascript: "js", js: "js", typescript: "ts", ts: "ts", tsx: "tsx", html: "html",
  css: "css", json: "json", rust: "rs", go: "go", java: "java", bash: "sh", sh: "sh", sql: "sql", yaml: "yaml",
};

interface ChatViewProps {
  showFileTree: boolean;
  onToggleFileTree: () => void;
  showArtifacts: boolean;
  onToggleArtifacts: () => void;
  workspacePath: string;
  ttsEnabled: boolean;
  onOpenWorkspaceModal: () => void;
  /** Bumped by the header's "New Session" button. */
  newChatSignal: number;
  backendStatus?: BackendStatus | null;
  reasoningMode?: ReasoningMode;
  onChangeReasoningMode?: (mode: ReasoningMode) => void;
  onNavigate?: (tab: NavTab) => void;
  onTriggerAppshot?: () => void;
  summonHotkeyLabel?: string;
}

export function ChatView({
  showFileTree,
  onToggleFileTree,
  showArtifacts,
  onToggleArtifacts,
  workspacePath,
  ttsEnabled,
  onOpenWorkspaceModal,
  newChatSignal,
  backendStatus = null,
  reasoningMode = "deep_proof",
  onChangeReasoningMode,
  onNavigate,
  onTriggerAppshot,
  summonHotkeyLabel = "Alt+Shift+Space",
}: ChatViewProps) {
  const [selectedModel, setSelectedModelState] = useState<string>(() => localStorage.getItem(MODEL_KEY) || "");
  const [sessions, setSessions] = useState<ChatSession[]>(() => {
    // Keep every chat that has messages; empty ones collapse into one.
    const saved = loadJSON<ChatSession[]>(SESSIONS_KEY, []);
    const used = saved.filter((s) => (s.messages || []).length);
    const firstEmpty = saved.find((s) => !(s.messages || []).length);
    const list = firstEmpty ? [firstEmpty, ...used] : used;
    return list.length ? list : [newSession(selectedModel)];
  });
  const [activeSessionId, setActiveSessionId] = useState<string>(() => {
    const saved = localStorage.getItem(ACTIVE_KEY);
    return saved && sessions.some((s) => s.id === saved) ? saved : sessions[0].id;
  });
  const [leftTab, setLeftTab] = useState<"chats" | "files">("chats");

  const [artifacts, setArtifacts] = useState<Artifact[]>(() => loadJSON<Artifact[]>(ARTIFACTS_KEY, []));
  const [activeArtifactId, setActiveArtifactId] = useState<string | null>(() => artifacts[0]?.id || null);

  const [input, setInput] = useState("");
  const [isProcessing, setIsProcessing] = useState(false);
  const [localModels, setLocalModels] = useState<string[]>([]);
  const [attachedFiles, setAttachedFiles] = useState<string[]>([]);
  const [expandedTools, setExpandedTools] = useState<Record<string, boolean>>({});
  const [slashMenuOpen, setSlashMenuOpen] = useState(false);
  const [shellAlwaysAllowed, setShellAlwaysAllowed] = useState(false);

  const [voiceOpen, setVoiceOpen] = useState(false);
  const [approvalModal, setApprovalModal] = useState<{
    toolName: string;
    command: string;
    onApprove: () => void;
    onAlways: () => void;
  } | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const composerInputRef = useRef<HTMLTextAreaElement>(null);
  const [modesOpen, setModesOpen] = useState(false);
  // The in-flight agent call: the Stop button aborts it, the chat unblocks at
  // once. (The engine may still finish in the background; nothing is lost.)
  const abortRef = useRef<AbortController | null>(null);

  // Speed modes: presets over the model picker. Fast is the small local coder,
  // Auto lets Saleha pick per task, Thinking is the reasoning model.
  const FAST_MODEL = "qwen2.5-coder:3b";
  const THINK_MODEL = "qwen3.5:9b";
  // Market pick for code tool-calling on a single GPU (~96% well-formed calls).
  const CODER_MODEL = "qwen3-coder:30b";
  const jobRef = useRef<string>("");
  // A tool the running agent wants to call: shown inline until approved.
  const [jobApproval, setJobApproval] = useState<{ job: string; tool: string; args: any } | null>(null);
  // Goal mode: the agent keeps working (up to 12 steps) until done, like Kimi's /goal.
  const [goalMode, setGoalMode] = useState(false);
  // Computer Use: the agent may drive the desktop (click/type, each approved).
  const [computerMode, setComputerMode] = useState(false);
  // Plan mode: approve numbered steps before anything runs. Plan streams here live.
  const [planMode, setPlanMode] = useState(false);
  const [planText, setPlanText] = useState("");
  const activeSession = sessions.find((s) => s.id === activeSessionId) || sessions[0];
  const messages = activeSession?.messages || [];

  useEffect(() => {
    saveJSON(SESSIONS_KEY, sessions.slice(0, 100));
    window.dispatchEvent(new Event("saleha:sessions-updated"));
  }, [sessions]);
  useEffect(() => {
    const onOpen = (e: Event) => {
      const id = (e as CustomEvent<{ id?: string }>).detail?.id;
      if (id && sessions.some((s) => s.id === id)) {
        setActiveSessionId(id);
      }
    };
    window.addEventListener("saleha:open-session", onOpen);
    return () => window.removeEventListener("saleha:open-session", onOpen);
  }, [sessions]);
  useEffect(() => { localStorage.setItem(ACTIVE_KEY, activeSessionId); }, [activeSessionId]);
  useEffect(() => { saveJSON(ARTIFACTS_KEY, artifacts.slice(0, 30)); }, [artifacts]);
  useEffect(() => { messagesEndRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages.length, isProcessing, activeSessionId]);
  useEffect(() => {
    probeLocalOllama().then((o) => {
      const models = o.models.map((m) => m.name);
      setLocalModels(models);
      setSelectedModelState((current) => {
        if (!current || models.length === 0 || models.includes(current)) return current;
        localStorage.removeItem(MODEL_KEY);
        return "";
      });
    });
  }, []);

  // Compare with the last value seen, not "first run": React StrictMode runs
  // effects twice on mount, and a first-run flag made every app start add an
  // empty chat.
  const lastSignal = useRef(newChatSignal);
  useEffect(() => {
    if (newChatSignal === lastSignal.current) return;
    lastSignal.current = newChatSignal;
    handleNewSession();
  }, [newChatSignal]); // eslint-disable-line react-hooks/exhaustive-deps

  const setSelectedModel = (m: string) => {
    setSelectedModelState(m);
    localStorage.setItem(MODEL_KEY, m);
  };

  // ---- session state helpers ----------------------------------------------------
  const patchSession = (id: string, fn: (s: ChatSession) => ChatSession) =>
    setSessions((prev) => prev.map((s) => (s.id === id ? fn(s) : s)));

  const addMessage = (sessionId: string, msg: ChatMessage) =>
    patchSession(sessionId, (s) => ({
      ...s,
      messages: [...(s.messages || []), msg],
      messageCount: (s.messages || []).length + 1,
      title: s.title === "New chat" && msg.role === "user" ? msg.content.replace(/\s+/g, " ").slice(0, 48) : s.title,
      lastMessage: msg.content.replace(/\s+/g, " ").slice(0, 70),
    }));

  const patchMessage = (sessionId: string, msgId: string, patch: Partial<ChatMessage>) =>
    patchSession(sessionId, (s) => ({
      ...s,
      messages: (s.messages || []).map((m) => (m.id === msgId ? { ...m, ...patch } : m)),
      lastMessage: patch.content ? patch.content.replace(/\s+/g, " ").slice(0, 70) : s.lastMessage,
    }));

  const speak = (text: string) => {
    if (!ttsEnabled || typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const plain = text.replace(/```[\s\S]*?```/g, " (code block) ").replace(/[*#`]/g, "").slice(0, 1200);
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(new SpeechSynthesisUtterance(plain));
  };

  const toggleToolExpand = (toolId: string) => setExpandedTools((prev) => ({ ...prev, [toolId]: !prev[toolId] }));

  const handleInputChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    const val = e.target.value;
    setInput(val);
    setSlashMenuOpen(val.startsWith("/") && !val.includes(" ") && val.length < 12);
  };

  const applySlashCommand = (cmd: string) => {
    setInput(cmd + " ");
    setSlashMenuOpen(false);
  };

  const handleSelectFileFromExplorer = (path: string) => {
    if (!attachedFiles.includes(path)) setAttachedFiles([...attachedFiles, path]);
  };

  const handleNewSession = () => {
    // An empty chat is already a new chat: switch to it instead of adding another.
    const empty = sessions.find((s) => !(s.messages || []).length);
    if (empty) {
      setActiveSessionId(empty.id);
      setInput("");
      setAttachedFiles([]);
      return;
    }
    const s = newSession(selectedModel);
    setSessions((prev) => [s, ...prev]);
    setActiveSessionId(s.id);
    setInput("");
    setAttachedFiles([]);
  };

  const handleDeleteSession = (id: string) => {
    setSessions((prev) => {
      const rest = prev.filter((s) => s.id !== id);
      const next = rest.length ? rest : [newSession(selectedModel)];
      if (id === activeSessionId) setActiveSessionId(next[0].id);
      return next;
    });
  };

  const handleTogglePinSession = (id: string) => patchSession(id, (s) => ({ ...s, pinned: !s.pinned }));

  // ---- sending ----------------------------------------------------------------------
  const handleSendMessage = async () => {
    if (!input.trim() || isProcessing || !activeSession) return;
    const sessionId = activeSession.id;
    const userPrompt = input.trim();
    setInput("");
    setSlashMenuOpen(false);

    if (userPrompt === "/clear" || userPrompt === "/reset") {
      patchSession(sessionId, (s) => ({ ...s, messages: [], messageCount: 0, lastMessage: "" }));
      return;
    }

    const userMsg: ChatMessage = { id: `usr-${Date.now()}`, role: "user", content: userPrompt, timestamp: now() };
    addMessage(sessionId, userMsg);

    if (userPrompt === "/help") {
      addMessage(sessionId, { id: `sys-${Date.now()}`, role: "assistant", content: HELP_TEXT, timestamp: now() });
      return;
    }

    if (userPrompt.startsWith("/model")) {
      const name = userPrompt.slice(6).trim();
      const auto = !name || name === "auto";
      if (!auto && localModels.length && !localModels.includes(name)) {
        addMessage(sessionId, { id: `sys-${Date.now()}`, role: "assistant", isError: true, timestamp: now(),
          content: `No local model named \`${name}\`. Installed: ${localModels.map((m) => `\`${m}\``).join(", ")}` });
        return;
      }
      setSelectedModel(auto ? "" : name);
      addMessage(sessionId, { id: `sys-${Date.now()}`, role: "assistant", timestamp: now(),
        content: auto ? "Model set to **Auto**: Saleha picks a local model for each task." : `Model set to \`${name}\`.` });
      return;
    }

    if (userPrompt.startsWith("!") || userPrompt.startsWith("$ ")) {
      const cmd = userPrompt.replace(/^[!$]\s*/, "");
      if (!cmd) return;
      if (shellAlwaysAllowed) {
        await runShell(sessionId, cmd);
      } else {
        setIsProcessing(true);
        setApprovalModal({
          toolName: "terminal_exec",
          command: `${cmd}\n\nFolder: ${workspacePath || "the engine's own folder (no folder opened)"}`,
          onApprove: () => { setApprovalModal(null); runShell(sessionId, cmd); },
          onAlways: () => { setApprovalModal(null); setShellAlwaysAllowed(true); runShell(sessionId, cmd); },
        });
      }
      return;
    }

    if (userPrompt.startsWith("/verify")) {
      await runVerify(sessionId, userPrompt.slice(7).trim());
      return;
    }

    await runAgent(sessionId, userPrompt);
  };

  const runShell = async (sessionId: string, cmd: string) => {
    setIsProcessing(true);
    const start = Date.now();
    const call: ToolCallExecution = { id: `tc-shell-${start}`, toolName: "terminal_exec", parameters: { command: cmd, cwd: workspacePath || null }, status: "running", startTime: start };
    const msgId = `asst-${start}`;
    addMessage(sessionId, { id: msgId, role: "assistant", content: "", timestamp: now(), toolCalls: [call] });
    const res = await executeTerminalCommand(cmd, workspacePath || undefined);
    const done: ToolCallExecution = { ...call, status: res.success ? "success" : "error", durationMs: Date.now() - start, stdout: res.output, exitCode: res.exit_code ?? undefined };
    const exitNote = res.exit_code === undefined || res.exit_code === null ? "" : ` (exit code ${res.exit_code})`;
    patchMessage(sessionId, msgId, {
      toolCalls: [done],
      isError: !res.success,
      content: `\`\`\`text\n${res.output || "(no output)"}\n\`\`\`\n\n${res.success ? `Finished${exitNote}.` : `Did not succeed${exitNote}.`}`,
    });
    setIsProcessing(false);
  };

  const runVerify = async (sessionId: string, inline: string) => {
    const fromMessage = firstCodeBlock(inline)?.code || (inline.includes("def ") ? inline : "");
    const lastCode = artifacts.find((a) => a.language === "python")?.content || "";
    const code = fromMessage || lastCode;
    const msgId = `asst-${Date.now()}`;
    if (!code) {
      addMessage(sessionId, { id: msgId, role: "assistant", isError: true, timestamp: now(),
        content: "Nothing to verify: put Python code after `/verify` (in a ``` block), or ask the agent for code first." });
      return;
    }
    const funcName = /def\s+([A-Za-z_]\w*)\s*\(/.exec(code)?.[1] || "";
    setIsProcessing(true);
    const start = Date.now();
    const call: ToolCallExecution = { id: `tc-smt-${start}`, toolName: "formal_smt_verifier", parameters: { function_name: funcName || "(none found)" }, status: "running", startTime: start };
    addMessage(sessionId, { id: msgId, role: "assistant", content: "", timestamp: now(), toolCalls: [call] });
    try {
      const r = (await verifyFunctionSmt(funcName, code)).smt_division_check;
      const allSafe = r.z3_available && r.divisions_found > 0 && r.divisions_proven_safe === r.divisions_found;
      const lines = r.checks.map((c) => `- line ${c.line}, divisor \`${c.divisor}\`: **${c.status}**${c.detail ? ` — ${c.detail}` : ""}`);
      const head = !r.z3_available ? "Z3 is not installed on the engine, so nothing was proven."
        : r.divisions_found === 0 ? "No divisions found in this code, so there was nothing for Z3 to prove."
          : allSafe ? `Z3 proved all ${r.divisions_found} division(s) safe: the divisor can never be zero.`
            : `Z3 proved ${r.divisions_proven_safe} of ${r.divisions_found} division(s) safe${r.divisions_not_analyzed ? `; ${r.divisions_not_analyzed} could not be analysed` : ""}.`;
      patchMessage(sessionId, msgId, {
        toolCalls: [{ ...call, status: allSafe ? "success" : "error", durationMs: Date.now() - start, stdout: JSON.stringify(r, null, 2) }],
        content: [head, ...lines].join("\n"),
        verified: r.divisions_found ? allSafe : null,
        checks: r.checks.map((c) => ({ name: `division at line ${c.line}`, status: c.status === "proven_safe" ? "PASS" : c.status === "not_analyzed" ? "SKIP" : "FAIL", detail: c.detail })),
      });
    } catch (err: any) {
      patchMessage(sessionId, msgId, {
        toolCalls: [{ ...call, status: "error", durationMs: Date.now() - start, stdout: err.message }],
        content: `The check did not run: ${err.message}`,
        isError: true,
      });
    }
    setIsProcessing(false);
  };

  const runAgent = async (sessionId: string, userPrompt: string) => {
    setIsProcessing(true);
    const start = Date.now();
    const msgId = `asst-${start}`;
    const call: ToolCallExecution = { id: `tc-agent-${start}`, toolName: CHAT_AGENT_ID, parameters: { model: selectedModel || "auto" }, status: "running", startTime: start };
    addMessage(sessionId, { id: msgId, role: "assistant", content: "", timestamp: now(), toolCalls: [call] });

    // Attached files go into the prompt, read from disk now.
    let prompt = userPrompt;
    if (attachedFiles.length) {
      const parts: string[] = [];
      for (const path of attachedFiles) {
        try { parts.push(`File ${path}:\n\`\`\`\n${await readText(path, 12000)}\n\`\`\``); }
        catch (err: any) { parts.push(`File ${path}: could not be read (${err?.message || err})`); }
      }
      prompt = `${userPrompt}\n\n${parts.join("\n\n")}`;
      setAttachedFiles([]);
    }

    const history = messages.filter((m) => !m.isError && m.content.trim()).map((m) => ({ role: m.role, content: m.content }));
    const effort = selectedModel === THINK_MODEL ? "high" : selectedModel === FAST_MODEL ? "low" : "medium";
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    const finish = (patch: Partial<ChatMessage>, model?: string, speakText?: string) => {
      patchMessage(sessionId, msgId, patch);
      patchSession(sessionId, (s) => ({ ...s, model: model || s.model }));
      if (speakText) speak(speakText);
      if (abortRef.current === ctrl) abortRef.current = null;
      jobRef.current = "";
      setIsProcessing(false);
    };
    const makeArtifact = (text: string, verified: boolean | null) => {
      const block = firstCodeBlock(text);
      if (!block) return undefined;
      const ext = EXT[block.lang] || "txt";
      const title = block.lang === "html" ? "page.html" : `answer.${ext}`;
      const previous = artifacts.find((a) => a.title === title);
      const artifactId = `art-${start}`;
      const art: Artifact = {
        id: artifactId, title, type: block.lang === "html" ? "html" : "code", language: block.lang, content: block.code,
        timestamp: now(), formalVerified: verified === true, previousContent: previous?.content,
      };
      setArtifacts((prev) => [art, ...prev].slice(0, 30));
      setActiveArtifactId(artifactId);
      return artifactId;
    };

    // A live run: tokens appear as the model writes, tools ask before they
    // run, Stop cancels on the engine too. Old engines without the jobs API
    // fall back to the one-shot call below.
    let job = "";
    try {
      setPlanText("");
      const started = await startAgentJob({
        agent: CHAT_AGENT_ID, task: prompt, model: selectedModel || undefined, effort,
        require_approval: true, goal: goalMode, computer: computerMode, plan: planMode,
      });
      job = started.job;
    } catch (err: any) {
      const msg = String(err?.message || "");
      if (!msg.includes("404") && !msg.includes("Endpoint not found")) {
        const detail = `Could not start the run (${msg || "unknown error"}). Check the engine address bottom-left.`;
        finish({ content: detail, isError: true,
          toolCalls: [{ ...call, status: "error", durationMs: Date.now() - start, stdout: msg }] });
        return;
      }
    }
    if (!job) {
      let res;
      try {
        res = await sendAgentPrompt(prompt, { agent: CHAT_AGENT_ID, model: selectedModel || undefined, history, signal: ctrl.signal });
      } finally {
        if (abortRef.current === ctrl) abortRef.current = null;
      }
      const stopped = ctrl.signal.aborted;
      const durationMs = Date.now() - start;
      const artifactId = stopped ? undefined : makeArtifact(res.text, res.verified ?? null);
      finish({
        content: stopped ? "Stopped by you." : res.success ? res.text : res.error,
        isError: stopped ? false : !res.success,
        toolCalls: [{ ...call, status: stopped ? "error" : res.success ? "success" : "error", durationMs, stdout: stopped ? "Stopped by you." : res.success ? `Answered by ${res.model || "the engine"} in ${res.seconds ?? Math.round(durationMs / 100) / 10}s` : res.error }],
        artifactIds: artifactId ? [artifactId] : undefined,
        checks: res.checks,
        verified: res.verified,
        model: res.model,
        seconds: res.seconds ?? Math.round(durationMs / 100) / 10,
      }, res.model, res.success && !stopped ? res.text : undefined);
      return;
    }

    jobRef.current = job;
    let content = "", thinking = "";
    const steps: ToolCallExecution[] = [];
    const showSteps = () => patchMessage(sessionId, msgId, { toolCalls: [{ ...call }, ...steps] });
    let sawEvent = false;
    let last = -1;
    const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
    // Polling, not SSE: the Tauri webview drops long SSE reads, plain polls
    // always arrive. Same events, ~1s granularity, still live.
    try {
      for (;;) {
        if (ctrl.signal.aborted) throw new DOMException("aborted", "AbortError");
        const snap = await fetchAgentJob(job, last, ctrl.signal);
        for (const ev of snap.events || []) {
          last = typeof ev.i === "number" ? Math.max(last, ev.i) : last;
          sawEvent = true;
          if (ev.type === "token") {
          content += ev.text || "";
          patchMessage(sessionId, msgId, { content });
        } else if (ev.type === "thinking") {
          thinking += ev.text || "";
          patchMessage(sessionId, msgId, { thinking });
        } else if (ev.type === "step") {
          steps.push({ id: `tc-${ev.i ?? steps.length}`, toolName: ev.tool, parameters: ev.arguments,
            status: ev.ok ? "success" : "error", startTime: start,
            stdout: String(ev.output || "").slice(0, 500) });
          showSteps();
        } else if (ev.type === "plan_token") {
          setPlanText((p) => p + (ev.text || ""));
        } else if (ev.type === "plan") {
          setPlanText(ev.text || "");
        } else if (ev.type === "approval_request") {
          if (ev.tool === "plan" && ev.arguments?.plan) setPlanText(ev.arguments.plan);
          setJobApproval({ job, tool: ev.tool, args: ev.arguments });
        } else if (ev.type === "done") {
          const r = ev.result || {};
          const finalContent = r.content || content;
          const artifactId = makeArtifact(finalContent, r.verified ?? null);
          setJobApproval(null);
          finish({
            content: finalContent,
            thinking: r.thinking || thinking || undefined,
            toolCalls: [{ ...call, status: r.success ? "success" : "error", durationMs: Date.now() - start,
              stdout: `Answered by ${r.model_used || "the engine"} in ${r.seconds ?? Math.round((Date.now() - start) / 100) / 10}s` }, ...steps],
            artifactIds: artifactId ? [artifactId] : undefined,
            checks: r.checks,
            verified: r.verified,
            model: r.model_used,
            seconds: r.seconds ?? Math.round((Date.now() - start) / 100) / 10,
          }, r.model_used, r.success ? finalContent : undefined);
          return;
        } else if (ev.type === "error" || ev.type === "status") {
          const stoppedByCancel = ev.type === "status";
          setJobApproval(null);
          finish({
            content: stoppedByCancel ? "Stopped by you." : ev.message || "The run failed.",
            isError: !stoppedByCancel,
            toolCalls: [{ ...call, status: "error", durationMs: Date.now() - start,
              stdout: stoppedByCancel ? "Stopped by you." : ev.message || "error" }, ...steps],
            thinking: thinking || undefined,
          });
          return;
        }
        }
        if (snap.status !== "running" && snap.status !== "awaiting_approval") {
          // The run ended without a final event reaching us: say what is known.
          setJobApproval(null);
          finish({
            content: content || "The run ended before its answer arrived.",
            isError: !content,
            thinking: thinking || undefined,
            toolCalls: [{ ...call, status: content ? "success" : "error", durationMs: Date.now() - start,
              stdout: content ? "Run ended." : "Run ended with no answer." }, ...steps],
          });
          return;
        }
        await sleep(800);
      }
    } catch (err: any) {
      // Aborting the reader is the Stop button: cancel the run as well.
      const stopped = ctrl.signal.aborted;
      if (stopped && jobRef.current) cancelAgentJob(jobRef.current).catch(() => { /* already over */ });
      setJobApproval(null);
      const detail = stopped ? "Stopped by you."
        : !sawEvent ? `Could not follow the run (${String(err?.message || "network error")}). The run may still be going; Stop cancels it.`
        : content || String(err?.message || "The run failed.");
      finish({
        content: detail,
        isError: !stopped && !content,
        thinking: thinking || undefined,
        toolCalls: [{ ...call, status: stopped || content ? "success" : "error", durationMs: Date.now() - start,
          stdout: stopped ? "Stopped by you." : String(err?.message || "error") }, ...steps],
      });
    }
  };

  const stopLive = () => {
    abortRef.current?.abort();
    if (jobRef.current) cancelAgentJob(jobRef.current).catch(() => { /* already over */ });
  };

  const checkSummary = (m: ChatMessage): { text: string; tone: "ok" | "bad" | "dim" } | null => {
    const checks = m.checks || [];
    if (!checks.length) return null;
    const passed = checks.filter((c) => c.status.toUpperCase() === "PASS").length;
    const failed = checks.filter((c) => c.status.toUpperCase() === "FAIL").length;
    if (failed) return { text: `Checked by program: ${failed} failed, ${passed} passed`, tone: "bad" };
    if (m.verified) return { text: `Checked by program: ${passed} passed`, tone: "ok" };
    return { text: `${checks.length} check(s) could not run`, tone: "dim" };
  };

  const modelLabel = selectedModel || "auto";

  return (
    <div className="chat-split-workspace">
      <VoiceModal
        isOpen={voiceOpen}
        onClose={() => setVoiceOpen(false)}
        onTranscript={(text) => setInput((prev) => (prev ? `${prev} ${text}` : text))}
      />

      {approvalModal && (
        <ApprovalModal
          isOpen
          toolName={approvalModal.toolName}
          commandOrTarget={approvalModal.command}
          actionType="shell_exec"
          onApproveOnce={approvalModal.onApprove}
          onAlwaysAllowSession={approvalModal.onAlways}
          onReject={() => {
            setApprovalModal(null);
            setIsProcessing(false);
          }}
        />
      )}

      {showFileTree && (
        <div className="chat-left-subpanel">
          <div className="subpanel-tab-switcher">
            <button className={`subpanel-tab-btn ${leftTab === "chats" ? "active" : ""}`} onClick={() => setLeftTab("chats")}>
              <MessageSquare size={13} />
              <span>Chats</span>
            </button>
            <button className={`subpanel-tab-btn ${leftTab === "files" ? "active" : ""}`} onClick={() => setLeftTab("files")}>
              <FolderTree size={13} />
              <span>Files</span>
            </button>
          </div>

          {leftTab === "chats" ? (
            <SessionsDrawer
              sessions={sessions}
              activeSessionId={activeSession?.id || ""}
              onSelectSession={setActiveSessionId}
              onNewSession={handleNewSession}
              onDeleteSession={handleDeleteSession}
              onTogglePinSession={handleTogglePinSession}
            />
          ) : (
            <ProjectExplorer
              onSelectFile={handleSelectFileFromExplorer}
              onClose={onToggleFileTree}
              workspacePath={workspacePath}
              onOpenWorkspaceModal={onOpenWorkspaceModal}
            />
          )}
        </div>
      )}

      <div className="chat-center-pane">
        <div className="chat-messages-scroll">
          {messages.length === 0 && !isProcessing && (
            <div className="flagship-home">
              <div className="flagship-mark" aria-hidden="true">S</div>
              <h1 className="flagship-title">What are we proving today?</h1>
              <p className="flagship-sub">
                Local-first AI engineering studio. Every code patch is checked before you trust it.
              </p>

              <div className="flagship-telemetry" aria-label="Live system telemetry">
                <span className={`ft-pill ${backendStatus?.isHealthy ? "ok" : "warn"}`}>
                  <span className={`pulse-dot ${backendStatus?.isHealthy ? "online" : "offline"}`} />
                  {backendStatus?.isHealthy ? "Engine live" : "Connecting"}
                </span>
                <span className="ft-pill">
                  <Cpu size={12} />
                  {backendStatus?.ollamaRunning
                    ? `${backendStatus.ollamaModel || "Ollama"} · ${backendStatus.gpuAvailable ? "GPU" : "CPU"}`
                    : "Ollama offline"}
                </span>
                <span className="ft-pill ok">
                  <Lock size={12} />
                  0 cloud bytes
                </span>
                <span className="ft-pill mono">{summonHotkeyLabel}</span>
              </div>

              <div className="flagship-grid">
                <button
                  type="button"
                  className="flagship-card"
                  onClick={() => {
                    setPlanMode(true);
                    setInput("Find the failing root cause in this project, propose the smallest fix, and prove it with tests.");
                    composerInputRef.current?.focus();
                  }}
                >
                  <div className="fc-icon ok"><ShieldCheck size={16} /></div>
                  <div className="fc-body">
                    <strong>Fix &amp; prove a bug</strong>
                    <span>Plan first, minimal diff, verified receipt</span>
                  </div>
                </button>

                <button
                  type="button"
                  className="flagship-card"
                  onClick={() => onNavigate?.("verification")}
                >
                  <div className="fc-icon cyan"><Shield size={16} /></div>
                  <div className="fc-body">
                    <strong>Z3 formal check</strong>
                    <span>Prove division safety and AST invariants</span>
                  </div>
                </button>

                <button
                  type="button"
                  className="flagship-card"
                  onClick={() => onTriggerAppshot?.()}
                >
                  <div className="fc-icon amber"><Camera size={16} /></div>
                  <div className="fc-body">
                    <strong>Capture window (@screen)</strong>
                    <span>Local snapshot, zero bytes uploaded</span>
                  </div>
                </button>

                <button
                  type="button"
                  className="flagship-card"
                  onClick={() => onNavigate?.("swarm")}
                >
                  <div className="fc-icon purple"><BrainCircuit size={16} /></div>
                  <div className="fc-body">
                    <strong>Launch agent team</strong>
                    <span>{backendStatus?.agentProfilesCount ? `${backendStatus.agentProfilesCount} specialists ready` : "Multi-agent coordinator"}</span>
                  </div>
                </button>
              </div>
            </div>
          )}

          {messages.map((msg) => {
            const summary = msg.role === "assistant" ? checkSummary(msg) : null;
            const pending = msg.role === "assistant" && !msg.content && msg.toolCalls?.some((t) => t.status === "running");
            return (
              <div key={msg.id} className={`chat-message-row ${msg.role}`}>
                <div className="message-avatar">
                  {msg.role === "assistant" ? <Sparkles size={16} /> : <span>You</span>}
                </div>

                <div className="message-content-wrapper">
                  <div className="message-header">
                    <span className="sender-name">{msg.role === "assistant" ? "Saleha" : "You"}</span>
                    <span className="message-time">{msg.timestamp}</span>
                  </div>

                  {msg.toolCalls && msg.toolCalls.length > 0 && (
                    <div className="tool-executions-container">
                      {msg.toolCalls.map((tc) => {
                        const isExpanded = !!expandedTools[tc.id];
                        return (
                          <div key={tc.id} className={`tool-call-pill ${tc.status}`}>
                            <div className="tool-call-header" onClick={() => toggleToolExpand(tc.id)}>
                              <div className="tool-left-meta">
                                {isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                                <Terminal size={14} className="tool-icon" />
                                <span className="tool-name">{tc.toolName}</span>
                                {tc.durationMs !== undefined && <span className="tool-duration">{(tc.durationMs / 1000).toFixed(1)}s</span>}
                              </div>
                              <div className="tool-status-tag">
                                {tc.status === "running" && <span className="status-spin">Running…</span>}
                                {tc.status === "success" && <span className="status-success"><CheckCircle2 size={13} /> Done{tc.exitCode !== undefined ? ` · exit ${tc.exitCode}` : ""}</span>}
                                {tc.status === "error" && <span className="status-error"><AlertTriangle size={13} /> {tc.exitCode !== undefined ? `exit ${tc.exitCode}` : "Failed"}</span>}
                              </div>
                            </div>

                            {isExpanded && (
                              <div className="tool-details-drawer">
                                <div className="tool-params-section">
                                  <span className="section-label">Parameters</span>
                                  <pre className="tool-params-code">{JSON.stringify(tc.parameters, null, 2)}</pre>
                                </div>
                                {tc.stdout && (
                                  <div className="tool-output-section">
                                    <span className="section-label">Output</span>
                                    <pre className="tool-stdout-code">{tc.stdout}</pre>
                                  </div>
                                )}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {pending ? (
                    <div className="thinking-pill">
                      <span className="pulse-ring" />
                      <span>Working with model: {modelLabel}…</span>
                    </div>
                  ) : (
                    <div className={`message-body-text ${msg.isError ? "is-error" : ""}`}>
                      {msg.role === "assistant" && msg.thinking ? (
                        <details className="thinking-block">
                          <summary>Thinking</summary>
                          <pre className="thinking-pre">{msg.thinking}</pre>
                        </details>
                      ) : null}
                      {msg.role === "assistant" ? <Markdown text={msg.content} /> : <p style={{ whiteSpace: "pre-wrap" }}>{msg.content}</p>}
                    </div>
                  )}

                  {msg.artifactIds && msg.artifactIds.length > 0 && (
                    <div className="artifact-links-tray">
                      {msg.artifactIds.map((artId) => {
                        const art = artifacts.find((a) => a.id === artId);
                        if (!art) return null;
                        return (
                          <button
                            key={art.id}
                            className="artifact-link-chip"
                            onClick={() => {
                              setActiveArtifactId(art.id);
                              if (!showArtifacts) onToggleArtifacts();
                            }}
                          >
                            <FileCode size={13} />
                            <span>Open <strong>{art.title}</strong></span>
                            <Eye size={12} />
                          </button>
                        );
                      })}
                    </div>
                  )}

                  {summary && (
                    <div className="verification-badges-tray">
                      <span className={summary.tone === "ok" ? "badge-formal-sat" : summary.tone === "bad" ? "badge-check-failed" : "badge-check-dim"}>
                        {summary.tone === "ok" ? <ShieldCheck size={13} /> : <XCircle size={13} />} {summary.text}
                      </span>
                    </div>
                  )}

                  {msg.role === "assistant" && (msg.model || msg.seconds) && !pending && (
                    <div className="message-telemetry-footer">
                      {msg.model && <span>Model: {msg.model}</span>}
                      {msg.model && msg.seconds ? <span className="telemetry-separator">•</span> : null}
                      {msg.seconds ? <span>{msg.seconds}s</span> : null}
                    </div>
                  )}
                </div>
              </div>
            );
          })}

          <div ref={messagesEndRef} />
        </div>

        {slashMenuOpen && (
          <div className="slash-commands-popup">
            <div className="slash-header">Commands</div>
            {[
              ["/help", "What you can type here"],
              ["/verify", "Check divisions in Python code with Z3"],
              ["/model", "Switch model (or /model auto)"],
              ["/clear", "Empty this chat"],
            ].filter(([c]) => c.startsWith(input.trim())).map(([cmd, desc]) => (
              <div key={cmd} className="slash-item" onClick={() => applySlashCommand(cmd)}>
                <span className="slash-cmd">{cmd}</span>
                <span className="slash-desc">{desc}</span>
              </div>
            ))}
          </div>
        )}

        {jobApproval && (
          <div className="approval-inline-card">
            <div className="approval-inline-text">
              {jobApproval.tool === "plan" ? (
                <><strong>Plan — approve to run it</strong>
                <pre className="approval-inline-args" style={{ whiteSpace: "pre-wrap" }}>{planText || JSON.stringify(jobApproval.args)}</pre></>
              ) : (
                <><strong>{jobApproval.tool}</strong> wants to run
                <code className="approval-inline-args">{JSON.stringify(jobApproval.args)}</code></>
              )}
            </div>
            <div className="approval-inline-btns">
              <button className="action-btn-secondary" onClick={() => { approveAgentJob(jobApproval.job, false).catch(() => {}); setJobApproval(null); }}>
                Deny
              </button>
              <button className="action-btn-secondary" onClick={() => { approveAgentJob(jobApproval.job, true, true).catch(() => {}); setJobApproval(null); }}>
                Always
              </button>
              <button className="action-btn-primary" onClick={() => { approveAgentJob(jobApproval.job, true).catch(() => {}); setJobApproval(null); }}>
                Approve
              </button>
            </div>
          </div>
        )}

        <div className="hermes-composer-container">
          {attachedFiles.length > 0 && (
            <div className="composer-attached-tray">
              {attachedFiles.map((path) => (
                <span key={path} className="attached-file-chip" title={path}>
                  <FileCode size={12} />
                  <span>{path.split(/[/\\]/).pop()}</span>
                  <button onClick={() => setAttachedFiles(attachedFiles.filter((f) => f !== path))}>×</button>
                </span>
              ))}
            </div>
          )}

          <div className="composer-input-wrapper flagship-composer">
            <textarea
              ref={composerInputRef}
              className="composer-textarea flagship-textarea"
              placeholder="Ask Saleha anything, !command, or /verify..."
              rows={2}
              value={input}
              onChange={handleInputChange}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSendMessage();
                }
              }}
            />

            {modesOpen && (
              <div className="composer-modes-drawer">
                <button
                  type="button"
                  className={`composer-drawer-chip ${goalMode ? "active ok" : ""}`}
                  onClick={() => setGoalMode((g) => !g)}
                >
                  <Target size={12} />
                  <span>Goal (12 steps)</span>
                </button>
                <button
                  type="button"
                  className={`composer-drawer-chip ${planMode ? "active purple" : ""}`}
                  onClick={() => setPlanMode((g) => !g)}
                >
                  <ClipboardList size={12} />
                  <span>Plan before run</span>
                </button>
                <button
                  type="button"
                  className={`composer-drawer-chip ${computerMode ? "active amber" : ""}`}
                  onClick={() => setComputerMode((g) => !g)}
                >
                  <Monitor size={12} />
                  <span>Computer Use</span>
                </button>
                {([
                  ["fast", "Fast 3B", FAST_MODEL],
                  ["auto", "Auto", ""],
                  ["coder", "Coder 30B", CODER_MODEL],
                  ["think", "Thinking", THINK_MODEL],
                ] as const).map(([key, label, model]) => {
                  const available = !model || !localModels.length || localModels.includes(model);
                  if (!available) return null;
                  const active = (selectedModel || "") === model;
                  return (
                    <button
                      key={key}
                      type="button"
                      className={`composer-drawer-chip ${active ? "active cyan" : ""}`}
                      onClick={() => setSelectedModel(model)}
                    >
                      <span>{label}</span>
                    </button>
                  );
                })}
              </div>
            )}

            <div className="composer-toolbar-row flagship-toolbar">
              <div className="composer-toolbar-left">
                <div className="composer-control-pill calm-select-pill" title="Active local model">
                  <Cpu size={12} />
                  <select className="composer-select" value={selectedModel} onChange={(e) => setSelectedModel(e.target.value)}>
                    <option value="">Auto model</option>
                    {localModels.map((m) => <option key={m} value={m}>{m}</option>)}
                    {selectedModel && !localModels.includes(selectedModel) && <option value={selectedModel}>{selectedModel}</option>}
                  </select>
                </div>

                <button
                  type="button"
                  className={`composer-icon-btn ${modesOpen || goalMode || planMode || computerMode ? "active" : ""}`}
                  onClick={() => setModesOpen((o) => !o)}
                  title="Agent modes: Goal, Plan, Computer Use, Speed presets"
                >
                  <ClipboardList size={14} />
                </button>

                <button
                  type="button"
                  className="composer-icon-btn"
                  title="Capture local window context (@screen / Alt+Shift+G)"
                  onClick={() => onTriggerAppshot?.()}
                >
                  <Camera size={14} />
                </button>

                <button
                  type="button"
                  className="composer-icon-btn"
                  title={workspacePath ? "Attach a file from the open folder" : "Open a folder first to attach files"}
                  onClick={() => {
                    if (!workspacePath) { onOpenWorkspaceModal(); return; }
                    setLeftTab("files");
                    if (!showFileTree) onToggleFileTree();
                  }}
                >
                  <Paperclip size={14} />
                </button>

                <button
                  type="button"
                  className="composer-icon-btn"
                  title="Dictate with your microphone"
                  onClick={() => setVoiceOpen(true)}
                >
                  <Mic size={14} />
                </button>
              </div>

              <div className="composer-toolbar-right">
                <button
                  type="button"
                  className={`flagship-proof-cycle mode-${reasoningMode}`}
                  onClick={() => {
                    const next: ReasoningMode =
                      reasoningMode === "instant" ? "balanced" : reasoningMode === "balanced" ? "deep_proof" : "instant";
                    onChangeReasoningMode?.(next);
                  }}
                  title="Click to cycle reasoning mode (Instant / Balanced / Deep Proof)"
                >
                  {reasoningMode === "instant" && <Zap size={12} />}
                  {reasoningMode === "balanced" && <Scale size={12} />}
                  {reasoningMode === "deep_proof" && <Shield size={12} />}
                  <span>
                    {reasoningMode === "instant" ? "Instant" : reasoningMode === "balanced" ? "Balanced" : "Deep Proof"}
                  </span>
                </button>

                {isProcessing ? (
                  <button
                    type="button"
                    className="flagship-send-btn stop"
                    onClick={stopLive}
                    title="Stop this answer"
                  >
                    <Square size={13} />
                  </button>
                ) : (
                  <button
                    type="button"
                    className={`flagship-send-btn ${input.trim() ? "ready" : ""}`}
                    onClick={handleSendMessage}
                    disabled={!input.trim() || isProcessing}
                    title="Send (Enter)"
                  >
                    <ArrowUp size={15} />
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>

        {(messages.length > 0 || isProcessing) && <FlightRecorder />}
      </div>

      {showArtifacts && (
        <ArtifactsCanvas
          artifacts={artifacts}
          activeArtifactId={activeArtifactId}
          onSelectArtifact={setActiveArtifactId}
          onClose={onToggleArtifacts}
        />
      )}
    </div>
  );
}
