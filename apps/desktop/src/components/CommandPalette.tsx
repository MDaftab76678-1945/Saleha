import React, { useState, useEffect } from "react";
import { 
  Command, 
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
  Play
} from "lucide-react";
import { NavTab } from "../types";

interface CommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
  onNavigate: (tab: NavTab) => void;
  onNewChat: () => void;
  onToggleArtifacts: () => void;
}

export function CommandPalette({
  isOpen,
  onClose,
  onNavigate,
  onNewChat,
  onToggleArtifacts,
}: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);

  const actions = [
    { id: "new_chat", label: "New chat (Ctrl+N)", icon: <MessageSquare size={16} />, run: onNewChat },
    { id: "swarm", label: "Agent team: run one goal through several agents", icon: <BrainCircuit size={16} />, run: () => onNavigate("swarm") },
    { id: "kanban", label: "Task board", icon: <Layers size={16} />, run: () => onNavigate("kanban") },
    { id: "personas", label: "Personas (souls)", icon: <BrainCircuit size={16} />, run: () => onNavigate("personas") },
    { id: "mcp", label: "MCP servers: install, start, try tools", icon: <FolderTree size={16} />, run: () => onNavigate("mcp") },
    { id: "capabilities", label: "Agents & tools", icon: <FolderTree size={16} />, run: () => onNavigate("capabilities") },
    { id: "toolbox", label: "Toolbox & Python sandbox", icon: <ShieldCheck size={16} />, run: () => onNavigate("toolbox") },
    { id: "gateways", label: "Gateways (local HTTP API)", icon: <Radio size={16} />, run: () => onNavigate("gateways") },
    { id: "verify", label: "Verification: syntax, Z3 division check, callers", icon: <ShieldCheck size={16} />, run: () => onNavigate("verification") },
    { id: "artifacts", label: "Show or hide the artifacts panel (Alt+A)", icon: <Layers size={16} />, run: onToggleArtifacts },
    { id: "memory", label: "Memory: saved solutions", icon: <BrainCircuit size={16} />, run: () => onNavigate("memory_graph") },
    { id: "cron", label: "Scheduled tasks", icon: <Clock size={16} />, run: () => onNavigate("scheduler") },
    { id: "models", label: "Models", icon: <Cpu size={16} />, run: () => onNavigate("models") },
    { id: "settings", label: "Settings", icon: <Moon size={16} />, run: () => onNavigate("settings") },
  ];

  const filtered = actions.filter(a => a.label.toLowerCase().includes(query.toLowerCase()));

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
        setSelectedIndex(prev => (prev + 1) % (filtered.length || 1));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setSelectedIndex(prev => (prev - 1 + filtered.length) % (filtered.length || 1));
      } else if (e.key === "Enter" && filtered[selectedIndex]) {
        e.preventDefault();
        filtered[selectedIndex].run();
        onClose();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, filtered, selectedIndex]);

  if (!isOpen) return null;

  return (
    <div className="palette-backdrop-overlay" onClick={onClose}>
      <div className="palette-modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="palette-search-row">
          <Search size={18} className="text-dim" />
          <input
            type="text"
            className="palette-search-input"
            placeholder="Type a command or search..."
            autoFocus
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelectedIndex(0);
            }}
          />
          <button className="palette-close-btn" onClick={onClose}>
            <X size={16} />
          </button>
        </div>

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
                    onClose();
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
          <span>Esc Close</span>
        </div>
      </div>
    </div>
  );
}
