import React, { useState, useEffect } from "react";
import {
  MessageSquare,
  FolderOpen,
  FolderGit2,
  Workflow,
  Blocks,
  FolderTree,
  ShieldCheck,
  Network,
  Kanban,
  Clock,
  Cpu,
  Settings,
  BrainCircuit,
  Users2,
  Wrench,
  Radio,
  ChevronDown,
  ChevronRight,
  Plus,
} from "lucide-react";
import { NavTab, BackendStatus, ChatSession } from "../types";
import { getApiBaseUrl } from "../services/api";
import { loadRecentWorkspaces } from "./WorkspaceModal";

interface SidebarProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  status: BackendStatus | null;
  workspacePath?: string;
  onSelectWorkspace?: (path: string) => void;
  onOpenWorkspaceModal?: () => void;
}

type NavItem = { id: NavTab; label: string; icon: React.ReactNode; badge?: string };

function loadRecentChats(): { id: string; title: string }[] {
  try {
    const raw = localStorage.getItem("saleha_desktop_sessions");
    const list = raw ? (JSON.parse(raw) as ChatSession[]) : [];
    return list
      .filter((s) => s && s.id && ((s.messages && s.messages.length > 0) || (s.title && s.title !== "New chat")))
      .slice(0, 6)
      .map((s) => ({ id: s.id, title: s.title || "Untitled chat" }));
  } catch {
    return [];
  }
}

