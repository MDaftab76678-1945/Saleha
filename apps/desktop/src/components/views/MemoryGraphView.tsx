import React, { useState, useEffect, useMemo } from "react";
import { BrainCircuit, Search, Network, Table, Tag, Calendar, Info, ZoomIn, ZoomOut, RotateCcw, ArrowRight, RotateCw } from "lucide-react";
import { fetchMemoryEntries } from "../../services/api";
import { MemoryEntry } from "../../types";

const W = 760;
const H = 480;
const PALETTE = ["#38bdf8", "#10b981", "#c084fc", "#f59e0b", "#3b82f6", "#f472b6", "#a3e635"];

interface Node { entry: MemoryEntry; x: number; y: number; color: string }

/**
 * The engine's memory store (/api/memory). Each dot is a saved solution; a line
 * joins two entries that share a tag. Nothing here is drawn from a fixture.
 */
export function MemoryGraphView() {
  const [viewMode, setViewMode] = useState<"graph" | "table">("graph");
  const [memories, setMemories] = useState<MemoryEntry[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedTag, setSelectedTag] = useState<string>("all");
  const [zoomLevel, setZoomLevel] = useState(1);
  const [hoverId, setHoverId] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      setMemories(await fetchMemoryEntries());
      setError("");
    } catch (err: any) {
      setError(err.message);
    }
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  const tags = useMemo(() => {
    const count: Record<string, number> = {};
    memories.forEach((m) => m.tags.forEach((t) => { count[t] = (count[t] || 0) + 1; }));
    return Object.entries(count).sort((a, b) => b[1] - a[1]).map(([t]) => t);
  }, [memories]);

  const tagColor = (t?: string) => (t ? PALETTE[Math.max(0, tags.indexOf(t)) % PALETTE.length] : "#64748b");

  const nodes: Node[] = useMemo(() => {
    const n = memories.length;
    return memories.map((entry, i) => {
      // Two rings when there are many entries, so dots and labels do not overlap.
      const twoRings = n > 16;
      const ring = twoRings && i % 2 ? 0.55 : 1;
      const angle = (i / Math.max(n, 1)) * Math.PI * 2 - Math.PI / 2;
      return {
        entry,
        x: W / 2 + Math.cos(angle) * (W / 2 - 110) * ring,
        y: H / 2 + Math.sin(angle) * (H / 2 - 60) * ring,
        color: tagColor(entry.tags[0]),
      };
    });
  }, [memories, tags]); // eslint-disable-line react-hooks/exhaustive-deps

  const edges = useMemo(() => {
    const out: [number, number][] = [];
    for (let i = 0; i < nodes.length; i++)
      for (let j = i + 1; j < nodes.length; j++)
        if (nodes[i].entry.tags.some((t) => nodes[j].entry.tags.includes(t))) out.push([i, j]);
    return out;
  }, [nodes]);

  const q = searchQuery.trim().toLowerCase();
  const matches = (m: MemoryEntry) =>
    (selectedTag === "all" || m.tags.includes(selectedTag)) &&
    (!q || m.goal.toLowerCase().includes(q) || m.solution_preview.toLowerCase().includes(q));

  const selected = memories.find((m) => m.id === selectedId) || null;
  const related = selected ? memories.filter((m) => m.id !== selected.id && m.tags.some((t) => selected.tags.includes(t))) : [];

  return (
    <div className="view-page-container">
      <div className="view-header">
        <div>
          <h2 className="view-title">Memory</h2>
          <p className="view-subtitle">
            {loading ? "Loading…" : `${memories.length} solutions Saleha has saved from past runs. Lines join entries that share a tag.`}
          </p>
        </div>

        <div className="capabilities-subtabs-row">
          <button className={`subtab-btn ${viewMode === "graph" ? "active" : ""}`} onClick={() => setViewMode("graph")}>
            <Network size={14} /><span>Graph</span>
          </button>
          <button className={`subtab-btn ${viewMode === "table" ? "active" : ""}`} onClick={() => setViewMode("table")}>
            <Table size={14} /><span>List</span>
          </button>
          <button className="subtab-btn" onClick={load} title="Reload"><RotateCw size={14} className={loading ? "spinning" : ""} /></button>
        </div>
      </div>

      {error && <div className="table-empty-notice">Could not read the memory store: {error}</div>}
      {!error && !loading && memories.length === 0 && <div className="table-empty-notice">The memory store is empty. Entries appear after successful runs.</div>}

      {memories.length > 0 && (
        <div className="graph-controls-toolbar">
          <div className="category-filters-group">
            {["all", ...tags.slice(0, 8)].map((t) => (
              <button key={t} className={`category-filter-chip ${selectedTag === t ? "active" : ""}`} onClick={() => setSelectedTag(t)}
                style={t !== "all" ? { borderColor: tagColor(t) } : undefined}>
                {t === "all" ? "ALL" : t}
              </button>
            ))}
          </div>
          <div className="graph-toolbar-right">
            <div className="graph-search-input-box">
              <Search size={13} className="text-dim" />
              <input type="text" placeholder="Search goals and code…" value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} />
            </div>
            {viewMode === "graph" && (
              <div className="zoom-controls-group">
                <button className="zoom-btn" onClick={() => setZoomLevel((z) => Math.min(z + 0.15, 1.6))} title="Zoom in"><ZoomIn size={13} /></button>
                <button className="zoom-btn" onClick={() => setZoomLevel((z) => Math.max(z - 0.15, 0.7))} title="Zoom out"><ZoomOut size={13} /></button>
                <button className="zoom-btn" onClick={() => setZoomLevel(1)} title="Reset zoom"><RotateCcw size={13} /></button>
              </div>
            )}
          </div>
        </div>
      )}

      {memories.length > 0 && viewMode === "graph" && (
        <div className="memory-graph-grid">
          <div className="graph-canvas-box">
            <svg viewBox={`0 0 ${W} ${H}`} className="knowledge-graph-svg"
              style={{ transform: `scale(${zoomLevel})`, transformOrigin: "center center", transition: "transform 0.2s ease" }}>
              {edges.map(([a, b]) => {
                const hot = selectedId === nodes[a].entry.id || selectedId === nodes[b].entry.id;
                return (
                  <line key={`${a}-${b}`} x1={nodes[a].x} y1={nodes[a].y} x2={nodes[b].x} y2={nodes[b].y}
                    stroke={hot ? "rgba(56, 189, 248, 0.8)" : "rgba(148, 163, 184, 0.22)"} strokeWidth={hot ? 2 : 1} />
                );
              })}
              {nodes.map((node) => {
                const isSelected = selectedId === node.entry.id;
                const visible = matches(node.entry);
                return (
                  <g key={node.entry.id} transform={`translate(${node.x}, ${node.y})`} onClick={() => setSelectedId(node.entry.id)}
                    onMouseEnter={() => setHoverId(node.entry.id)} onMouseLeave={() => setHoverId(null)}
                    style={{ cursor: "pointer", opacity: visible ? 1 : 0.18, transition: "opacity 0.2s ease" }} className="graph-node-group">
                    <circle r={isSelected ? 14 : 10} fill="var(--bg-surface, #070e20)" stroke={node.color} strokeWidth={isSelected ? 3 : 2}
                      style={{ filter: `drop-shadow(0 0 ${isSelected ? 10 : 4}px ${node.color})` }} />
                    <circle r={3.5} fill={node.color} />
                    <title>{node.entry.goal}</title>
                    {(isSelected || hoverId === node.entry.id) && (
                      <text textAnchor="middle" dy="28" fontSize="12" fontWeight={700} className="graph-node-label">
                        {node.entry.goal.length > 48 ? `${node.entry.goal.slice(0, 47)}…` : node.entry.goal}
                      </text>
                    )}
                  </g>
                );
              })}
            </svg>
          </div>

          <div className="node-inspector-card">
            {selected ? (
              <>
                <div className="inspector-header">
                  <div className="inspector-header-left">
                    <Info size={16} className="text-cyan" />
                    <h3 className="inspector-title">{selected.goal}</h3>
                  </div>
                </div>
                <div className="memory-tags-tray" style={{ margin: "6px 0" }}>
                  {selected.tags.length ? selected.tags.map((t) => <span key={t} className="memory-tag-chip"><Tag size={10} /> {t}</span>) : <span className="text-dim">no tags</span>}
                </div>
                <pre className="memory-solution-text inspector-code">{selected.solution_preview}</pre>
                <div className="inspector-desc"><Calendar size={11} /> {selected.timestamp}</div>
                <div className="inspector-relations-row">
                  <span className="relation-label">Shares a tag with {related.length} other entr{related.length === 1 ? "y" : "ies"}</span>
                  <div className="relation-chips">
                    {related.slice(0, 8).map((r) => (
                      <button key={r.id} className="relation-chip-btn" onClick={() => setSelectedId(r.id)}>
                        <ArrowRight size={11} className="text-cyan" /><span>{r.goal}</span>
                      </button>
                    ))}
                  </div>
                </div>
              </>
            ) : (
              <div className="inspector-desc">Click a dot to see the saved solution.</div>
            )}
          </div>
        </div>
      )}

      {memories.length > 0 && viewMode === "table" && (
        <div className="memories-list-grid" style={{ marginTop: 14 }}>
          {memories.filter(matches).map((m) => (
            <div key={m.id} className="memory-card">
              <div className="memory-card-header">
                <div className="memory-goal-title">
                  <BrainCircuit size={16} className="text-accent" />
                  <span>{m.goal}</span>
                </div>
              </div>
              <pre className="memory-solution-text">{m.solution_preview}</pre>
              <div className="memory-card-footer">
                <div className="memory-tags-tray">
                  {m.tags.map((t, i) => <span key={i} className="memory-tag-chip"><Tag size={10} /> {t}</span>)}
                </div>
                <span className="memory-timestamp"><Calendar size={11} /> {m.timestamp}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
