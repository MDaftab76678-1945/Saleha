import React, { useState, useEffect, useCallback } from "react";
import { invoke } from "@tauri-apps/api/core";
import {
  Search,
  MessageSquare,
  Cpu,
  ShieldCheck,
  FolderTree,
  Layers,
  BrainCircuit,
  Radio,
  Clock,
  Moon,
  X,
  Camera,
  Zap,
  Scale,
  Shield,
} from "lucide-react";
import { NavTab } from "../types";
import { isTauri } from "../services/files";

export type ReasoningMode = "instant" | "balanced" | "deep_proof";

export interface ScreenContextSnapshot {
  window_title: string;
  timestamp_ms: number;
  image_data_url: string;
  os: string;
}

interface CommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
  onNavigate: (tab: NavTab) => void;
  onNewChat: () => void;
  onToggleArtifacts: () => void;
  onToggleFileTree?: () => void;
  reasoningMode: ReasoningMode;
  onChangeReasoningMode: (mode: ReasoningMode) => void;
  appshotTrigger?: number;
  summonHotkeyLabel?: string;
}

export function CommandPalette({
  isOpen,
  onClose,
  onNavigate,
  onNewChat,
  onToggleArtifacts,
  onToggleFileTree,
  reasoningMode,
  onChangeReasoningMode,
  appshotTrigger = 0,
  summonHotkeyLabel = "Alt+Shift+Space",
}: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [appshot, setAppshot] = useState<ScreenContextSnapshot | null>(null);
  const [appshotError, setAppshotError] = useState<string>("");
  const [capturing, setCapturing] = useState(false);

  const captureScreen = useCallback(async () => {
    setAppshotError("");
    if (!isTauri()) {
      setAppshotError("Screen snapshot runs natively inside the Saleha desktop app (Tauri).");
      return;
    }
    setCapturing(true);
    try {
      const snap = await invoke<ScreenContextSnapshot>("capture_screen_context");
      setAppshot(snap);
    } catch (err) {
      setAppshotError(String(err || "Screen capture failed."));
    } finally {
      setCapturing(false);
    }
  }, []);

  useEffect(() => {
    if (appshotTrigger > 0) {
      captureScreen();
    }
  }, [appshotTrigger, captureScreen]);

  const actions = [
    { id: "appshot", label: "@screen — Capture local window snapshot (never leaves PC)", icon: <Camera size={16} />, run: () => { void captureScreen(); }, keepOpen: true },
    { id: "new_chat", label: "New chat (Ctrl+N)", icon: <MessageSquare size={16} />, run: onNewChat },
    { id: "swarm", label: "$swarm — Agent team: run one goal through several agents", icon: <BrainCircuit size={16} />, run: () => onNavigate("swarm") },
    { id: "verify", label: "$verify — Z3 formal check, AST audit, callers", icon: <ShieldCheck size={16} />, run: () => onNavigate("verification") },
    { id: "files", label: "@files — Show or hide the file explorer (Alt+B)", icon: <FolderTree size={16} />, run: () => onToggleFileTree?.() },
    { id: "kanban", label: "Task board", icon: <Layers size={16} />, run: () => onNavigate("kanban") },
    { id: "personas", label: "Personas (souls)", icon: <BrainCircuit size={16} />, run: () => onNavigate("personas") },
    { id: "mcp", label: "MCP servers: install, start, try tools", icon: <FolderTree size={16} />, run: () => onNavigate("mcp") },
    { id: "capabilities", label: "Agents & tools", icon: <FolderTree size={16} />, run: () => onNavigate("capabilities") },
    { id: "toolbox", label: "Toolbox & Python sandbox", icon: <ShieldCheck size={16} />, run: () => onNavigate("toolbox") },
    { id: "gateways", label: "Gateways (local HTTP API)", icon: <Radio size={16} />, run: () => onNavigate("gateways") },
    { id: "artifacts", label: "Show or hide the artifacts panel (Alt+A)", icon: <Layers size={16} />, run: onToggleArtifacts },
    { id: "memory", label: "Memory: saved solutions", icon: <BrainCircuit size={16} />, run: () => onNavigate("memory_graph") },
    { id: "cron", label: "Scheduled tasks", icon: <Clock size={16} />, run: () => onNavigate("scheduler") },
    { id: "models", label: "$models — Switch local Ollama models", icon: <Cpu size={16} />, run: () => onNavigate("models") },
    { id: "settings", label: "Settings", icon: <Moon size={16} />, run: () => onNavigate("settings") },
  ];

  const filtered = actions.filter((a) => a.label.toLowerCase().includes(query.toLowerCase()));

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (isOpen) onClose();
      }
      if (!isOpen) return;

      if (e.key === "Escape") {
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setSelectedIndex((prev) => (prev + 1) % (filtered.length || 1));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setSelectedIndex((prev) => (prev - 1 + filtered.length) % (filtered.length || 1));
      } else if (e.key === "Enter" && filtered[selectedIndex]) {
        e.preventDefault();
        const chosen = filtered[selectedIndex];
        chosen.run();
        if (!chosen.keepOpen) onClose();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, filtered, selectedIndex, onClose]);

  if (!isOpen) return null;

  const modes: { id: ReasoningMode; label: string; hint: string; icon: React.ReactNode }[] = [
    { id: "instant", label: "Instant", hint: "Fastest local reply", icon: <Zap size={12} /> },
    { id: "balanced", label: "Balanced", hint: "Plan + code + check", icon: <Scale size={12} /> },
    { id: "deep_proof", label: "Deep Proof", hint: "AST + Z3 + test gate", icon: <Shield size={12} /> },
  ];

  return (
    <div className="palette-backdrop-overlay" onClick={onClose}>
      <div className="palette-modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="palette-search-row">
          <Search size={18} className="text-dim" />
          <input
            type="text"
            className="palette-search-input"
            placeholder="Ask, jump, or type @screen / @files / $verify / $swarm..."
            autoFocus
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelectedIndex(0);
            }}
          />
          <button
            className="palette-appshot-btn"
            onClick={() => void captureScreen()}
            disabled={capturing}
            title="Capture local screen context (Alt+Shift+G)"
          >
            <Camera size={14} />
            <span>{capturing ? "..." : "@screen"}</span>
          </button>
          <button className="palette-close-btn" onClick={onClose}>
            <X size={16} />
          </button>
        </div>

        <div className="palette-reasoning-bar">
          <span className="palette-reasoning-title">Reasoning</span>
          <div className="palette-mode-group">
            {modes.map((m) => (
              <button
                key={m.id}
                type="button"
                className={`palette-mode-pill ${reasoningMode === m.id ? "active" : ""}`}
                onClick={() => onChangeReasoningMode(m.id)}
                title={m.hint}
              >
                {m.icon}
                <span>{m.label}</span>
              </button>
            ))}
          </div>
          <div className="palette-chip-group">
            {["@screen", "@files", "$verify", "$swarm"].map((chip) => (
              <button
                key={chip}
                type="button"
                className="palette-context-chip"
                onClick={() => {
                  if (chip === "@screen") {
                    void captureScreen();
                  } else {
                    setQuery(chip);
                    setSelectedIndex(0);
                  }
                }}
              >
                {chip}
              </button>
            ))}
          </div>
        </div>

        {appshotError && (
          <div className="palette-appshot-error">{appshotError}</div>
        )}

        {appshot && (
          <div className="palette-appshot-preview">
            <img src={appshot.image_data_url} alt="Local screen context" />
            <div className="palette-appshot-meta">
              <strong>{appshot.window_title || "Active Desktop"}</strong>
              <span>Local snapshot · {new Date(appshot.timestamp_ms).toLocaleTimeString()} · 0 bytes uploaded</span>
            </div>
            <button type="button" className="palette-close-btn" onClick={() => setAppshot(null)} title="Dismiss snapshot">
              <X size={14} />
            </button>
          </div>
        )}

        <div className="palette-actions-scroll">
          {filtered.length > 0 ? (
            filtered.map((action, idx) => {
              const isSelected = idx === selectedIndex;
              return (
                <div
                  key={action.id}
                  className={`palette-action-item ${isSelected ? "selected" : ""}`}
                  onClick={() => {
                    action.run();
                    if (!action.keepOpen) onClose();
                  }}
                  onMouseEnter={() => setSelectedIndex(idx)}
                >
                  <div className="action-item-icon">{action.icon}</div>
                  <span className="action-item-label">{action.label}</span>
                  {isSelected && <span className="action-return-key">↵</span>}
                </div>
              );
            })
          ) : (
            <div className="palette-empty-notice">No matching commands found</div>
          )}
        </div>

        <div className="palette-footer-shortcuts">
          <span>↑↓ Navigate</span>
          <span>↵ Select</span>
          <span>{summonHotkeyLabel} Summon</span>
          <span>Alt+Shift+G Appshot</span>
          <span>Esc Close</span>
        </div>
      </div>
    </div>
  );
}