export function Sidebar({
  activeTab,
  onSelectTab,
  status,
  workspacePath = "",
  onSelectWorkspace,
  onOpenWorkspaceModal,
}: SidebarProps) {
  const primaryItems: NavItem[] = [
    { id: "chat", label: "Chat", icon: <MessageSquare size={16} /> },
    { id: "library", label: "Library", icon: <FolderOpen size={16} /> },
    { id: "labs", label: "Workflows & Labs", icon: <Workflow size={16} /> },
    { id: "mcp", label: "Plugins", icon: <Blocks size={16} /> },
    { id: "scheduler", label: "Scheduled", icon: <Clock size={16} /> },
  ];

  const moreItems: NavItem[] = [
    { id: "verification", label: "Verify (Z3)", icon: <ShieldCheck size={16} /> },
    { id: "swarm", label: "Team", icon: <BrainCircuit size={16} /> },
    { id: "kanban", label: "Tasks", icon: <Kanban size={16} /> },
    { id: "models", label: "Models", icon: <Cpu size={16} />, badge: status?.ollamaRunning ? "Live" : undefined },
    { id: "memory_graph", label: "Memory", icon: <Network size={16} />, badge: status?.isHealthy ? `${status.memoryEntriesCount}` : undefined },
    { id: "personas", label: "Personas", icon: <Users2 size={16} /> },
    { id: "capabilities", label: "Agents & Tools", icon: <FolderTree size={16} /> },
    { id: "toolbox", label: "Sandbox", icon: <Wrench size={16} />, badge: status?.isHealthy ? `${status.toolsCount}` : undefined },
    { id: "gateways", label: "Gateways", icon: <Radio size={16} /> },
  ];

  const activeIsInMore = moreItems.some((item) => item.id === activeTab);
  const [moreOpen, setMoreOpen] = useState<boolean>(activeIsInMore);
  const [projectsOpen, setProjectsOpen] = useState<boolean>(true);
  const [recentsOpen, setRecentsOpen] = useState<boolean>(true);
  const [projects, setProjects] = useState<string[]>(() => loadRecentWorkspaces());
  const [recentChats, setRecentChats] = useState<{ id: string; title: string }[]>(() => loadRecentChats());

  useEffect(() => {
    const syncChats = () => setRecentChats(loadRecentChats());
    const syncProjects = () => setProjects(loadRecentWorkspaces());
    window.addEventListener("saleha:sessions-updated", syncChats);
    window.addEventListener("storage", syncChats);
    window.addEventListener("storage", syncProjects);
    return () => {
      window.removeEventListener("saleha:sessions-updated", syncChats);
      window.removeEventListener("storage", syncChats);
      window.removeEventListener("storage", syncProjects);
    };
  }, []);

  useEffect(() => {
    setProjects(loadRecentWorkspaces());
  }, [workspacePath]);

  return (
    <aside className="desktop-sidebar calm-sidebar">
      <div className="sidebar-brand-container calm-brand">
        <div className="brand-logo-badge calm-logo">
          <span>S</span>
        </div>
        <div className="brand-text">
          <div className="brand-title">Saleha</div>
          <div className="brand-sub">Local-first AI</div>
        </div>
      </div>

      <nav className="sidebar-nav calm-nav">
        <div className="nav-group-items">
          {primaryItems.map((item) => {
            const isActive = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onSelectTab(item.id)}
                className={`sidebar-nav-btn calm-nav-btn ${isActive ? "active" : ""}`}
              >
                <div className="nav-btn-icon">{item.icon}</div>
                <span className="nav-btn-label">{item.label}</span>
              </button>
            );
          })}
        </div>

        <div className="calm-more-section">
          <button
            type="button"
            className="calm-more-toggle"
            onClick={() => setMoreOpen((prev) => !prev)}
            aria-expanded={moreOpen}
          >
            {moreOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
            <span>More</span>
          </button>

          {moreOpen && (
            <div className="nav-group-items calm-more-items">
              {moreItems.map((item) => {
                const isActive = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => onSelectTab(item.id)}
                    className={`sidebar-nav-btn calm-nav-btn ${isActive ? "active" : ""}`}
                  >
                    <div className="nav-btn-icon">{item.icon}</div>
                    <span className="nav-btn-label">{item.label}</span>
                    {item.badge && <span className="nav-count-badge">{item.badge}</span>}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="calm-more-section">
          <div className="calm-section-row">
            <button
              type="button"
              className="calm-more-toggle"
              onClick={() => setProjectsOpen((p) => !p)}
              aria-expanded={projectsOpen}
            >
              {projectsOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
              <span>Projects</span>
            </button>
            {onOpenWorkspaceModal && (
              <button type="button" className="calm-mini-add" onClick={onOpenWorkspaceModal} title="Add project folder">
                <Plus size={12} />
              </button>
            )}
          </div>
          {projectsOpen && (
            <div className="calm-mini-list">
              {projects.length === 0 ? (
                <button type="button" className="calm-mini-empty" onClick={() => onOpenWorkspaceModal?.()}>
                  + Open a folder
                </button>
              ) : (
                projects.slice(0, 4).map((p) => {
                  const name = p.split(/[/\\]/).filter(Boolean).pop() || p;
                  const active = p.toLowerCase() === workspacePath.toLowerCase();
                  return (
                    <button
                      key={p}
                      type="button"
                      className={`calm-mini-item ${active ? "active" : ""}`}
                      onClick={() => onSelectWorkspace?.(p)}
                      title={p}
                    >
                      <FolderGit2 size={13} />
                      <span>{name}</span>
                    </button>
                  );
                })
              )}
            </div>
          )}
        </div>

        <div className="calm-more-section">
          <button
            type="button"
            className="calm-more-toggle"
            onClick={() => setRecentsOpen((r) => !r)}
            aria-expanded={recentsOpen}
          >
            {recentsOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
            <span>Recents</span>
          </button>
          {recentsOpen && (
            <div className="calm-mini-list">
              {recentChats.length === 0 ? (
                <div className="calm-mini-empty">No chats yet</div>
              ) : (
                recentChats.map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    className="calm-mini-item"
                    onClick={() => {
                      onSelectTab("chat");
                      window.setTimeout(() => {
                        window.dispatchEvent(new CustomEvent("saleha:open-session", { detail: { id: c.id } }));
                      }, 0);
                    }}
                    title={c.title}
                  >
                    <MessageSquare size={12} />
                    <span>{c.title}</span>
                  </button>
                ))
              )}
            </div>
          )}
        </div>
      </nav>

      <div className="sidebar-footer calm-footer">
        <button
          onClick={() => onSelectTab("settings")}
          className={`sidebar-nav-btn calm-nav-btn ${activeTab === "settings" ? "active" : ""}`}
        >
          <div className="nav-btn-icon"><Settings size={16} /></div>
          <span className="nav-btn-label">Settings</span>
        </button>

        <div
          className="calm-status-line"
          title={status?.isHealthy ? `Saleha engine at ${getApiBaseUrl()}` : `No answer from ${getApiBaseUrl()}`}
        >
          <span className={`pulse-dot ${status?.isHealthy ? "online" : "offline"}`} />
          <span className="calm-status-text">
            {status === null ? "Connecting…" : status.ollamaRunning ? "Local · Ollama ready" : status.isHealthy ? "Engine ready" : "Offline"}
          </span>
        </div>
      </div>
    </aside>
  );
}
