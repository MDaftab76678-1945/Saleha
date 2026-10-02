import React, { useEffect, useState } from "react";
import { FolderGit2, FolderOpen, X, Check, Clock, HardDrive, ArrowRight, Trash2 } from "lucide-react";
import { folderExists, isTauri } from "../services/files";

interface WorkspaceModalProps {
  isOpen: boolean;
  onClose: () => void;
  currentWorkspace: string;
  currentBranch: string;
  onSelectWorkspace: (path: string) => void;
}

const RECENTS_KEY = "saleha_recent_workspaces";

export function loadRecentWorkspaces(): string[] {
  try {
    const raw = localStorage.getItem(RECENTS_KEY);
    const list = raw ? JSON.parse(raw) : [];
    return Array.isArray(list) ? list.filter((p) => typeof p === "string") : [];
  } catch {
    return [];
  }
}

export function rememberWorkspace(path: string) {
  const list = [path, ...loadRecentWorkspaces().filter((p) => p.toLowerCase() !== path.toLowerCase())].slice(0, 8);
  try { localStorage.setItem(RECENTS_KEY, JSON.stringify(list)); } catch { /* storage blocked */ }
}

/** Pick the folder Saleha works in: the terminal runs there and the file tree shows it. */
export function WorkspaceModal({ isOpen, onClose, currentWorkspace, currentBranch, onSelectWorkspace }: WorkspaceModalProps) {
  const [customPath, setCustomPath] = useState(currentWorkspace);
  const [recents, setRecents] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    setCustomPath(currentWorkspace);
    setRecents(loadRecentWorkspaces());
    setError("");
  }, [isOpen, currentWorkspace]);

  if (!isOpen) return null;

  const handleApply = async (path: string) => {
    const p = path.trim().replace(/[\\/]+$/, "");
    if (!p) return;
    if (isTauri()) {
      setChecking(true);
      const ok = await folderExists(p);
      setChecking(false);
      if (!ok) {
        setError(`There is no folder at ${p}.`);
        return;
      }
    }
    rememberWorkspace(p);
    onSelectWorkspace(p);
    onClose();
  };

  const forget = (path: string) => {
    const list = loadRecentWorkspaces().filter((p) => p !== path);
    try { localStorage.setItem(RECENTS_KEY, JSON.stringify(list)); } catch { /* storage blocked */ }
    setRecents(list);
  };

  return (
    <div className="modal-backdrop-overlay" onClick={onClose}>
      <div className="workspace-modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header-row">
          <div className="modal-title-with-icon">
            <FolderOpen size={18} className="text-cyan" />
            <div>
              <h3 className="modal-title">Open a folder</h3>
              <p className="modal-subtitle">The terminal runs here and the file tree shows it.</p>
            </div>
          </div>
          <button className="icon-close-btn" onClick={onClose}>
            <X size={16} />
          </button>
        </div>

        <div className="modal-body-section">
          <label className="input-field-label">Folder path</label>
          <div className="directory-input-group">
            <HardDrive size={15} className="input-icon-dim" />
            <input
              type="text"
              className="styled-directory-input"
              placeholder="e.g. C:\\code\\my-project"
              value={customPath}
              autoFocus
              onChange={(e) => { setCustomPath(e.target.value); setError(""); }}
              onKeyDown={(e) => e.key === "Enter" && handleApply(customPath)}
            />
            <button className="directory-open-btn" onClick={() => handleApply(customPath)} disabled={checking}>
              <span>{checking ? "Checking…" : "Open"}</span>
              <ArrowRight size={13} />
            </button>
          </div>
          {error && <div className="modal-error-text">{error}</div>}
          {currentWorkspace && (
            <div className="modal-hint-text">
              Open now: {currentWorkspace}{currentBranch ? ` (git branch ${currentBranch})` : ""}
            </div>
          )}
        </div>

        <div className="modal-body-section" style={{ marginTop: 16 }}>
          <label className="input-field-label">
            <Clock size={12} style={{ display: "inline", marginRight: 5 }} /> Recent folders
          </label>
          <div className="recents-workspace-list">
            {recents.length === 0 && <div className="modal-hint-text">Folders you open show up here.</div>}
            {recents.map((path) => {
              const isCurrent = path.toLowerCase() === currentWorkspace.toLowerCase();
              const name = path.split(/[/\\]/).filter(Boolean).pop() || path;
              return (
                <div key={path} className={`recent-workspace-item ${isCurrent ? "active" : ""}`} onClick={() => handleApply(path)}>
                  <div className="workspace-item-icon">
                    <FolderGit2 size={16} />
                  </div>
                  <div className="workspace-item-info">
                    <div className="workspace-item-name"><span>{name}</span></div>
                    <div className="workspace-item-path"><span>{path}</span></div>
                  </div>
                  {isCurrent ? (
                    <Check size={16} className="text-cyan active-check" />
                  ) : (
                    <button className="icon-action-btn" title="Remove from list" onClick={(e) => { e.stopPropagation(); forget(path); }}>
                      <Trash2 size={13} />
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
