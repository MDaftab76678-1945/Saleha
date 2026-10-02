import React, { useState, useRef, useEffect } from "react";
import { Terminal as TerminalIcon, X, Play, Trash2, ChevronRight } from "lucide-react";
import { executeTerminalCommand } from "../services/api";

interface TerminalDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  workspacePath: string;
}

const ALLOWED = "echo, python, pytest, git, saleha, dir, ls, node, npm";

type Line = { id: string; type: "input" | "output" | "error" | "info"; text: string; time: string };

/**
 * Commands run on the Saleha engine (POST /api/terminal/exec), in the open
 * folder. The engine allows a fixed list of programs and no chaining (; && |).
 */
export function TerminalDrawer({ isOpen, onClose, workspacePath }: TerminalDrawerProps) {
  const [inputCmd, setInputCmd] = useState("");
  const [historyIndex, setHistoryIndex] = useState(-1);
  const [cmdHistory, setCmdHistory] = useState<string[]>([]);
  const [running, setRunning] = useState(false);
  const [outputLines, setOutputLines] = useState<Line[]>([]);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [outputLines]);

  if (!isOpen) return null;

  const push = (type: Line["type"], text: string) =>
    setOutputLines((prev) => [...prev, { id: `${Date.now()}-${Math.random()}`, type, text, time: new Date().toLocaleTimeString() }]);

  const handleRunCommand = async (cmdToRun?: string) => {
    const trimmed = (cmdToRun !== undefined ? cmdToRun : inputCmd).trim();
    if (!trimmed || running) return;

    setCmdHistory((prev) => [trimmed, ...prev]);
    setHistoryIndex(-1);
    setInputCmd("");

    if (trimmed === "clear" || trimmed === "cls") {
      setOutputLines([]);
      return;
    }
    push("input", `$ ${trimmed}`);
    if (trimmed === "help") {
      push("info", `Allowed programs: ${ALLOWED}.\nNo chaining or redirection (; && || | > <).\nCommands run in: ${workspacePath || "the engine's own folder (open a folder to change this)"}.\n"clear" empties this view.`);
      return;
    }

    setRunning(true);
    const res = await executeTerminalCommand(trimmed, workspacePath || undefined);
    const exit = res.exit_code === undefined || res.exit_code === null ? "" : `\n[exit code ${res.exit_code}]`;
    push(res.success ? "output" : "error", `${res.output || "(no output)"}${exit}`);
    setRunning(false);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      handleRunCommand();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (cmdHistory.length > 0 && historyIndex < cmdHistory.length - 1) {
        const nextIdx = historyIndex + 1;
        setHistoryIndex(nextIdx);
        setInputCmd(cmdHistory[nextIdx]);
      }
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      if (historyIndex > 0) {
        const nextIdx = historyIndex - 1;
        setHistoryIndex(nextIdx);
        setInputCmd(cmdHistory[nextIdx]);
      } else if (historyIndex === 0) {
        setHistoryIndex(-1);
        setInputCmd("");
      }
    }
  };

  return (
    <div className="terminal-drawer-container">
      <div className="terminal-drawer-header">
        <div className="terminal-tabs-cluster">
          <span className="terminal-tab-btn active">
            <TerminalIcon size={13} />
            <span>Terminal</span>
          </span>
          <span className="terminal-cwd-label" title={workspacePath}>{workspacePath || "no folder open"}</span>
        </div>

        <div className="terminal-presets-cluster">
          {["git status", "git log --oneline -5", "pytest -q"].map((c) => (
            <button key={c} className="terminal-preset-chip" onClick={() => handleRunCommand(c)} disabled={running}>{c}</button>
          ))}
          <button className="terminal-preset-chip" onClick={() => setOutputLines([])}>
            <Trash2 size={11} /> Clear
          </button>
        </div>

        <div className="terminal-controls">
          <button className="terminal-ctrl-btn" onClick={onClose} title="Close terminal (Alt+T)">
            <X size={14} />
          </button>
        </div>
      </div>

      <div className="terminal-screen-body">
        {outputLines.length === 0 && (
          <div className="term-line info">
            <pre className="term-line-content">Runs on the Saleha engine. Allowed: {ALLOWED}. Type help for details.</pre>
          </div>
        )}
        {outputLines.map((line) => (
          <div key={line.id} className={`term-line ${line.type}`}>
            <span className="term-line-time">[{line.time}]</span>
            <pre className="term-line-content">{line.text}</pre>
          </div>
        ))}
        {running && <div className="term-line info"><pre className="term-line-content">Running…</pre></div>}
        <div ref={endRef} />
      </div>

      <div className="terminal-interactive-input-row">
        <span className="term-prompt-symbol">
          <ChevronRight size={14} className="text-cyan" />
        </span>
        <input
          type="text"
          className="term-cli-input"
          placeholder="git status, pytest -q, python script.py …"
          value={inputCmd}
          onChange={(e) => setInputCmd(e.target.value)}
          onKeyDown={handleKeyDown}
          autoFocus={isOpen}
        />
        <button className="term-run-btn" onClick={() => handleRunCommand()} disabled={!inputCmd.trim() || running}>
          <Play size={12} />
          <span>Run</span>
        </button>
      </div>
    </div>
  );
}
