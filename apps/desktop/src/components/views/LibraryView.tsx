import React, { useState, useEffect, useCallback, useMemo } from "react";
import {
  Search,
  LayoutGrid,
  List,
  FileCode,
  FileText,
  Image as ImageIcon,
  Archive,
  Database,
  FolderOpen,
  Sparkles,
  RefreshCw,
  X,
} from "lucide-react";
import { Artifact } from "../../types";
import { isTauri, listDir, readText } from "../../services/files";

type FileCategory = "all" | "artifacts" | "code" | "docs" | "images" | "data" | "archives";

interface LibraryEntry {
  id: string;
  name: string;
  path: string;
  relPath: string;
  category: Exclude<FileCategory, "all">;
  source: "workspace" | "artifact";
  ext: string;
  content?: string;
}

interface LibraryViewProps {
  workspacePath: string;
  onOpenWorkspaceModal: () => void;
}

const CODE_EXT = new Set(["py", "ts", "tsx", "js", "jsx", "rs", "cpp", "c", "h", "go", "java", "sh", "ps1", "sv", "v", "css", "html", "astro"]);
const DOC_EXT = new Set(["md", "txt", "pdf", "doc", "docx", "rtf", "rst"]);
const IMG_EXT = new Set(["png", "jpg", "jpeg", "webp", "svg", "gif", "ico"]);
const DATA_EXT = new Set(["json", "yaml", "yml", "toml", "csv", "tsv", "sql", "xml", "sqlite", "db"]);
const ARCHIVE_EXT = new Set(["zip", "tar", "gz", "7z", "rar"]);

function classifyExt(ext: string): Exclude<FileCategory, "all"> {
  const e = ext.toLowerCase();
  if (IMG_EXT.has(e)) return "images";
  if (DOC_EXT.has(e)) return "docs";
  if (CODE_EXT.has(e)) return "code";
  if (DATA_EXT.has(e)) return "data";
  if (ARCHIVE_EXT.has(e)) return "archives";
  return "docs";
}

function loadSavedArtifacts(): LibraryEntry[] {
  try {
    const raw = localStorage.getItem("saleha_desktop_artifacts");
    const parsed = raw ? (JSON.parse(raw) as Artifact[]) : [];
    return parsed.map((a) => ({
      id: `art-${a.id}`,
      name: a.title,
      path: a.title,
      relPath: `Generated · ${a.timestamp}`,
      category: "artifacts",
      source: "artifact",
      ext: a.language || a.type,
      content: a.content,
    }));
  } catch {
    return [];
  }
}

