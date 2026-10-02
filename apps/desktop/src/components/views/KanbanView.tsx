import React, { useState, useEffect } from "react";
import { Plus, Code2, Play, RotateCw, ChevronDown, ChevronRight, Trash2 } from "lucide-react";
import { KanbanTask } from "../../types";
import { DEFAULT_AGENT_ID, fetchAgentProfiles, sendAgentPrompt } from "../../services/api";
import { Markdown } from "../Markdown";

interface BoardTask extends KanbanTask {
  result?: { ok: boolean; text: string; verified: boolean | null; model: string; at: string };
}

const STORAGE_KEY = "saleha_kanban_tasks";
// Example cards an earlier build seeded into every board; they never came from a real run.
const OLD_SEED_IDS = new Set(["task-101", "task-102", "task-103", "task-104"]);

const COLUMNS: { id: KanbanTask["column"]; label: string; hint: string }[] = [
  { id: "backlog", label: "Backlog", hint: "Not started" },
  { id: "queued", label: "Queued", hint: "Next up" },
  { id: "executing", label: "Running", hint: "An agent is on it" },
  { id: "verifying", label: "Needs review", hint: "Checks failed or did not run" },
  { id: "done", label: "Done", hint: "Answered, checks passed" },
];

function loadTasks(): BoardTask[] {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
    return Array.isArray(saved) ? saved.filter((t: BoardTask) => !OLD_SEED_IDS.has(t.id)) : [];
  } catch {
    return [];
  }
}

