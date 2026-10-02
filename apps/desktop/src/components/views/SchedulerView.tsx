import React, { useState, useEffect } from "react";
import { Clock, Play, Plus, CheckCircle2, XCircle, RotateCw, Trash2, Sparkles } from "lucide-react";
import { addScheduledTask, fetchScheduledTasks, fetchSelfReview, removeScheduledTask, runSelfReviewNow, triggerScheduledTaskNow, SelfReview } from "../../services/api";
import { ScheduledTask } from "../../types";

/** Tasks in the engine's scheduler. "Run" runs one now; `saleha scheduler run-due` runs the due ones. */
export function SchedulerView() {
  const [tasks, setTasks] = useState<ScheduledTask[]>([]);
  const [loadError, setLoadError] = useState("");
  const [loaded, setLoaded] = useState(false);
  const [isAdding, setIsAdding] = useState(false);
  const [taskGoal, setTaskGoal] = useState("");
  const [cronExpr, setCronExpr] = useState("0 9 * * *");
  const [agent, setAgent] = useState("Swarm");
  const [addError, setAddError] = useState("");
  const [running, setRunning] = useState<string | null>(null);
  const [selectedLogs, setSelectedLogs] = useState<string | null>(null);
  const [review, setReview] = useState<SelfReview | null>(null);
  const [reviewBusy, setReviewBusy] = useState(false);
  const [reviewError, setReviewError] = useState("");

  const refreshReview = async () => {
    try { setReview(await fetchSelfReview()); setReviewError(""); }
    catch (err: any) { setReviewError(err.message); }
  };

  useEffect(() => { refreshReview(); }, []);

  const runReview = async () => {
    setReviewBusy(true);
    try { setReview(await runSelfReviewNow()); setReviewError(""); }
    catch (err: any) { setReviewError(err.message); }
    setReviewBusy(false);
  };

  const refreshTasks = async () => {
    try {
      setTasks(await fetchScheduledTasks());
      setLoadError("");
    } catch (err: any) {
      setLoadError(err.message);
    }
    setLoaded(true);
  };

  useEffect(() => { refreshTasks(); }, []);

  const handleCreateTask = async () => {
    if (!taskGoal.trim() || !cronExpr.trim()) return;
    try {
      await addScheduledTask(cronExpr.trim(), taskGoal.trim(), agent.trim() || "Swarm");
      setTaskGoal("");
      setIsAdding(false);
      setAddError("");
      refreshTasks();
    } catch (err: any) {
      setAddError(err.message);
    }
  };

  const triggerManualRun = async (taskId: string) => {
    setRunning(taskId);
    const res = await triggerScheduledTaskNow(taskId);
    setRunning(null);
    setSelectedLogs(res.message);
    refreshTasks();
  };

  return (
    <div className="view-page-container">
      <div className="view-header">
        <div>
          <h2 className="view-title">Scheduled tasks</h2>
          <p className="view-subtitle">
            Goals the agent team runs on a cron schedule. The engine ticks due tasks every minute by itself.
          </p>
        </div>
        <button className="action-btn-primary" onClick={() => setIsAdding(!isAdding)}>
          <Plus size={16} />
          <span>New task</span>
        </button>
      </div>

      <div className="section-card">
        <h3 className="section-title"><Sparkles size={15} /> Saleha self-review</h3>
        <p className="section-desc">
          Every morning Saleha checks the AI market and her own health, and writes proposals.
          She never applies them herself — you approve first.
        </p>
        {reviewError && <div className="table-empty-notice">{reviewError}</div>}
        {!review && !reviewError && <div className="table-empty-notice">No review yet — run the first one.</div>}
        {review && (
          <>
            <p className="slider-hint">Latest: {review.date} · {(review.proposals || []).length} proposal(s)</p>
            {(review.proposals || []).map((p: any, i: number) => (
              <div key={i} className="table-empty-notice" style={{ textAlign: "left" }}>
                <strong>{p.title}</strong><br />
                <span className="text-dim">{p.why}</span>
              </div>
            ))}
            {!(review.proposals || []).length && (
              <div className="table-empty-notice">All quiet — nothing needs you.</div>
            )}
          </>
        )}
        <button className="action-btn-secondary" disabled={reviewBusy} onClick={runReview} style={{ marginTop: 8 }}>
          {reviewBusy ? <RotateCw size={13} className="spinning" /> : <Play size={13} />}
          <span>{reviewBusy ? "Reviewing…" : "Run review now"}</span>
        </button>
      </div>

      {isAdding && (
        <div className="section-card add-memory-box">
          <h3 className="section-title">New scheduled task</h3>
          <div className="editor-form-group">
            <label className="form-label">Goal</label>
            <input type="text" className="form-input" placeholder="e.g. Audit the repository for unsafe eval() calls"
              value={taskGoal} onChange={(e) => setTaskGoal(e.target.value)} />
          </div>
          <div className="editor-params-row">
            <div className="editor-form-group">
              <label className="form-label">Cron expression</label>
              <input type="text" className="form-input" placeholder="0 9 * * *  (every day at 09:00)" value={cronExpr} onChange={(e) => setCronExpr(e.target.value)} />
              <span className="slider-hint">minute hour day month weekday</span>
            </div>
            <div className="editor-form-group">
              <label className="form-label">Agent</label>
              <input type="text" className="form-input" value={agent} onChange={(e) => setAgent(e.target.value)} />
            </div>
          </div>
          {addError && <div className="form-error-text">{addError}</div>}
          <div className="drawer-actions-row">
            <button className="action-btn-subtle" onClick={() => setIsAdding(false)}>Cancel</button>
            <button className="action-btn-primary" onClick={handleCreateTask} disabled={!taskGoal.trim()}>Save</button>
          </div>
        </div>
      )}

      <div className="scheduler-tasks-table">
        <div className="table-header-row">
          <span>Goal</span>
          <span>Schedule</span>
          <span>Last run / next run</span>
          <span>Status</span>
          <span>Actions</span>
        </div>

        {loadError && <div className="table-empty-notice">Could not read the scheduler: {loadError}</div>}
        {loaded && !loadError && tasks.length === 0 && <div className="table-empty-notice">No scheduled tasks yet.</div>}

        {tasks.map((t) => (
          <div key={t.id} className="table-data-row">
            <div className="task-name-col">
              <div className="task-title-text">{t.name}</div>
              {t.command && <code className="task-cmd-code">{t.command}</code>}
            </div>

            <div className="task-cron-col">
              <Clock size={13} />
              <span>{t.cron_expr}</span>
            </div>

            <div className="task-last-run-col">
              <div>{t.last_run || "Never run"}</div>
              <div className="text-dim" style={{ fontSize: 11 }}>next: {t.next_run}</div>
            </div>

            <div className="task-status-col">
              {running === t.id ? <span className="status-spin">Running…</span>
                : t.status === "success" ? <span className="status-badge-online"><CheckCircle2 size={13} /> Succeeded</span>
                  : t.status === "failed" ? <span className="status-badge-offline"><XCircle size={13} /> Failed</span>
                    : <span className="status-badge-idle">Not run yet</span>}
            </div>

            <div className="task-actions-col">
              <button className="action-btn-subtle" onClick={() => triggerManualRun(t.id)} disabled={running !== null} title="Run now">
                {running === t.id ? <RotateCw size={13} className="spinning" /> : <Play size={13} />} Run
              </button>
              <button className="action-btn-subtle" title="Remove this task" disabled={running === t.id}
                onClick={async () => {
                  try { await removeScheduledTask(t.id); } catch (err: any) { setLoadError(err.message); }
                  refreshTasks();
                }}>
                <Trash2 size={13} />
              </button>
            </div>
          </div>
        ))}
      </div>

      {selectedLogs && (
        <div className="tool-terminal-output-box" style={{ marginTop: 24 }}>
          <div className="terminal-header">
            <span>Last run</span>
            <button className="action-btn-subtle" onClick={() => setSelectedLogs(null)}>Close</button>
          </div>
          <pre className="terminal-body-code">{selectedLogs}</pre>
        </div>
      )}
    </div>
  );
}
