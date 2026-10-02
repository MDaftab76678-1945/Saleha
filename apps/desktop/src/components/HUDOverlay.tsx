import React, { useState } from "react";
import { Minimize2, Send } from "lucide-react";
import { sendAgentPrompt } from "../services/api";

interface HUDOverlayProps {
  onClose: () => void;
}

/** A small floating box: one question to the software engineer agent, its real answer below. */
export function HUDOverlay({ onClose }: HUDOverlayProps) {
  const [hudInput, setHudInput] = useState("");
  const [hudLog, setHudLog] = useState("Ask a quick question. The answer comes from Saleha's software engineer agent.");
  const [busy, setBusy] = useState(false);

  const handleSend = async () => {
    const q = hudInput.trim();
    if (!q || busy) return;
    setHudInput("");
    setBusy(true);
    setHudLog(`Asking: ${q}`);
    const res = await sendAgentPrompt(q, { model: localStorage.getItem("saleha_desktop_model") || undefined });
    setHudLog(res.success ? `${res.text}\n\n— ${res.model || "engine"}${res.seconds ? `, ${res.seconds}s` : ""}` : `No answer: ${res.error}`);
    setBusy(false);
  };

  return (
    <div className="hud-overlay-window">
      <div className="hud-top-bar">
        <div className="hud-title-group">
          <span className="hud-pulse" />
          <span className="hud-title">SALEHA HUD</span>
        </div>
        <button className="hud-close-btn" onClick={onClose} title="Close">
          <Minimize2 size={13} />
        </button>
      </div>

      <div className="hud-body-stream">
        <div className="hud-log-text" style={{ whiteSpace: "pre-wrap" }}>{busy ? `${hudLog}\n\nThinking…` : hudLog}</div>
      </div>

      <div className="hud-input-row">
        <input
          type="text"
          className="hud-input-field"
          placeholder="Ask Saleha…"
          value={hudInput}
          onChange={(e) => setHudInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleSend()}
        />
        <button className="hud-send-btn" onClick={handleSend} disabled={busy}>
          <Send size={13} />
        </button>
      </div>
    </div>
  );
}
