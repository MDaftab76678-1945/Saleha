import React, { useState } from "react";
import {
  FileCode,
  Eye,
  GitCompare,
  Copy,
  Check,
  X,
  ShieldCheck,
  Globe,
  RotateCw,
  ArrowLeft,
  ArrowRight,
  Layers,
  Download,
} from "lucide-react";
import { Artifact } from "../types";

interface ArtifactsCanvasProps {
  artifacts: Artifact[];
  activeArtifactId: string | null;
  onSelectArtifact: (id: string) => void;
  onClose: () => void;
}

/** Line diff (longest common subsequence), enough for answers of a few hundred lines. */
function lineDiff(oldText: string, newText: string): { kind: "add" | "del" | "same"; text: string }[] {
  const a = oldText.split("\n");
  const b = newText.split("\n");
  if (a.length * b.length > 400000) {
    return [...a.map((t) => ({ kind: "del" as const, text: t })), ...b.map((t) => ({ kind: "add" as const, text: t }))];
  }
  const dp: number[][] = Array.from({ length: a.length + 1 }, () => Array(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--)
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
  const out: { kind: "add" | "del" | "same"; text: string }[] = [];
  let i = 0, j = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) { out.push({ kind: "same", text: a[i] }); i++; j++; }
    else if (dp[i + 1][j] >= dp[i][j + 1]) out.push({ kind: "del", text: a[i++] });
    else out.push({ kind: "add", text: b[j++] });
  }
  while (i < a.length) out.push({ kind: "del", text: a[i++] });
  while (j < b.length) out.push({ kind: "add", text: b[j++] });
  return out;
}

function normaliseUrl(raw: string): string {
  const t = raw.trim();
  if (!t) return "";
  return /^https?:\/\//i.test(t) ? t : /^(localhost|127\.0\.0\.1)/i.test(t) ? `http://${t}` : `https://${t}`;
}

