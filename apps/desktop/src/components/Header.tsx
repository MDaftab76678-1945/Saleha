import React from "react";
import { 
  FolderGit2, 
  Command, 
  PanelLeft, 
  PanelRight, 
  Maximize2, 
  Plus,
  Sparkles,
  Search,
  ArrowLeft,
  ArrowRight,
  Terminal,
  Volume2,
  VolumeX,
  Sun,
  Moon,
  HardDrive,
  Cpu,
  User,
  ChevronDown
} from "lucide-react";
import { BackendStatus } from "../types";
import { CompanionPet } from "./CompanionPet";

interface HeaderProps {
  status: BackendStatus | null;
  workspacePath: string;
  currentBranch: string;
  onOpenWorkspaceModal: () => void;
  canGoBack: boolean;
  canGoForward: boolean;
  onGoBack: () => void;
  onGoForward: () => void;
  showFileTree: boolean;
  onToggleFileTree: () => void;
  showArtifacts: boolean;
  onToggleArtifacts: () => void;
  showTerminal: boolean;
  onToggleTerminal: () => void;
  ttsEnabled: boolean;
  onToggleTts: () => void;
  currentTheme: "dark" | "oled" | "cyber" | "light";
  onCycleTheme: () => void;
  onOpenUserProfile: () => void;
  hudMode: boolean;
  onToggleHudMode: () => void;
  onOpenCommandPalette: () => void;
  onNewChat: () => void;
  avatarText: string;
  accountLabel: string;
}

export function Header({
  status,
  workspacePath,
  currentBranch,
  onOpenWorkspaceModal,
  canGoBack,
  canGoForward,
  onGoBack,
  onGoForward,
  showFileTree,
  onToggleFileTree,
  showArtifacts,
  onToggleArtifacts,
  showTerminal,
  onToggleTerminal,
  ttsEnabled,
  onToggleTts,
  currentTheme,
  onCycleTheme,
  onOpenUserProfile,
  hudMode,
  onToggleHudMode,
  onOpenCommandPalette,
  onNewChat,
  avatarText,
  accountLabel,
}: HeaderProps) {
  // Extract folder name from path
  const folderName = workspacePath.split(/[/\\]/).filter(Boolean).pop() || "Open a folder";

  const getThemeIcon = () => {
    switch (currentTheme) {
      case "light": return <Sun size={14} />;
      case "oled": return <HardDrive size={14} />;
      case "cyber": return <Cpu size={14} />;
      default: return <Moon size={14} />;
    }
  };

  return (
    <header className="desktop-app-header">
      {/* 1. Left Cluster: Back/Forward Navigation & Interactive Workspace Switcher */}
      <div className="header-left-cluster">
        {/* Back and Forward History Navigation */}
        <div className="history-nav-group">
          <button 
            className="history-nav-btn" 
            onClick={onGoBack} 
            disabled={!canGoBack}
            title="Navigate Back (Alt+Left)"
          >
            <ArrowLeft size={14} />
          </button>
          <button 
            className="history-nav-btn" 
            onClick={onGoForward} 
            disabled={!canGoForward}
            title="Navigate Forward (Alt+Right)"
          >
            <ArrowRight size={14} />
          </button>
        </div>

        {/* Dynamic Interactive Workspace / Directory Switcher Button */}
        <button 
          className="workspace-badge interactive-workspace-btn" 
          onClick={onOpenWorkspaceModal}
          title={workspacePath ? `${workspacePath} — click to open another folder` : "Open the folder Saleha should work in"}
        >
          <FolderGit2 size={14} className="text-accent" />
          <span className="workspace-path">{folderName}</span>
          {currentBranch && <span className="branch-tag">git:{currentBranch}</span>}
          <ChevronDown size={11} className="text-dim dropdown-chevron" />
        </button>

        {/* Explorer Left Panel Toggle */}
        <button 
          className={`layout-toggle-btn ${showFileTree ? "active" : ""}`}
          onClick={onToggleFileTree}
          title="Toggle File Explorer (Alt+B)"
        >
          <PanelLeft size={15} />
        </button>

        {/* New Session Button */}
        <button 
          className="new-chat-header-btn" 
          onClick={onNewChat}
          title="Start New Agent Session (Ctrl+N)"
        >
          <Plus size={14} />
          <span>New Session</span>
        </button>
      </div>

      {/* 2. Center Cluster: Sleek Command Palette Trigger (Raycast Style) */}
      <div className="header-center-cluster">
        <button 
          className="command-palette-trigger-bar" 
          onClick={onOpenCommandPalette}
          title="Open Command Palette (Ctrl+K)"
        >
          <Search size={13} className="search-icon-dim" />
          <span className="palette-placeholder">Search commands, files, models...</span>
          <kbd className="kbd-shortcut">Ctrl+K</kbd>
        </button>
      </div>

      {/* 3. Right Cluster: Terminal, TTS Speaker, Theme, Artifacts, Profile */}
      <div className="header-right-cluster">
        {/* Terminal Toggle Button */}
        <button
          className={`layout-toggle-btn ${showTerminal ? "active" : ""}`}
          onClick={onToggleTerminal}
          title="Toggle terminal (Alt+T)"
        >
          <Terminal size={14} />
          <span className="btn-label-text">Terminal</span>
        </button>

        {/* Global Speaker / TTS Audio Button */}
        <button
          className={`layout-toggle-btn ${ttsEnabled ? "active" : ""}`}
          onClick={onToggleTts}
          title={ttsEnabled ? "Saleha reads its answers aloud (click to stop)" : "Read answers aloud"}
        >
          {ttsEnabled ? <Volume2 size={14} className="text-ok" /> : <VolumeX size={14} />}
        </button>

        {/* Working Theme Switcher */}
        <button
          className="layout-toggle-btn theme-quick-btn"
          onClick={onCycleTheme}
          title={`Active Theme: ${currentTheme.toUpperCase()} (Click to Cycle Themes)`}
        >
          {getThemeIcon()}
        </button>

        {/* Floating HUD Button */}
        <button 
          className={`hud-mode-btn ${hudMode ? "active" : ""}`}
          onClick={onToggleHudMode}
          title="Quick-question box"
        >
          <Maximize2 size={13} />
          <span>HUD</span>
        </button>

        {/* Artifacts Canvas Toggle */}
        <button 
          className={`layout-toggle-btn ${showArtifacts ? "active" : ""}`}
          onClick={onToggleArtifacts}
          title="Toggle Artifacts & Live Preview Canvas (Alt+A)"
        >
          <PanelRight size={14} />
          <span className="btn-label-text">Artifacts</span>
        </button>

        {/* Companion Mascot */}
        <div className="companion-wrapper" title="Saleha Autonomous Companion">
          <CompanionPet status={status} />
        </div>

        {/* User Profile & Remote Cloud Server Login Button */}
        <button
          className="user-profile-header-btn"
          onClick={onOpenUserProfile}
          title={`${accountLabel}: account and engine connection`}
        >
          <div className="user-avatar-pill">
            <span>{avatarText}</span>
            <span className={`avatar-status-dot ${status?.isHealthy ? "online" : "offline"}`} />
          </div>
        </button>
      </div>
    </header>
  );
}
