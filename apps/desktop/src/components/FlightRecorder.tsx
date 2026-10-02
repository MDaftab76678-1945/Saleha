import React, { useEffect, useState } from "react";
import { Activity, ChevronUp, ChevronDown, CheckCircle2, XCircle, MinusCircle, RotateCw } from "lucide-react";
import { fetchAuditLog } from "../services/api";

interface AuditRecord {
  timestamp?: string;
  code_preview?: string;
  allowed?: boolean;
  reason?: string;
  executed?: boolean;
  success?: boolean | null;
  exit_code?: number | null;
}

/** What a sandbox record says happened. Code that never ran is not a pass. */
function outcome(r: AuditRecord): { label: string; tone: "ok" | "bad" | "dim" } {
  if (r.allowed === false) return { label: "Blocked", tone: "bad" };
  if (!r.executed) return { label: "Did not run", tone: "dim" };
  if (r.success === true) return { label: "Passed", tone: "ok" };
  if (r.success === false) return { label: "Failed", tone: "bad" };
  return { label: "No result", tone: "dim" };
}

/** The engine's sandbox audit log (/api/admin/audit): every piece of code it was asked to run. */
export function FlightRecorder() {
  const [isOpen, setIsOpen] = useState(false);
  const [logs, setLogs] = useState<AuditRecord[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      setLogs(await fetchAuditLog(25));
      setError("");
    } catch (err: any) {
      setError(err.message);
    }
    setLoading(false);
  };

  useEffect(() => {
    if (!isOpen) return;
    load();
    const id = setInterval(load, 15000);
    return () => clearInterval(id);
  }, [isOpen]);

  return (
    <div className={`flight-recorder-drawer ${isOpen ? "open" : "collapsed"}`}>
      <div className="flight-recorder-header" onClick={() => setIsOpen(!isOpen)}>
        <div className="recorder-left-title">
          <Activity size={14} className="text-accent" />
          <span className="recorder-title">Sandbox audit log</span>
          {isOpen && <span className="recorder-badge">{error ? "unavailable" : `${logs.length} recent runs`}</span>}
        </div>

        <div className="recorder-right-actions">
          {isOpen && (
            <button className="icon-action-btn" title="Refresh" onClick={(e) => { e.stopPropagation(); load(); }}>
              <RotateCw size={12} className={loading ? "spinning" : ""} />
            </button>
          )}
          {isOpen ? <ChevronDown size={14} /> : <ChevronUp size={14} />}
        </div>
      </div>

      {isOpen && (
        <div className="flight-recorder-body">
          <div className="recorder-table-header">
            <span>Time</span>
            <span>Result</span>
            <span>Code / reason</span>
            <span>Exit code</span>
            <span></span>
          </div>

          <div className="recorder-logs-scroll">
            {error && <div className="recorder-empty">The audit log could not be read: {error}</div>}
            {!error && logs.length === 0 && !loading && <div className="recorder-empty">No sandbox runs recorded yet.</div>}
            {logs.map((log, i) => {
              const o = outcome(log);
              return (
                <div key={i} className="recorder-log-row">
                  <span className="log-time">{log.timestamp || "—"}</span>
                  <span className={`log-stage-pill tone-${o.tone}`}>
                    {o.tone === "ok" ? <CheckCircle2 size={11} /> : o.tone === "bad" ? <XCircle size={11} /> : <MinusCircle size={11} />} {o.label}
                  </span>
                  <span className="log-details-text" title={log.reason || log.code_preview}>{log.reason || log.code_preview || ""}</span>
                  <span className="log-exit-badge">{log.exit_code ?? "—"}</span>
                  <span className="log-duration"></span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