export function ArtifactsCanvas({ artifacts, activeArtifactId, onSelectArtifact, onClose }: ArtifactsCanvasProps) {
  const [activeMainTab, setActiveMainTab] = useState<"artifact" | "browser">("artifact");
  const [activeViewMode, setActiveViewMode] = useState<"preview" | "code" | "diff">("preview");
  const [copied, setCopied] = useState(false);

  // Small in-app browser with its own back/forward history.
  const [history, setHistory] = useState<string[]>([]);
  const [historyIdx, setHistoryIdx] = useState(-1);
  const [navInput, setNavInput] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const browserUrl = historyIdx >= 0 ? history[historyIdx] : "";

  const activeArtifact = artifacts.find((a) => a.id === activeArtifactId) || artifacts[0];

  const handleCopy = () => {
    if (!activeArtifact) return;
    navigator.clipboard.writeText(activeArtifact.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDownload = () => {
    if (!activeArtifact) return;
    const name = (activeArtifact.title || "artifact").replace(/[\\/:*?"<>|]/g, "_");
    const blob = new Blob([activeArtifact.content], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  };

  const navigate = () => {
    const url = normaliseUrl(navInput);
    if (!url) return;
    const next = [...history.slice(0, historyIdx + 1), url];
    setHistory(next);
    setHistoryIdx(next.length - 1);
    setNavInput(url);
  };

  const go = (delta: number) => {
    const idx = historyIdx + delta;
    if (idx < 0 || idx >= history.length) return;
    setHistoryIdx(idx);
    setNavInput(history[idx]);
  };

  return (
    <aside className="desktop-artifacts-drawer">
      <div className="drawer-primary-switch">
        <div className="primary-switch-pills">
          <button className={`primary-pill ${activeMainTab === "artifact" ? "active" : ""}`} onClick={() => setActiveMainTab("artifact")}>
            <Layers size={13} />
            <span>Artifacts ({artifacts.length})</span>
          </button>
          <button className={`primary-pill ${activeMainTab === "browser" ? "active" : ""}`} onClick={() => setActiveMainTab("browser")}>
            <Globe size={13} />
            <span>Browser</span>
          </button>
        </div>

        <button className="icon-action-btn" onClick={onClose} title="Close panel">
          <X size={14} />
        </button>
      </div>

      {activeMainTab === "artifact" ? (
        !activeArtifact ? (
          <div className="artifacts-empty-state">
            <FileCode size={22} />
            <p>No artifacts yet.</p>
            <span>When Saleha answers with code, the first code block opens here, with a preview for HTML.</span>
          </div>
        ) : (
          <>
            <div className="artifacts-top-bar">
              <div className="artifacts-tabs-row">
                {artifacts.map((art) => {
                  const isSelected = art.id === activeArtifact.id;
                  return (
                    <button key={art.id} className={`artifact-tab-pill ${isSelected ? "active" : ""}`} onClick={() => onSelectArtifact(art.id)}>
                      <FileCode size={13} />
                      <span className="tab-title-text">{art.title}</span>
                      <span className="tab-time-text">{art.timestamp}</span>
                      {art.formalVerified && (
                        <span title="All program checks passed" style={{ display: "inline-flex" }}>
                          <ShieldCheck size={12} className="text-ok" />
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>

              <div className="artifacts-top-actions">
                <button className="icon-action-btn" onClick={handleCopy} title="Copy">
                  {copied ? <Check size={14} className="text-ok" /> : <Copy size={14} />}
                </button>
                <button className="icon-action-btn" onClick={handleDownload} title="Download this file">
                  <Download size={14} />
                </button>
              </div>
            </div>

            <div className="artifacts-mode-bar">
              <div className="mode-toggle-group">
                <button className={`mode-btn ${activeViewMode === "preview" ? "active" : ""}`} onClick={() => setActiveViewMode("preview")}>
                  <Eye size={13} />
                  <span>Preview</span>
                </button>
                <button className={`mode-btn ${activeViewMode === "code" ? "active" : ""}`} onClick={() => setActiveViewMode("code")}>
                  <FileCode size={13} />
                  <span>Code</span>
                </button>
                <button className={`mode-btn ${activeViewMode === "diff" ? "active" : ""}`} onClick={() => setActiveViewMode("diff")}>
                  <GitCompare size={13} />
                  <span>Changes</span>
                </button>
              </div>

              {activeArtifact.formalVerified && (
                <span className="artifact-verified-chip">
                  <ShieldCheck size={13} /> Program checks passed
                </span>
              )}
            </div>

            <div className="artifacts-content-body">
              {activeViewMode === "preview" && (
                <div className="artifact-preview-container">
                  {activeArtifact.type === "html" ? (
                    <iframe title="Artifact preview" srcDoc={activeArtifact.content} className="artifact-live-iframe" sandbox="allow-scripts allow-modals" />
                  ) : (
                    <div className="artifact-code-container">
                      <pre className="artifact-code-pre"><code>{activeArtifact.content}</code></pre>
                    </div>
                  )}
                </div>
              )}

              {activeViewMode === "code" && (
                <div className="artifact-code-container">
                  <pre className="artifact-code-pre"><code>{activeArtifact.content}</code></pre>
                </div>
              )}

              {activeViewMode === "diff" && (
                <div className="artifact-diff-container">
                  {activeArtifact.previousContent === undefined ? (
                    <div className="artifacts-empty-state">
                      <GitCompare size={20} />
                      <p>No earlier version.</p>
                      <span>Changes show up when Saleha writes {activeArtifact.title} again.</span>
                    </div>
                  ) : (
                    <pre className="artifact-diff-pre">
                      <span className="diff-header">--- {activeArtifact.title} (earlier)</span>{"\n"}
                      <span className="diff-header">+++ {activeArtifact.title} ({activeArtifact.timestamp})</span>{"\n"}
                      {lineDiff(activeArtifact.previousContent, activeArtifact.content).map((l, i) => (
                        <span key={i} className={l.kind === "add" ? "diff-add" : l.kind === "del" ? "diff-del" : "diff-context"}>
                          {l.kind === "add" ? "+ " : l.kind === "del" ? "- " : "  "}{l.text}{"\n"}
                        </span>
                      ))}
                    </pre>
                  )}
                </div>
              )}
            </div>

            <div className="artifacts-footer">
              <span className="footer-lang">{activeArtifact.language || "text"}</span>
              <span className="footer-meta">{activeArtifact.content.split("\n").length} lines • {activeArtifact.timestamp}</span>
            </div>
          </>
        )
      ) : (
        <div className="in-app-browser-container">
          <div className="browser-toolbar">
            <div className="browser-nav-buttons">
              <button className="icon-action-btn" title="Back" disabled={historyIdx <= 0} onClick={() => go(-1)}><ArrowLeft size={13} /></button>
              <button className="icon-action-btn" title="Forward" disabled={historyIdx >= history.length - 1} onClick={() => go(1)}><ArrowRight size={13} /></button>
              <button className="icon-action-btn" title="Reload" disabled={!browserUrl} onClick={() => setReloadKey((k) => k + 1)}>
                <RotateCw size={13} />
              </button>
            </div>

            <div className="browser-address-bar">
              <Globe size={13} className="text-dim" />
              <input
                type="text"
                className="browser-url-input"
                placeholder="Type an address, e.g. localhost:3000"
                value={navInput}
                onChange={(e) => setNavInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && navigate()}
              />
            </div>
          </div>

          <div className="browser-viewport">
            {browserUrl ? (
              <iframe key={`${browserUrl}#${reloadKey}`} src={browserUrl} title="In-app browser" className="browser-live-frame" sandbox="allow-scripts allow-same-origin allow-forms" />
            ) : (
              <div className="artifacts-empty-state">
                <Globe size={20} />
                <p>Open a page</p>
                <span>Useful for checking a local dev server. Some sites refuse to be shown inside another app.</span>
              </div>
            )}
          </div>

          <div className="browser-footer">
            <span>{browserUrl || "No page open"}</span>
          </div>
        </div>
      )}
    </aside>
  );
}
