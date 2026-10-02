import React, { useState } from "react";
import { Radio, CheckCircle2, AlertCircle, Copy, Webhook } from "lucide-react";
import { getApiBaseUrl, getApiHeaders } from "../../services/api";

const CHAT_GATEWAYS = [
  { id: "telegram", name: "Telegram" },
  { id: "discord", name: "Discord" },
  { id: "slack", name: "Slack" },
];

/** Ways to reach Saleha from outside this window. Only the local HTTP API exists today. */
export function GatewaysView() {
  const [copied, setCopied] = useState("");
  const base = getApiBaseUrl();
  const token = getApiHeaders()["X-Saleha-Token"] || "";

  const copy = (text: string, id: string) => {
    navigator.clipboard.writeText(text);
    setCopied(id);
    setTimeout(() => setCopied(""), 2000);
  };

  const curl = `curl -X POST ${base}/api/agents/run ^
  -H "Content-Type: application/json" ^
  -H "X-Saleha-Token: <token>" ^
  -d "{\\"agent\\": \\"agent_software_engineer\\", \\"task\\": \\"Write a Python function that reverses a string\\"}"`;

  return (
    <div className="view-page-container">
      <div className="view-header">
        <div>
          <h2 className="view-title">Gateways</h2>
          <p className="view-subtitle">Ways to send Saleha work from outside this window.</p>
        </div>
      </div>

      <div className="gateways-grid">
        <div className="gateway-card">
          <div className="gateway-card-header">
            <div className="gateway-info-group">
              <Webhook size={18} className="text-accent" />
              <div>
                <h3 className="gateway-name">Local HTTP API</h3>
                <span className="gateway-protocol">The same API this app uses</span>
              </div>
            </div>
          </div>

          <div className="gateway-details-section">
            <div className="gateway-field-row">
              <span className="field-label">Address</span>
              <div className="field-copy-group">
                <code className="token-code">{base}</code>
                <button className="copy-btn" onClick={() => copy(base, "url")}><Copy size={13} />{copied === "url" ? "Copied" : "Copy"}</button>
              </div>
            </div>
            <div className="gateway-field-row">
              <span className="field-label">Token</span>
              <div className="field-copy-group">
                <code className="token-code">{token ? `${token.slice(0, 4)}••••••••` : "none"}</code>
                {token && <button className="copy-btn" onClick={() => copy(token, "token")}><Copy size={13} />{copied === "token" ? "Copied" : "Copy"}</button>}
              </div>
            </div>
            <pre className="terminal-body-code gateway-snippet">{curl}</pre>
            <span className="slider-hint">
              Listens on this computer only. The desktop app makes a new token each time it starts.
            </span>
          </div>

          <div className="gateway-status-bar">
            <div className="status-connected"><CheckCircle2 size={13} className="text-ok" /><span>Available while the app is open</span></div>
          </div>
        </div>

        {CHAT_GATEWAYS.map((g) => (
          <div key={g.id} className="gateway-card is-unavailable">
            <div className="gateway-card-header">
              <div className="gateway-info-group">
                <Radio size={18} className="text-dim" />
                <div>
                  <h3 className="gateway-name">{g.name}</h3>
                  <span className="gateway-protocol">Chat gateway</span>
                </div>
              </div>
            </div>
            <div className="gateway-details-section">
              <p className="section-desc">Saleha does not have a {g.name} gateway yet, so there is nothing to connect here.</p>
            </div>
            <div className="gateway-status-bar">
              <div className="status-disconnected"><AlertCircle size={13} className="text-dim" /><span>Not built yet</span></div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
