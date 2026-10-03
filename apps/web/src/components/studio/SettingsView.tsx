"use client";

import React, { useState } from "react";
import type { EngineStatus, Health, StudioConnection } from "./api";
import { Button, ErrorNote, Field, FONT, inputStyle, SERIF, useTheme } from "./ui";

export type ThemePref = "frosted" | "dark" | "light" | "system";

function Row({ title, children }: { title: string; children: React.ReactNode }) {
  const t = useTheme();
  return (
    <section style={{ display: "grid", gridTemplateColumns: "200px 1fr", gap: 24, padding: "26px 0", borderTop: `1px solid ${t.border}` }}>
      <h2 style={{ margin: 0, fontSize: 15, fontWeight: 600, color: t.text, fontFamily: FONT }}>{title}</h2>
      <div style={{ display: "flex", flexDirection: "column", gap: 14, minWidth: 0 }}>{children}</div>
    </section>
  );
}

/** Only settings that change something: where Saleha is, its model, how it looks, your chats. */
export function SettingsView({ connection, onConnectionChange, managed, health, healthError, status, statusError,
  model, setModel, themePref, setThemePref, chatCount, clearChats }: {
  connection: StudioConnection; onConnectionChange?: (c: StudioConnection) => void; managed: boolean;
  health: Health | null; healthError: string; status: EngineStatus | null; statusError: string;
  model: string; setModel: (m: string) => void; themePref: ThemePref; setThemePref: (p: ThemePref) => void;
  chatCount: number; clearChats: () => void;
}) {
  const t = useTheme();
  const [url, setUrl] = useState(connection.baseUrl);
  const [token, setToken] = useState(connection.token);
  const [saved, setSaved] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);
  const models = status?.llm_status?.models || [];
  const ok = !!health && health.authorized !== false;
  const text: React.CSSProperties = { fontSize: 14.5, color: t.textDim, lineHeight: 1.55, margin: 0 };

  return (
    <div style={{ maxWidth: 860, margin: "0 auto", padding: "56px 40px 64px", fontFamily: FONT }}>
      <h1 style={{ margin: "0 0 30px", fontFamily: SERIF, fontWeight: 400, fontSize: 36, color: t.text }}>Settings</h1>

      <Row title="Connection">
        <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 14.5, color: t.text }}>
          <span style={{ width: 8, height: 8, borderRadius: "50%", background: ok ? t.ok : t.bad }} />
          {ok ? `Connected to Saleha v${health!.version}` : health ? "Saleha is running but did not accept this connection" : "Not connected"}
        </div>
        {!health && healthError && <p style={text}>{healthError}</p>}
        {managed ? (
          <p style={text}>The desktop app starts its own Saleha engine on this computer and connects to it for you.</p>
        ) : (
          <>
            <p style={text}>On this computer the studio connects by itself. To use a Saleha on another machine, enter its address and the token `saleha serve` prints.</p>
            <Field label="Saleha address">
              <input value={url} onChange={(e) => setUrl(e.target.value)} style={inputStyle(t)} />
            </Field>
            <Field label="Access token" hint="Leave empty on this computer.">
              <input value={token} onChange={(e) => setToken(e.target.value)} type="password" style={inputStyle(t)} />
            </Field>
            <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
              <Button variant="primary" onClick={() => {
                onConnectionChange?.({ baseUrl: url.trim().replace(/\/+$/, ""), token: token.trim() });
                setSaved(true); setTimeout(() => setSaved(false), 1500);
              }}>Save and connect</Button>
              {saved && <span style={{ fontSize: 13.5, color: t.ok }}>Saved</span>}
            </div>
          </>
        )}
      </Row>

      <Row title="Model">
        {status ? (
          <p style={text}>{status.llm_status.is_running ? `Ollama is running with ${models.length} model(s) installed.` : "Ollama is not running. Start it so agents can answer."}</p>
        ) : statusError ? <ErrorNote message={statusError} /> : <p style={text}>Checking the local models…</p>}
        <Field label="Default model for chats and fixes" hint="Auto lets Saleha pick. Install more with `ollama pull <model>`.">
          <select value={model} onChange={(e) => setModel(e.target.value)} style={inputStyle(t)}>
            <option value="">Auto</option>
            {models.map((m) => <option key={m.name} value={m.name}>{m.name}</option>)}
            {model && !models.some((m) => m.name === model) && <option value={model}>{model}</option>}
          </select>
        </Field>
      </Row>

      <Row title="Appearance">
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {([["frosted", "Frosted Ice (Studio Design)"], ["dark", "Dark Obsidian"], ["light", "Classic Light"], ["system", "Match System"]] as Array<[ThemePref, string]>).map(([k, label]) => (
            <Button key={k} variant={themePref === k ? "primary" : "secondary"} onClick={() => setThemePref(k)}>{label}</Button>
          ))}
        </div>
      </Row>

      <Row title="Chats">
        <p style={text}>{chatCount} chat(s) are kept in this {managed ? "app" : "browser"} only. Nothing is sent anywhere else.</p>
        <div>
          {confirmClear ? (
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <span style={{ fontSize: 14, color: t.text }}>Delete all chats?</span>
              <Button onClick={() => { clearChats(); setConfirmClear(false); }} style={{ color: t.bad, borderColor: t.bad }}>Delete all</Button>
              <Button variant="ghost" onClick={() => setConfirmClear(false)}>Cancel</Button>
            </div>
          ) : (
            <Button onClick={() => setConfirmClear(true)} disabled={!chatCount}>Delete all chats</Button>
          )}
        </div>
      </Row>

      <Row title="About">
        <p style={text}>Saleha {health ? `v${health.version}` : ""}. Open source, MIT licensed. Runs on your computer with local models.</p>
        <p style={{ ...text, display: "flex", gap: 14 }}>
          <a href="https://github.com/MDaftab76678-1945/Saleha" target="_blank" rel="noreferrer" style={{ color: t.accent }}>GitHub</a>
          <a href="https://github.com/MDaftab76678-1945/Saleha/issues" target="_blank" rel="noreferrer" style={{ color: t.accent }}>Report a problem</a>
        </p>
      </Row>
    </div>
  );
}
