import React, { useState } from "react";
import { 
  Radio, 
  Plus, 
  Power, 
  CheckCircle2, 
  AlertCircle, 
  Bot, 
  Sparkles, 
  FileText, 
  MessageSquare, 
  Play, 
  Pause,
  ExternalLink
} from "lucide-react";
import { BotInstance } from "../../types";

const INITIAL_BOTS: BotInstance[] = [
  {
    id: "bot-01",
    name: "Telegram SRE Sentinel",
    platform: "telegram",
    model: "qwen2.5-coder:3b",
    soulName: "SOUL_SRE_GUARDIAN.md",
    channelOrHandle: "@SalehaOpsBot",
    status: "online",
    tokenMasked: "7489******:AAF***********",
    tasksCompleted: 42,
  },
  {
    id: "bot-02",
    name: "Discord Code Reviewer",
    platform: "discord",
    model: "deepseek-r1:7b",
    soulName: "SOUL_FORMAL_AUDITOR.md",
    channelOrHandle: "#pr-reviews",
    status: "online",
    tokenMasked: "MTE0OT******.Gz****.*********",
    tasksCompleted: 18,
  },
  {
    id: "bot-03",
    name: "Local CI/CD Auto-Healer",
    platform: "local",
    model: "qwen2.5-coder:3b",
    soulName: "SOUL_AUTONOMOUS_CODER.md",
    channelOrHandle: "127.0.0.1:8000/webhook",
    status: "idle",
    tokenMasked: "local-daemon-token",
    tasksCompleted: 94,
  },
];

export function BotModeView() {
  const [bots, setBots] = useState<BotInstance[]>(INITIAL_BOTS);
  const [isCreating, setIsCreating] = useState(false);
  const [newBotName, setNewBotName] = useState("");
  const [newPlatform, setNewPlatform] = useState<BotInstance["platform"]>("telegram");
  const [newModel, setNewModel] = useState("qwen2.5-coder:3b");
  const [newSoul, setNewSoul] = useState("SOUL_AUTONOMOUS_CODER.md");

  const toggleBotStatus = (botId: string) => {
    setBots(prev => prev.map(b => {
      if (b.id !== botId) return b;
      return {
        ...b,
        status: b.status === "online" ? "stopped" : "online"
      };
    }));
  };

  const handleCreateBot = () => {
    if (!newBotName.trim()) return;
    const bot: BotInstance = {
      id: `bot-${Date.now()}`,
      name: newBotName.trim(),
      platform: newPlatform,
      model: newModel,
      soulName: newSoul,
      channelOrHandle: newPlatform === "telegram" ? "@NewAgentBot" : "#general",
      status: "online",
      tokenMasked: "configured",
      tasksCompleted: 0,
    };
    setBots([...bots, bot]);
    setNewBotName("");
    setIsCreating(false);
  };

  return (
    <div className="view-page-container">
      <div className="view-header">
        <div>
          <h2 className="view-title">Bot Mode: Multi-Agent Deployment Hub</h2>
          <p className="view-subtitle">
            Deploy specialized persistent agent bots with dedicated "Soul" personalities to Telegram, Discord, Slack, and CI/CD.
          </p>
        </div>
        <button className="action-btn-primary" onClick={() => setIsCreating(!isCreating)}>
          <Plus size={15} />
          <span>New Bot Instance</span>
        </button>
      </div>

      {isCreating && (
        <div className="section-card add-memory-box">
          <h3 className="section-title">Spawn New Agent Bot Instance</h3>
          <div className="editor-params-row">
            <div className="editor-form-group">
              <label className="form-label">Bot Name</label>
              <input
                type="text"
                className="form-input"
                placeholder="e.g. Nightly Build Auditor"
                value={newBotName}
                onChange={(e) => setNewBotName(e.target.value)}
              />
            </div>
            <div className="editor-form-group">
              <label className="form-label">Deployment Platform</label>
              <select
                className="form-select"
                value={newPlatform}
                onChange={(e) => setNewPlatform(e.target.value as any)}
              >
                <option value="telegram">Telegram Bot</option>
                <option value="discord">Discord Bot</option>
                <option value="slack">Slack Bot</option>
                <option value="local">Local Webhook Loop</option>
              </select>
            </div>
          </div>

          <div className="editor-params-row">
            <div className="editor-form-group">
              <label className="form-label">Inference Engine</label>
              <select
                className="form-select"
                value={newModel}
                onChange={(e) => setNewModel(e.target.value)}
              >
                <option value="qwen2.5-coder:3b">Local Ollama: qwen2.5-coder:3b</option>
                <option value="deepseek-r1:7b">Local Ollama: deepseek-r1:7b</option>
                <option value="gemini-2.0-flash">Cloud: Google Gemini 2.0 Flash</option>
                <option value="claude-3-5-sonnet">Cloud: Anthropic Claude 3.5 Sonnet</option>
              </select>
            </div>
            <div className="editor-form-group">
              <label className="form-label">Soul Personality Contract</label>
              <select
                className="form-select"
                value={newSoul}
                onChange={(e) => setNewSoul(e.target.value)}
              >
                <option value="SOUL_AUTONOMOUS_CODER.md">SOUL_AUTONOMOUS_CODER.md (Surgical, Exit-0)</option>
                <option value="SOUL_FORMAL_AUDITOR.md">SOUL_FORMAL_AUDITOR.md (Mathematical Z3 rigor)</option>
                <option value="SOUL_SRE_GUARDIAN.md">SOUL_SRE_GUARDIAN.md (DevOps watchdog)</option>
              </select>
            </div>
          </div>

          <div className="drawer-actions-row">
            <button className="action-btn-subtle" onClick={() => setIsCreating(false)}>Cancel</button>
            <button className="action-btn-primary" onClick={handleCreateBot}>Spawn Bot</button>
          </div>
        </div>
      )}

      {/* Bots Grid */}
      <div className="gateways-grid">
        {bots.map((b) => (
          <div key={b.id} className="gateway-card">
            <div className="gateway-card-header">
              <div className="gateway-info-group">
                <Bot size={20} className="text-accent" />
                <div>
                  <h3 className="gateway-name">{b.name}</h3>
                  <span className="gateway-protocol">{b.platform.toUpperCase()} • {b.channelOrHandle}</span>
                </div>
              </div>

              <button
                className={`gateway-power-btn ${b.status === "online" ? "connected" : "disconnected"}`}
                onClick={() => toggleBotStatus(b.id)}
              >
                {b.status === "online" ? <Pause size={13} /> : <Play size={13} />}
                <span>{b.status === "online" ? "Running" : "Paused"}</span>
              </button>
            </div>

            <div className="gateway-details-section">
              <div className="gateway-field-row">
                <span className="field-label">Model:</span>
                <code className="token-code">{b.model}</code>
              </div>

              <div className="gateway-field-row">
                <span className="field-label">Soul File:</span>
                <span className="field-value" style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}>
                  {b.soulName}
                </span>
              </div>

              <div className="gateway-field-row">
                <span className="field-label">Completed Tasks:</span>
                <strong style={{ color: "#fff" }}>{b.tasksCompleted} autonomous actions</strong>
              </div>
            </div>

            <div className="gateway-status-bar">
              {b.status === "online" ? (
                <div className="status-connected">
                  <CheckCircle2 size={13} className="text-ok" />
                  <span>Agent polling channel for prompts</span>
                </div>
              ) : (
                <div className="status-disconnected">
                  <AlertCircle size={13} className="text-dim" />
                  <span>Bot paused</span>
                </div>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
