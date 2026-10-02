import React, { useEffect, useState } from "react";
import { Folder, FolderOpen, FileCode, Search, ChevronRight, ChevronDown, X, FolderGit2, FolderSync } from "lucide-react";
import { DirItem, isTauri, listDir } from "../services/files";

interface ProjectExplorerProps {
  onSelectFile: (filePath: string) => void;
  onClose: () => void;
  workspacePath?: string;
  onOpenWorkspaceModal?: () => void;
}

/** The open folder, read from disk. Folders load when you open them. */
export function ProjectExplorer({ onSelectFile, onClose, workspacePath = "", onOpenWorkspaceModal }: ProjectExplorerProps) {
  const [search, setSearch] = useState("");
  const [children, setChildren] = useState<Record<string, DirItem[]>>({});
  const [openFolders, setOpenFolders] = useState<Record<string, boolean>>({});
  const [error, setError] = useState("");

  const load = async (dir: string) => {
    try {
      const items = await listDir(dir);
      setChildren((prev) => ({ ...prev, [dir]: items }));
      setError("");
    } catch (err: any) {
      setError(String(err?.message || err));
    }
  };

  useEffect(() => {
    setChildren({});
    setOpenFolders({});
    if (workspacePath && isTauri()) load(workspacePath);
  }, [workspacePath]);

  const toggleFolder = (path: string) => {
    const open = !openFolders[path];
    setOpenFolders((prev) => ({ ...prev, [path]: open }));
    if (open && !children[path]) load(path);
  };

  const q = search.trim().toLowerCase();

  const renderNode = (node: DirItem): React.ReactNode => {
    if (node.isDirectory) {
      const isOpen = !!openFolders[node.path];
      return (
        <div key={node.path} className="tree-node-directory">
          <div className="tree-row folder-row" onClick={() => toggleFolder(node.path)}>
            {isOpen ? <ChevronDown size={13} className="chevron-icon" /> : <ChevronRight size={13} className="chevron-icon" />}
            {isOpen ? <FolderOpen size={14} className="text-cyan" /> : <Folder size={14} className="text-dim" />}
            <span className="node-name">{node.name}</span>
          </div>
          {isOpen && (
            <div className="tree-children-container">
              {children[node.path] ? children[node.path].map(renderNode) : <div className="tree-row text-dim">Loading…</div>}
            </div>
          )}
        </div>
      );
    }
    if (q && !node.name.toLowerCase().includes(q)) return null;
    return (
      <div key={node.path} className="tree-row file-row" onClick={() => onSelectFile(node.path)} title={`Attach ${node.path} to your next message`}>
        <FileCode size={13} className="file-code-icon text-accent" />
        <span className="node-name">{node.name}</span>
      </div>
    );
  };

  const folderName = workspacePath.split(/[/\\]/).filter(Boolean).pop() || "";
  const root = workspacePath ? children[workspacePath] : undefined;

  return (
    <aside className="desktop-project-explorer">
      <div className="explorer-header">
        <div className="explorer-title-row">
          <FolderGit2 size={15} className="text-cyan" />
          <span className="explorer-title">Files</span>
        </div>
        <div className="explorer-actions-row">
          {onOpenWorkspaceModal && (
            <button className="icon-action-btn" onClick={onOpenWorkspaceModal} title="Open another folder">
              <FolderSync size={13} />
            </button>
          )}
          <button className="icon-action-btn" onClick={onClose} title="Close">
            <X size={13} />
          </button>
        </div>
      </div>

      <div className="explorer-search-box">
        <Search size={13} className="search-icon-dim" />
        <input
          type="text"
          className="explorer-search-input"
          placeholder="Filter files in open folders…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        {search && (
          <button className="clear-search-btn" onClick={() => setSearch("")}>
            <X size={11} />
          </button>
        )}
      </div>

      <div className="explorer-tree-scroll">
        {!workspacePath && (
          <div className="explorer-empty">
            No folder open.
            {onOpenWorkspaceModal && <button className="action-btn-subtle" onClick={onOpenWorkspaceModal}>Open a folder</button>}
          </div>
        )}
        {workspacePath && !isTauri() && <div className="explorer-empty">The file tree works in the desktop app only.</div>}
        {error && <div className="explorer-empty error">{error}</div>}
        {root && root.length === 0 && <div className="explorer-empty">This folder is empty.</div>}
        {root && root.map(renderNode)}
      </div>

      <div className="explorer-footer" onClick={onOpenWorkspaceModal} style={{ cursor: onOpenWorkspaceModal ? "pointer" : "default" }}>
        <div className="footer-workspace-info">
          <span className="footer-root-label">Folder:</span>
          <span className="footer-root-name" title={workspacePath}>{folderName || "none"}</span>
        </div>
        {onOpenWorkspaceModal && <span className="footer-switch-hint">Change…</span>}
      </div>
    </aside>
  );
}
