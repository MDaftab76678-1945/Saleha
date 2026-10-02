import React from "react";
import { 
  MessageSquareCode, 
  FolderTree, 
  ShieldCheck, 
  Network, 
  Kanban, 
  Clock, 
  Cpu, 
  Settings,
  Server,
  CircleDot,
  BrainCircuit, 
  Users2, 
  Wrench, 
  Radio,
  Sparkles,
  Activity
} from "lucide-react";
import { NavTab, BackendStatus } from "../types";
import { getApiBaseUrl } from "../services/api";

interface SidebarProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  status: BackendStatus | null;
}

export function Sidebar({ activeTab, onSelectTab, status }: SidebarProps) {
  const navGroups: {
    group: string;
    items: { id: NavTab; label: string; icon: React.ReactNode; isAdvantage?: boolean; badge?: string }[];
  }[] = [
    {
      group: "OPERATIONS",
      items: [
        { id: "chat", label: "Agent Workspace", icon: <MessageSquareCode size={16} /> },
        { id: "swarm", label: "Agent Team", icon: <BrainCircuit size={16} /> },
        { id: "kanban", label: "Task Board", icon: <Kanban size={16} /> },
      ]
    },
    {
      group: "INTELLIGENCE & MCP",
      items: [
        { id: "personas", label: "Personas", icon: <Users2 size={16} /> },
        { id: "capabilities", label: "Agents & Tools", icon: <FolderTree size={16} /> },
        { id: "mcp", label: "MCP Servers", icon: <Server size={16} /> },
        { id: "toolbox", label: "Toolbox & Sandbox", icon: <Wrench size={16} />, badge: status?.isHealthy ? `${status.toolsCount}` : undefined },
        { id: "gateways", label: "Gateways", icon: <Radio size={16} /> },
      ]
    },
    {
      group: "FORMAL & SYSTEM",
      items: [
        { id: "verification", label: "Verification", icon: <ShieldCheck size={16} />, isAdvantage: true },
        { id: "memory_graph", label: "Memory", icon: <Network size={16} />, badge: status?.isHealthy ? `${status.memoryEntriesCount}` : undefined },
        { id: "scheduler", label: "Scheduled Tasks", icon: <Clock size={16} /> },
        { id: "models", label: "Models", icon: <Cpu size={16} />, badge: status?.ollamaRunning ? "Live" : undefined },
        { id: "settings", label: "Settings", icon: <Settings size={16} /> },
      ]
    }
  ];

  return (
    <aside className="desktop-sidebar">
      {/* Brand Header */}
      <div className="sidebar-brand-container">
        <div className="brand-logo-badge">
          <span>S</span>
        </div>
        <div className="brand-text">
          <div className="brand-title">
            SALEHA <span className="brand-tag">DESKTOP</span>
          </div>
          <div className="brand-sub">Sovereign AI Operating System</div>
        </div>
      </div>

      {/* Grouped Navigation Links */}
      <nav className="sidebar-nav">
        {navGroups.map((grp, gIdx) => (
          <div key={gIdx} className="nav-group-section">
            <div className="nav-group-title">{grp.group}</div>
            <div className="nav-group-items">
              {grp.items.map((item) => {
                const isActive = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => onSelectTab(item.id)}
                    className={`sidebar-nav-btn ${isActive ? "active" : ""} ${item.isAdvantage ? "saleha-advantage" : ""}`}
                  >
                    <div className="nav-btn-icon">{item.icon}</div>
                    <span className="nav-btn-label">{item.label}</span>
                    {item.isAdvantage && <span className="advantage-pill">Z3</span>}
                    {item.badge && !item.isAdvantage && <span className="nav-count-badge">{item.badge}</span>}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      {/* Elegant Compact Footer Status */}
      <div className="sidebar-footer">
        <div className="connection-status-card" title={status?.isHealthy ? `Saleha engine at ${getApiBaseUrl()}` : `No answer from ${getApiBaseUrl()}`}>
          <div className="conn-status-left">
            <span className={`pulse-dot ${status?.isHealthy ? "online" : "offline"}`} />
            <span className="conn-status-text">
              {status === null ? "Connecting…" : status.isHealthy ? getApiBaseUrl().replace(/^https?:\/\//, "") : "Engine offline"}
            </span>
          </div>
          <div className="conn-status-right">
            {status?.ollamaRunning ? (
              <span className="ollama-live-pill">
                Ollama {status.ollamaLatencyMs ? `${status.ollamaLatencyMs}ms` : "Live"}
              </span>
            ) : (
              <span className="ollama-offline-pill">Ollama Off</span>
            )}
          </div>
        </div>

        <div className="footer-meta">
          <span>{status?.version ? `Saleha v${status.version}` : "Saleha"}</span>
          <span>{status?.isHealthy ? `${status.agentProfilesCount} agents` : ""}</span>
        </div>
      </div>
    </aside>
  );
}
