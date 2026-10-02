import React, { useState, useEffect } from "react";
import { 
  BrainCircuit, 
  Search, 
  Plus, 
  Trash2, 
  Tag, 
  Calendar, 
  RotateCw, 
  Database,
  ExternalLink
} from "lucide-react";
import { fetchMemoryEntries } from "../../services/api";
import { MemoryEntry } from "../../types";

const SEED_MEMORIES: MemoryEntry[] = [
  {
    id: "mem-01",
    goal: "Fix Division by Zero in math_logic.py without breaking caller contracts",
    solution_preview: "Guarded denominator with non-zero assertion; verified with Z3 SMT prover before committing AST diff.",
    tags: ["formal-verification", "z3", "safety"],
    timestamp: "2026-10-01 19:42",
  },
  {
    id: "mem-02",
    goal: "Prevent port collision when spawning local backend daemon",
    solution_preview: "Used dynamic TCP port binding on loopback 127.0.0.1 with per-launch authentication token.",
    tags: ["daemon", "network", "tauri"],
    timestamp: "2026-10-01 20:15",
  },
  {
    id: "mem-03",
    goal: "Enforce 2048-4096 cognitive load budget on local qwen2.5-coder:3b",
    solution_preview: "Surgically sliced context via CPG AST slicer to keep prompt under 2000 tokens.",
    tags: ["local-llm", "context-budget", "cpg"],
    timestamp: "2026-10-01 21:05",
  }
];

export function MemoryView() {
  const [memories, setMemories] = useState<MemoryEntry[]>(SEED_MEMORIES);
  const [searchQuery, setSearchQuery] = useState("");
  const [isAdding, setIsAdding] = useState(false);
  const [newGoal, setNewGoal] = useState("");
  const [newSolution, setNewSolution] = useState("");
  const [newTags, setNewTags] = useState("");

  const refreshMemories = async () => {
    const live = await fetchMemoryEntries();
    if (live && live.length > 0) {
      setMemories(live);
    }
  };

  useEffect(() => {
    refreshMemories();
  }, []);

  const handleAddMemory = () => {
    if (!newGoal.trim() || !newSolution.trim()) return;
    const item: MemoryEntry = {
      id: `mem-${Date.now()}`,
      goal: newGoal.trim(),
      solution_preview: newSolution.trim(),
      tags: newTags.split(",").map(t => t.trim()).filter(Boolean),
      timestamp: new Date().toISOString().replace("T", " ").substring(0, 16),
    };
    setMemories([item, ...memories]);
    setNewGoal("");
    setNewSolution("");
    setNewTags("");
    setIsAdding(false);
  };

  const deleteMemory = (id: string) => {
    setMemories(memories.filter(m => m.id !== id));
  };

  const filtered = memories.filter(m =>
    m.goal.toLowerCase().includes(searchQuery.toLowerCase()) ||
    m.solution_preview.toLowerCase().includes(searchQuery.toLowerCase()) ||
    m.tags.some(t => t.toLowerCase().includes(searchQuery.toLowerCase()))
  );

  return (
    <div className="view-page-container">
      <div className="view-header">
        <div>
          <h2 className="view-title">Long-Term Memory & Episodic Store</h2>
          <p className="view-subtitle">
            Local SQLite FTS5 persistent memory: past solutions, architectural conventions, and proven invariants.
          </p>
        </div>
        <div className="view-header-actions">
          <button className="action-btn-secondary" onClick={refreshMemories}>
            <RotateCw size={15} />
            <span>Sync</span>
          </button>
          <button className="action-btn-primary" onClick={() => setIsAdding(!isAdding)}>
            <Plus size={16} />
            <span>Add Memory Note</span>
          </button>
        </div>
      </div>

      {/* Add Memory Drawer */}
      {isAdding && (
        <div className="section-card add-memory-box">
          <h3 className="section-title">Record Project Convention / Solution Pattern</h3>
          <div className="editor-form-group">
            <label className="form-label">Goal / Problem Description</label>
            <input
              type="text"
              className="form-input"
              placeholder="e.g. Always use CPG slicing before modifying large files"
              value={newGoal}
              onChange={(e) => setNewGoal(e.target.value)}
            />
          </div>
          <div className="editor-form-group">
            <label className="form-label">Solution Pattern / Architectural Rule</label>
            <textarea
              className="form-textarea"
              rows={3}
              placeholder="Describe the solution or convention..."
              value={newSolution}
              onChange={(e) => setNewSolution(e.target.value)}
            />
          </div>
          <div className="editor-form-group">
            <label className="form-label">Tags (comma-separated)</label>
            <input
              type="text"
              className="form-input"
              placeholder="architecture, invariants, testing"
              value={newTags}
              onChange={(e) => setNewTags(e.target.value)}
            />
          </div>
          <div className="drawer-actions-row">
            <button className="action-btn-subtle" onClick={() => setIsAdding(false)}>Cancel</button>
            <button className="action-btn-primary" onClick={handleAddMemory}>Save to SQLite</button>
          </div>
        </div>
      )}

      {/* Search Bar */}
      <div className="search-bar-box memory-search-box">
        <Search size={15} />
        <input
          type="text"
          className="search-input"
          placeholder="Search memories by keyword, goal, or tags..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
        />
      </div>

      {/* Memories Table */}
      <div className="memories-list-grid">
        {filtered.map((m) => (
          <div key={m.id} className="memory-card">
            <div className="memory-card-header">
              <div className="memory-goal-title">
                <BrainCircuit size={16} className="text-accent" />
                <span>{m.goal}</span>
              </div>
              <button 
                className="delete-icon-btn" 
                title="Delete memory entry"
                onClick={() => deleteMemory(m.id)}
              >
                <Trash2 size={14} />
              </button>
            </div>

            <p className="memory-solution-text">{m.solution_preview}</p>

            <div className="memory-card-footer">
              <div className="memory-tags-tray">
                {m.tags.map((t, idx) => (
                  <span key={idx} className="memory-tag-chip">
                    <Tag size={10} /> {t}
                  </span>
                ))}
              </div>
              <span className="memory-timestamp">
                <Calendar size={11} /> {m.timestamp}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
