"use client";

import React, { useEffect, useState } from "react";
import { EngineStatus, getJSON, Health, StudioConnection } from "./api";
import type { ViewContext } from "./Studio";
import { Badge, Button, Card, ErrorNote, Field, inputStyle, PageHeader, Section, useTheme } from "./ui";

const THEMES: Array<[string, string]> = [["paper", "Paper (light)"], ["graphite", "Graphite (dark)"]];

/** Only settings that change something: where Saleha is, how it looks, which model it uses. */
export function SettingsView({ ctx, back, health, healthError, themeKey, setThemeKey, model, setModel, onConnectionChange, managed }: {
  ctx: ViewContext; back?: () => void; health: Health | null; healthError: string;
  themeKey: string; setThemeKey: (k: string) => void; model: string; setModel: (m: string) => void;
  onConnectionChange?: (c: StudioConnection) => void; managed: boolean;
}) {
  const t = useTheme();
  const [url, setUrl] = useState(ctx.connection.baseUrl);
  const [token, setToken] = useState(ctx.connection.token);
  const [status, setStatus] = useState<EngineStatus | null>(null);
  const [statusError, setStatusError] = useState("");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (!ctx.connected) return;
    getJSON<EngineStatus>(ctx.connection, "/api/desktop/status").then(setStatus).catch((e) => setStatusError(e.message));
  }, [ctx.connected, ctx.connection]);

  const models = status?.llm_status?.models || [];
  const saveConnection = () => {
    onConnectionChange?.({ baseUrl: url.trim().replace(/\/+$/, ""), token: token.trim() });
    setSaved(true);
    setTimeout(() => setSaved(false), 1500);
  };

  return (
    <div>
      <PageHeader title="Settings" onBack={back} />

      <Section title="Connection">
        <Card style={{ padding: 20, display: "flex", flexDirection: "column", gap: 16 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            {health ? <Badge tone="ok">Connected · v{health.version}</Badge> : <Badge tone="bad">Not connected</Badge>}
            {!health && healthError && <span style={{ fontSize: 13, color: t.textDim }}>{healthError}</span>}
          </div>
          {managed ? (
            <div style={{ fontSize: 13.5, color: t.textMain }}>The desktop app starts its own Saleha engine and connects to it for you.</div>
          ) : (
            <>
              <Field label="Saleha address" hint="Where `saleha serve` is running. Default: http://127.0.0.1:8000">
                <input value={url} onChange={(e) => setUrl(e.target.value)} style={inputStyle(t)} />
              </Field>
              <Field label="Access token" hint="`saleha serve` prints it when it starts (or set SALEHA_STUDIO_TOKEN).">
                <input value={token} onChange={(e) => setToken(e.target.value)} type="password" style={inputStyle(t)} />
              </Field>
              <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                <Button variant="primary" onClick={saveConnection}>Save and connect</Button>
                {saved && <span style={{ fontSize: 13, color: t.accentGreen }}>Saved</span>}
              </div>
            </>
          )}
        </Card>
      </Section>

      <Section title="Model">
        <Card style={{ padding: 20, display: "flex", flexDirection: "column", gap: 14 }}>
          {status ? (
            <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
              {status.llm_status.is_running ? <Badge tone="ok">Ollama running</Badge> : <Badge tone="bad">Ollama not running</Badge>}
              <span style={{ fontSize: 13, color: t.textDim }}>{models.length} model(s) installed</span>
            </div>
          ) : statusError ? <ErrorNote message={statusError} /> : null}
          <Field label="Model for agents and fixes" hint="Leave on default to let Saleha choose. Install more with `ollama pull <model>`.">
            <select value={model} onChange={(e) => setModel(e.target.value)} style={inputStyle(t)}>
              <option value="">Saleha's default (qwen2.5-coder:3b for fixes)</option>
              {models.map((m) => <option key={m.name} value={m.name}>{m.name}</option>)}
              {model && !models.some((m) => m.name === model) && <option value={model}>{model}</option>}
            </select>
          </Field>
        </Card>
      </Section>

      <Section title="Appearance">
        <Card style={{ padding: 20 }}>
          <div style={{ display: "flex", gap: 10 }}>
            {THEMES.map(([k, label]) => (
              <Button key={k} variant={themeKey === k ? "primary" : "secondary"} onClick={() => setThemeKey(k)}>{label}</Button>
            ))}
          </div>
        </Card>
      </Section>

      <Section title="About">
        <Card style={{ padding: 20, fontSize: 13.5, color: t.textMain, lineHeight: 1.7 }}>
          <div>Saleha {health ? `v${health.version}` : ""} — open source, MIT licensed.</div>
          <div>
            <a href="https://github.com/MDaftab76678-1945/Saleha" target="_blank" rel="noreferrer" style={{ color: t.accent }}>GitHub</a>
            {" · "}
            <a href="https://github.com/MDaftab76678-1945/Saleha/issues" target="_blank" rel="noreferrer" style={{ color: t.accent }}>Report a problem</a>
          </div>
        </Card>
      </Section>
    </div>
  );
}
