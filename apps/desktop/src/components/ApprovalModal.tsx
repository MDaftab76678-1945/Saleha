import React from "react";
import { 
  AlertTriangle, 
  ShieldAlert, 
  Check, 
  X, 
  Terminal, 
  FileEdit,
  MousePointer
} from "lucide-react";

interface ApprovalModalProps {
  isOpen: boolean;
  actionType: "shell_exec" | "file_write" | "computer_use" | "destructive_cmd";
  toolName: string;
  commandOrTarget: string;
  onApproveOnce: () => void;
  onAlwaysAllowSession: () => void;
  onReject: () => void;
}

export function ApprovalModal({
  isOpen,
  actionType,
  toolName,
  commandOrTarget,
  onApproveOnce,
  onAlwaysAllowSession,
  onReject,
}: ApprovalModalProps) {
  if (!isOpen) return null;

  const getActionIcon = () => {
    switch (actionType) {
      case "computer_use": return <MousePointer size={22} className="text-warning" />;
      case "file_write": return <FileEdit size={22} className="text-accent" />;
      default: return <Terminal size={22} className="text-danger" />;
    }
  };

  return (
    <div className="palette-backdrop-overlay">
      <div className="approval-modal-card">
        <div className="approval-header">
          <div className="approval-icon-box">
            {getActionIcon()}
          </div>
          <div>
            <h3 className="approval-title">Run this command?</h3>
            <span className="approval-sub">{toolName}</span>
          </div>
        </div>

        <p className="approval-desc">
          It runs on your computer through the Saleha engine. Nothing runs until you approve.
        </p>

        <div className="approval-code-box">
          <span className="code-box-label">Command</span>
          <pre className="approval-code-pre">{commandOrTarget}</pre>
        </div>

        <div className="approval-actions-row">
          <button className="action-btn-danger" onClick={onReject}>
            <X size={14} /> Reject
          </button>
          <div className="approval-right-btns">
            <button className="action-btn-secondary" onClick={onAlwaysAllowSession}>
              Allow until I close the app
            </button>
            <button className="action-btn-primary" onClick={onApproveOnce}>
              <Check size={14} /> Run once
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