export function LibraryView({ workspacePath, onOpenWorkspaceModal }: LibraryViewProps) {
  const [category, setCategory] = useState<FileCategory>("all");
  const [layout, setLayout] = useState<"grid" | "list">("grid");
  const [query, setQuery] = useState("");
  const [entries, setEntries] = useState<LibraryEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<{ entry: LibraryEntry; text: string; loading: boolean } | null>(null);

  const scanLibrary = useCallback(async () => {
    setError("");
    const arts = loadSavedArtifacts();
    if (!workspacePath || !isTauri()) {
      setEntries(arts);
      return;
    }
    setLoading(true);
    try {
      const collected: LibraryEntry[] = [...arts];
      const maxFiles = 120;
      const walk = async (dir: string, relPrefix: string, depth: number) => {
        if (depth > 2 || collected.length >= maxFiles + arts.length) return;
        const items = await listDir(dir);
        for (const item of items) {
          if (collected.length >= maxFiles + arts.length) break;
          const rel = relPrefix ? `${relPrefix}/${item.name}` : item.name;
          if (item.isDirectory) {
            await walk(item.path, rel, depth + 1);
          } else {
            const dot = item.name.lastIndexOf(".");
            const ext = dot >= 0 ? item.name.slice(dot + 1).toLowerCase() : "";
            collected.push({
              id: `ws-${item.path}`,
              name: item.name,
              path: item.path,
              relPath: rel,
              category: classifyExt(ext),
              source: "workspace",
              ext,
            });
          }
        }
      };
      await walk(workspacePath, "", 0);
      setEntries(collected);
    } catch (err) {
      setError(String(err || "Could not read workspace folder."));
      setEntries(arts);
    } finally {
      setLoading(false);
    }
  }, [workspacePath]);

  useEffect(() => {
    void scanLibrary();
  }, [scanLibrary]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return entries.filter((e) => {
      if (category !== "all" && e.category !== category) return false;
      if (q && !e.name.toLowerCase().includes(q) && !e.relPath.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [entries, category, query]);

  const openEntry = async (entry: LibraryEntry) => {
    if (entry.source === "artifact") {
      setPreview({ entry, text: entry.content || "", loading: false });
      return;
    }
    if (entry.category === "images" || entry.category === "archives") {
      setPreview({ entry, text: `Binary file: ${entry.path}`, loading: false });
      return;
    }
    setPreview({ entry, text: "", loading: true });
    try {
      const text = await readText(entry.path, 24000);
      setPreview({ entry, text, loading: false });
    } catch (err) {
      setPreview({ entry, text: `Could not read file: ${String(err)}`, loading: false });
    }
  };

  const renderIcon = (cat: Exclude<FileCategory, "all">) => {
    switch (cat) {
      case "code": return <FileCode size={22} className="lib-ic code" />;
      case "docs": return <FileText size={22} className="lib-ic docs" />;
      case "images": return <ImageIcon size={22} className="lib-ic images" />;
      case "data": return <Database size={22} className="lib-ic data" />;
      case "archives": return <Archive size={22} className="lib-ic archives" />;
      default: return <Sparkles size={22} className="lib-ic artifacts" />;
    }
  };

  const categories: { id: FileCategory; label: string }[] = [
    { id: "all", label: `All (${entries.length})` },
    { id: "artifacts", label: "Generated" },
    { id: "code", label: "Code" },
    { id: "docs", label: "Documents" },
    { id: "data", label: "Data" },
    { id: "images", label: "Images" },
    { id: "archives", label: "Archives" },
  ];

  return (
    <div className="lib-page">
      <div className="lib-header">
        <div>
          <h1 className="lib-title">Library</h1>
          <p className="lib-sub">
            {workspacePath ? `Showing local files from ${workspacePath}` : "Open a folder to browse local files alongside generated artifacts."}
          </p>
        </div>
        <div className="lib-actions">
          <div className="lib-search-box">
            <Search size={14} />
            <input
              type="text"
              placeholder="Search library…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          <button
            type="button"
            className="lib-icon-btn"
            onClick={() => setLayout(layout === "grid" ? "list" : "grid")}
            title={layout === "grid" ? "Switch to list view" : "Switch to grid view"}
          >
            {layout === "grid" ? <List size={15} /> : <LayoutGrid size={15} />}
          </button>
          <button
            type="button"
            className="lib-icon-btn"
            onClick={() => void scanLibrary()}
            title="Refresh library"
          >
            <RefreshCw size={15} className={loading ? "spin" : ""} />
          </button>
          <button type="button" className="action-btn-primary lib-open-btn" onClick={onOpenWorkspaceModal}>
            <FolderOpen size={14} />
            <span>{workspacePath ? "Folder" : "Open folder"}</span>
          </button>
        </div>
      </div>

      <div className="lib-filter-row">
        {categories.map((c) => (
          <button
            key={c.id}
            type="button"
            className={`lib-pill ${category === c.id ? "active" : ""}`}
            onClick={() => setCategory(c.id)}
          >
            {c.label}
          </button>
        ))}
      </div>

      {error && <div className="mcp-error">{error}</div>}

      {filtered.length === 0 ? (
        <div className="lib-empty">
          <FolderOpen size={28} />
          <p>{loading ? "Scanning folder…" : workspacePath ? "No matching files found." : "No folder open yet — pick a workspace to fill your Library."}</p>
        </div>
      ) : layout === "grid" ? (
        <div className="lib-grid">
          {filtered.map((item) => (
            <button key={item.id} type="button" className="lib-card" onClick={() => void openEntry(item)}>
              <div className="lib-card-head">
                <span className="lib-card-name">{item.name}</span>
                <span className="lib-card-ext">{item.ext || item.source}</span>
              </div>
              <div className="lib-card-preview">
                {renderIcon(item.category)}
              </div>
              <div className="lib-card-foot">{item.relPath}</div>
            </button>
          ))}
        </div>
      ) : (
        <div className="lib-list">
          {filtered.map((item) => (
            <button key={item.id} type="button" className="lib-row" onClick={() => void openEntry(item)}>
              {renderIcon(item.category)}
              <span className="lib-row-name">{item.name}</span>
              <span className="lib-row-path">{item.relPath}</span>
              <span className="lib-card-ext">{item.ext || item.source}</span>
            </button>
          ))}
        </div>
      )}

      {preview && (
        <div className="palette-backdrop-overlay" onClick={() => setPreview(null)}>
          <div className="lib-preview-modal" onClick={(e) => e.stopPropagation()}>
            <div className="lib-preview-head">
              <div>
                <strong>{preview.entry.name}</strong>
                <span>{preview.entry.relPath}</span>
              </div>
              <button type="button" className="palette-close-btn" onClick={() => setPreview(null)}>
                <X size={16} />
              </button>
            </div>
            <pre className="lib-preview-body">{preview.loading ? "Loading…" : preview.text}</pre>
          </div>
        </div>
      )}
    </div>
  );
}