/** A board of goals. "Run with agent" sends a card to that Saleha agent and files it by the real result. */
export function KanbanView() {
  const [tasks, setTasks] = useState<BoardTask[]>(loadTasks);
  const [agents, setAgents] = useState<{ id: string; name: string }[]>([]);
  const [isAdding, setIsAdding] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newAgent, setNewAgent] = useState(DEFAULT_AGENT_ID);
  const [newPriority, setNewPriority] = useState<KanbanTask["priority"]>("medium");
  const [runningTaskId, setRunningTaskId] = useState<string | null>(null);
  const [openResult, setOpenResult] = useState<string | null>(null);

  useEffect(() => {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(tasks)); } catch { /* storage full */ }
  }, [tasks]);

  useEffect(() => {
    fetchAgentProfiles().then((list) => setAgents(list.map((a: any) => ({ id: a.id, name: a.name })))).catch(() => setAgents([]));
  }, []);

  const agentName = (id: string) => agents.find((a) => a.id === id)?.name || id;

  const handleCreateTask = () => {
    if (!newTitle.trim()) return;
    const task: BoardTask = {
      id: `task-${Date.now()}`,
      title: newTitle.trim(),
      description: newDesc.trim(),
      column: "backlog",
      assignedPersona: newAgent,
      priority: newPriority,
      createdAt: new Date().toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }),
    };
    setTasks((prev) => [...prev, task]);
    setNewTitle("");
    setNewDesc("");
    setIsAdding(false);
  };

  const patch = (id: string, p: Partial<BoardTask>) => setTasks((prev) => prev.map((t) => (t.id === id ? { ...t, ...p } : t)));
  const moveTask = (id: string, column: KanbanTask["column"]) => patch(id, { column });

  const handleRunTaskWithAgent = async (task: BoardTask) => {
    setRunningTaskId(task.id);
    moveTask(task.id, "executing");
    const res = await sendAgentPrompt(
      task.description ? `${task.title}\n\nDetails:\n${task.description}` : task.title,
      { agent: task.assignedPersona || DEFAULT_AGENT_ID, model: localStorage.getItem("saleha_desktop_model") || undefined }
    );
    patch(task.id, {
      column: !res.success ? "backlog" : res.verified === true ? "done" : "verifying",
      result: { ok: res.success, text: res.success ? res.text : res.error, verified: res.verified, model: res.model, at: new Date().toLocaleString() },
    });
    setOpenResult(task.id);
    setRunningTaskId(null);
  };

  return (
    <div className="view-page-container">
      <div className="view-header">
        <div>
          <h2 className="view-title">Task board</h2>
          <p className="view-subtitle">
            Cards are saved in this app. "Run with agent" sends a card to its Saleha agent: it lands in Done only when the agent's
            answer passed its program checks.
          </p>
        </div>
        <button className="action-btn-primary" onClick={() => setIsAdding(!isAdding)}>
          <Plus size={16} />
          <span>New card</span>
        </button>
      </div>

      {isAdding && (
        <div className="section-card add-memory-box">
          <h3 className="section-title">New card</h3>
          <div className="editor-form-group">
            <label className="form-label">Goal</label>
            <input type="text" className="form-input" placeholder="e.g. Write a function that parses ISO dates, with tests"
              value={newTitle} onChange={(e) => setNewTitle(e.target.value)} autoFocus />
          </div>
          <div className="editor-form-group">
            <label className="form-label">Details (optional)</label>
            <textarea className="form-textarea" rows={3} placeholder="Constraints, examples, files…" value={newDesc} onChange={(e) => setNewDesc(e.target.value)} />
          </div>
          <div className="editor-params-row">
            <div className="editor-form-group">
              <label className="form-label">Agent</label>
              <select className="form-select" value={newAgent} onChange={(e) => setNewAgent(e.target.value)}>
                {(agents.length ? agents : [{ id: DEFAULT_AGENT_ID, name: "Software engineer" }]).map((a) => (
                  <option key={a.id} value={a.id}>{a.name}</option>
                ))}
              </select>
            </div>
            <div className="editor-form-group">
              <label className="form-label">Priority</label>
              <select className="form-select" value={newPriority} onChange={(e) => setNewPriority(e.target.value as KanbanTask["priority"])}>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>
          </div>
          <div className="drawer-actions-row">
            <button className="action-btn-subtle" onClick={() => setIsAdding(false)}>Cancel</button>
            <button className="action-btn-primary" onClick={handleCreateTask} disabled={!newTitle.trim()}>Add card</button>
          </div>
        </div>
      )}

      {tasks.length === 0 && !isAdding && (
        <div className="table-empty-notice">The board is empty. Add a card, then run it with an agent.</div>
      )}

      <div className="kanban-board-grid">
        {COLUMNS.map((col) => {
          const colTasks = tasks.filter((t) => t.column === col.id);
          return (
            <div key={col.id} className="kanban-column">
              <div className="kanban-column-header" title={col.hint}>
                <span className="col-title">{col.label}</span>
                <span className="col-count-badge">{colTasks.length}</span>
              </div>

              <div className="kanban-cards-tray">
                {colTasks.map((t) => (
                  <div key={t.id} className="kanban-card">
                    <div className="card-top">
                      <span className={`priority-tag ${t.priority}`}>{t.priority.toUpperCase()}</span>
                      <span className="card-time">{t.createdAt}</span>
                    </div>

                    <div className="card-title-text">{t.title}</div>
                    {t.description && <p className="card-desc-text">{t.description}</p>}

                    <div className="card-persona-tag">
                      <Code2 size={12} />
                      <span>{agentName(t.assignedPersona)}</span>
                    </div>

                    {t.result && (
                      <div className="card-result">
                        <button className="card-result-toggle" onClick={() => setOpenResult(openResult === t.id ? null : t.id)}>
                          {openResult === t.id ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                          {!t.result.ok ? "No answer" : t.result.verified === true ? "Answer · checks passed" : t.result.verified === false ? "Answer · a check failed" : "Answer · nothing to check"}
                        </button>
                        {openResult === t.id && (
                          <div className="card-result-body">
                            <Markdown text={t.result.text} />
                            <div className="card-time">{t.result.model ? `${t.result.model} · ` : ""}{t.result.at}</div>
                          </div>
                        )}
                      </div>
                    )}

                    <div className="card-actions-bar">
                      <button className="action-btn-subtle card-run-btn" disabled={runningTaskId !== null} onClick={() => handleRunTaskWithAgent(t)}>
                        {runningTaskId === t.id ? <><RotateCw size={11} className="spinning" /><span>Working…</span></> : <><Play size={11} /><span>{t.result ? "Run again" : "Run with agent"}</span></>}
                      </button>

                      <div className="card-move-actions">
                        {col.id !== "backlog" && (
                          <button className="move-btn" title="Move left" onClick={() => {
                            const idx = COLUMNS.findIndex((c) => c.id === col.id);
                            moveTask(t.id, COLUMNS[idx - 1].id);
                          }}>←</button>
                        )}
                        {col.id !== "done" && (
                          <button className="move-btn" title="Move right" onClick={() => {
                            const idx = COLUMNS.findIndex((c) => c.id === col.id);
                            moveTask(t.id, COLUMNS[idx + 1].id);
                          }}>→</button>
                        )}
                        <button className="move-btn" title="Delete card" onClick={() => setTasks((prev) => prev.filter((x) => x.id !== t.id))}>
                          <Trash2 size={11} />
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
