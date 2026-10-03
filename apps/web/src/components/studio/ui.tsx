"use client";

import React, { createContext, useContext, useEffect, useRef, useState } from "react";
import { Check, Copy } from "lucide-react";

/** The studio's colours. Two palettes, light and dark, in the calm style of desktop AI apps. */
export type PaletteMode = "frosted" | "dark" | "light";

export interface Palette {
  id: PaletteMode;
  bg: string;          // main area
  sidebar: string;
  surface: string;     // composer, menus, cards
  bubble: string;      // the user's messages
  hover: string;
  selected: string;
  border: string;
  borderStrong: string;
  text: string;
  textDim: string;
  textFaint: string;
  accent: string;      // primary brand color
  ok: string;
  bad: string;
  warn: string;
  invertBg: string;    // primary button background
  invertFg: string;    // primary button text
  isFrosted?: boolean;
}

export const PALETTES: Record<PaletteMode, Palette> = {
  frosted: {
    id: "frosted",
    bg: "#eef2f8",
    sidebar: "rgba(255, 255, 255, 0.72)",
    surface: "rgba(255, 255, 255, 0.85)",
    bubble: "rgba(255, 255, 255, 0.95)",
    hover: "rgba(37, 99, 235, 0.08)",
    selected: "rgba(37, 99, 235, 0.12)",
    border: "rgba(255, 255, 255, 0.85)",
    borderStrong: "rgba(203, 213, 225, 0.85)",
    text: "#0f172a",
    textDim: "#475569",
    textFaint: "#94a3b8",
    accent: "#2563eb",
    ok: "#10b981",
    bad: "#ef4444",
    warn: "#f59e0b",
    invertBg: "#2563eb",
    invertFg: "#ffffff",
    isFrosted: true,
  },
  dark: {
    id: "dark",
    bg: "#131314",
    sidebar: "#1e1f20",
    surface: "#282a2c",
    bubble: "#2d2f31",
    hover: "#333537",
    selected: "#37393b",
    border: "#3c4043",
    borderStrong: "#5f6368",
    text: "#e3e3e3",
    textDim: "#9aa0a6",
    textFaint: "#5f6368",
    accent: "#8ab4f8",
    ok: "#81c995",
    bad: "#f28b82",
    warn: "#fdd663",
    invertBg: "#8ab4f8",
    invertFg: "#131314",
  },
  light: {
    id: "light",
    bg: "#faf9f5",
    sidebar: "#f3f1ea",
    surface: "#ffffff",
    bubble: "#efece3",
    hover: "#ebe8df",
    selected: "#e4e1d6",
    border: "#e2dfd5",
    borderStrong: "#cdc9bc",
    text: "#1f1e1b",
    textDim: "#6e6b63",
    textFaint: "#9a978e",
    accent: "#2563eb",
    ok: "#1f7a4d",
    bad: "#b4472f",
    warn: "#a86a12",
    invertBg: "#0f172a",
    invertFg: "#ffffff",
  },
};

export const ThemeContext = createContext<Palette>(PALETTES.frosted);
export const useTheme = () => useContext(ThemeContext);

export const FONT = "'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif";
export const SERIF = "'Newsreader', 'Source Serif 4', Georgia, serif";
export const MONO = "'JetBrains Mono', ui-monospace, Consolas, monospace";

/** Saleha's mark: a four-point star. `busy` turns it slowly while Saleha works. */
export function Mark({ size = 28, busy = false }: { size?: number; busy?: boolean }) {
  const t = useTheme();
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden
      style={{ flex: "none", transformOrigin: "50% 50%", animation: busy ? "saleha-turn 2.4s ease-in-out infinite" : undefined }}>
      <path fill={t.accent}
        d="M16 1.5c.9 7.6 3.9 11.6 14.5 14.5C19.9 18.9 16.9 22.9 16 30.5 15.1 22.9 12.1 18.9 1.5 16 12.1 13.1 15.1 9.1 16 1.5Z" />
      <circle cx="25.5" cy="6.5" r="2.2" fill={t.accent} opacity="0.75" />
      <style>{"@keyframes saleha-turn { 0% { transform: rotate(0) scale(1); } 50% { transform: rotate(90deg) scale(.86); } 100% { transform: rotate(180deg) scale(1); } }"}</style>
    </svg>
  );
}

export function IconButton({ children, onClick, title, active, size = 32, style, disabled }: {
  children: React.ReactNode; onClick?: (e: React.MouseEvent) => void; title: string; active?: boolean;
  size?: number; style?: React.CSSProperties; disabled?: boolean;
}) {
  const t = useTheme();
  const [hover, setHover] = useState(false);
  return (
    <button type="button" onClick={onClick} title={title} aria-label={title} disabled={disabled}
      onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}
      style={{ width: size, height: size, flex: "none", borderRadius: 8, border: "none", display: "grid", placeItems: "center",
        background: active ? t.selected : hover && !disabled ? t.hover : "transparent",
        color: disabled ? t.textFaint : active || hover ? t.text : t.textDim, cursor: disabled ? "default" : "pointer", ...style }}>
      {children}
    </button>
  );
}

export function Button({ children, onClick, variant = "secondary", disabled, title, style }: {
  children: React.ReactNode; onClick?: () => void; variant?: "primary" | "secondary" | "ghost";
  disabled?: boolean; title?: string; style?: React.CSSProperties;
}) {
  const t = useTheme();
  const look: React.CSSProperties =
    variant === "primary" ? { background: t.invertBg, color: t.invertFg, border: `1px solid ${t.invertBg}` }
      : variant === "ghost" ? { background: "transparent", color: t.text, border: "1px solid transparent" }
        : { background: "transparent", color: t.text, border: `1px solid ${t.borderStrong}` };
  return (
    <button type="button" onClick={onClick} disabled={disabled} title={title}
      style={{ height: 36, padding: "0 14px", borderRadius: 9, fontSize: 14, fontWeight: 500, fontFamily: FONT,
        display: "inline-flex", alignItems: "center", justifyContent: "center", gap: 8, whiteSpace: "nowrap",
        cursor: disabled ? "not-allowed" : "pointer", opacity: disabled ? 0.5 : 1, ...look, ...style }}>
      {children}
    </button>
  );
}

/** A small floating menu that closes on an outside click or Escape. */
export function Menu({ open, onClose, children, style }: {
  open: boolean; onClose: () => void; children: React.ReactNode; style?: React.CSSProperties;
}) {
  const t = useTheme();
  const ref = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (!open) return;
    const down = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) onClose(); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    const id = setTimeout(() => document.addEventListener("mousedown", down), 0);
    document.addEventListener("keydown", key);
    return () => { clearTimeout(id); document.removeEventListener("mousedown", down); document.removeEventListener("keydown", key); };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div ref={ref} role="menu"
      style={{ position: "absolute", zIndex: 50, minWidth: 220, maxHeight: 360, overflowY: "auto", padding: 6, borderRadius: 12,
        background: t.surface, border: `1px solid ${t.borderStrong}`, boxShadow: "0 12px 32px rgba(0,0,0,0.28)", ...style }}>
      {children}
    </div>
  );
}

export function MenuItem({ children, onClick, active, hint, danger }: {
  children: React.ReactNode; onClick: () => void; active?: boolean; hint?: string; danger?: boolean;
}) {
  const t = useTheme();
  const [hover, setHover] = useState(false);
  return (
    <button type="button" role="menuitem" onClick={onClick} onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}
      style={{ width: "100%", textAlign: "left", display: "flex", alignItems: "center", gap: 10, padding: "8px 10px", borderRadius: 8,
        border: "none", background: hover ? t.hover : "transparent", color: danger ? t.bad : t.text, fontFamily: FONT, fontSize: 14, cursor: "pointer" }}>
      <span style={{ flex: 1, minWidth: 0 }}>
        <span style={{ display: "block", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{children}</span>
        {hint && <span style={{ display: "block", fontSize: 12.5, color: t.textDim, marginTop: 2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{hint}</span>}
      </span>
      {active && <Check size={15} strokeWidth={2} style={{ color: t.accent, flex: "none" }} />}
    </button>
  );
}

export function ErrorNote({ message }: { message: string }) {
  const t = useTheme();
  return (
    <div role="alert" style={{ padding: "11px 14px", borderRadius: 10, border: `1px solid ${t.bad}55`,
      background: `${t.bad}14`, color: t.bad, fontSize: 14, lineHeight: 1.5 }}>
      {message}
    </div>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  const t = useTheme();
  return (
    <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <span style={{ fontSize: 13.5, fontWeight: 600, color: t.text }}>{label}</span>
      {children}
      {hint && <span style={{ fontSize: 12.5, color: t.textDim, lineHeight: 1.5 }}>{hint}</span>}
    </label>
  );
}

export function inputStyle(t: Palette): React.CSSProperties {
  return {
    height: 40, padding: "0 12px", borderRadius: 9, border: `1px solid ${t.borderStrong}`, background: t.surface,
    color: t.text, fontSize: 14, fontFamily: FONT, outline: "none", width: "100%",
  };
}

export function CodeBlock({ code, title, maxHeight = 460 }: { code: string; title?: string; maxHeight?: number }) {
  const t = useTheme();
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(code); setCopied(true); setTimeout(() => setCopied(false), 1400); } catch { /* clipboard blocked */ }
  };
  return (
    <div style={{ border: `1px solid ${t.border}`, borderRadius: 10, overflow: "hidden", background: t.id === "dark" ? "#1b1b1a" : "#f6f4ee", fontFamily: FONT }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "6px 12px",
        borderBottom: `1px solid ${t.border}`, fontSize: 12.5, color: t.textDim }}>
        <span>{title || "code"}</span>
        <button type="button" onClick={copy} style={{ border: "none", background: "transparent", color: t.textDim, cursor: "pointer",
          display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12.5, fontFamily: FONT }}>
          {copied ? <Check size={13} /> : <Copy size={13} />} {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre style={{ margin: 0, padding: "12px 14px", fontFamily: MONO, fontSize: 13, lineHeight: 1.6, color: t.text,
        whiteSpace: "pre-wrap", wordBreak: "break-word", maxHeight, overflow: "auto", fontVariantLigatures: "none" }}>
        {code}
      </pre>
    </div>
  );
}

/** **bold** and `code` inside one line of prose. */
function inline(text: string, t: Palette, key: string): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0, m: RegExpExecArray | null, i = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const tok = m[0];
    out.push(tok.startsWith("**")
      ? <strong key={`${key}b${i++}`} style={{ fontWeight: 600 }}>{tok.slice(2, -2)}</strong>
      : <code key={`${key}c${i++}`} style={{ fontFamily: MONO, fontSize: "0.86em", padding: "1px 5px", borderRadius: 5, background: t.bubble }}>{tok.slice(1, -1)}</code>);
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/** Prose block: headings, lists and paragraphs, in the serif reading face. */
function Prose({ text, t, k }: { text: string; t: Palette; k: string }) {
  const blocks: React.ReactNode[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;
  let para: string[] = [];
  const flushPara = () => {
    if (para.length) blocks.push(<p key={`${k}p${blocks.length}`} style={{ margin: "0 0 14px" }}>{inline(para.join(" "), t, `${k}${blocks.length}`)}</p>);
    para = [];
  };
  const flushList = () => {
    if (!list) return;
    const Tag = list.ordered ? "ol" : "ul";
    blocks.push(
      <Tag key={`${k}l${blocks.length}`} style={{ margin: "0 0 14px", paddingLeft: 26 }}>
        {list.items.map((it, i) => <li key={i} style={{ margin: "4px 0", paddingLeft: 4 }}>{inline(it, t, `${k}li${i}`)}</li>)}
      </Tag>
    );
    list = null;
  };
  for (const raw of text.split("\n")) {
    const line = raw.trimEnd();
    const h = /^(#{1,4})\s+(.*)$/.exec(line);
    const ul = /^\s*[-*•]\s+(.*)$/.exec(line);
    const ol = /^\s*\d+[.)]\s+(.*)$/.exec(line);
    if (!line.trim()) { flushPara(); flushList(); continue; }
    if (h) {
      flushPara(); flushList();
      blocks.push(<div key={`${k}h${blocks.length}`} style={{ fontWeight: 600, fontSize: h[1].length <= 2 ? "1.15em" : "1.04em", margin: "18px 0 8px" }}>{inline(h[2], t, `${k}h`)}</div>);
    } else if (ul || ol) {
      flushPara();
      const ordered = !!ol;
      if (list && list.ordered !== ordered) flushList();
      if (!list) list = { ordered, items: [] };
      list.items.push((ul || ol)![1]);
    } else {
      flushList();
      para.push(line.trim());
    }
  }
  flushPara(); flushList();
  return <>{blocks}</>;
}

/** An answer as it should read: prose in the serif face, fenced code as code blocks. */
export function RichText({ text }: { text: string }) {
  const t = useTheme();
  const parts = text.split(/```([\w+-]*)\n?([\s\S]*?)```/g);
  const out: React.ReactNode[] = [];
  for (let i = 0; i < parts.length; i += 3) {
    if (parts[i] && parts[i].trim()) out.push(<Prose key={`p${i}`} text={parts[i]} t={t} k={`p${i}`} />);
    if (i + 2 < parts.length) {
      out.push(<div key={`c${i}`} style={{ margin: "4px 0 16px" }}><CodeBlock code={parts[i + 2].replace(/\n$/, "")} title={parts[i + 1] || "code"} /></div>);
    }
  }
  return <div style={{ fontFamily: SERIF, fontSize: 17.5, lineHeight: 1.6, color: t.text }}>{out}</div>;
}

export function timeAgo(ts?: number | string): string {
  if (!ts) return "";
  const d = typeof ts === "number" ? new Date(ts) : new Date(ts.replace(" ", "T"));
  if (isNaN(d.getTime())) return String(ts);
  const s = (Date.now() - d.getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 86400 * 7) return `${Math.floor(s / 86400)}d ago`;
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function Modal({
  open,
  onClose,
  title,
  children,
  width = 540,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
  width?: number;
}) {
  const t = useTheme();
  if (!open) return null;

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 9999,
        background: "rgba(0, 0, 0, 0.45)",
        backdropFilter: "blur(6px)",
        display: "grid",
        placeItems: "center",
        padding: 20,
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        style={{
          width: "100%",
          maxWidth: width,
          background: t.isFrosted ? "rgba(255, 255, 255, 0.94)" : t.surface,
          color: t.text,
          border: `1px solid ${t.borderStrong}`,
          borderRadius: 16,
          boxShadow: "0 24px 48px -12px rgba(0,0,0,0.25)",
          padding: 24,
          fontFamily: FONT,
          position: "relative",
          animation: "modalIn 0.18s ease-out",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
          <h3 style={{ margin: 0, fontSize: 18, fontWeight: 600 }}>{title}</h3>
          <button
            onClick={onClose}
            style={{
              background: "none",
              border: "none",
              cursor: "pointer",
              color: t.textDim,
              fontSize: 20,
              padding: "4px 8px",
              borderRadius: 6,
            }}
          >
            ✕
          </button>
        </div>
        {children}
      </div>
      <style>{`
        @keyframes modalIn {
          from { opacity: 0; transform: scale(0.96) translateY(4px); }
          to { opacity: 1; transform: scale(1) translateY(0); }
        }
      `}</style>
    </div>
  );
}

export function ApiKeyModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const t = useTheme();
  const [keys, setKeys] = useState<{ id: string; name: string; key: string; created: number }[]>([]);
  const [newKeyName, setNewKeyName] = useState("");
  const [createdKey, setCreatedKey] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!open) return;
    try {
      const stored = localStorage.getItem("saleha.api_keys");
      if (stored) setKeys(JSON.parse(stored));
      else {
        const initial = [{
          id: "key-1",
          name: "Default Local Studio Key",
          key: "saleha_sk_live_" + Math.random().toString(36).slice(2, 10) + "89ab",
          created: Date.now() - 3600000 * 24,
        }];
        setKeys(initial);
        localStorage.setItem("saleha.api_keys", JSON.stringify(initial));
      }
    } catch {}
  }, [open]);

  const handleCreate = () => {
    const rawSecret = "saleha_sk_live_" + Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
    const item = {
      id: "key-" + Date.now(),
      name: newKeyName.trim() || "New Studio Key",
      key: rawSecret,
      created: Date.now(),
    };
    const updated = [item, ...keys];
    setKeys(updated);
    setCreatedKey(rawSecret);
    setNewKeyName("");
    try { localStorage.setItem("saleha.api_keys", JSON.stringify(updated)); } catch {}
  };

  const copy = (val: string) => {
    navigator.clipboard?.writeText(val);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <Modal open={open} onClose={onClose} title="Saleha API Keys" width={560}>
      <p style={{ margin: "0 0 16px", fontSize: 14, color: t.textDim, lineHeight: 1.5 }}>
        Use Saleha API Keys to authenticate with the local engine or sovereign cloud endpoints using the official SDK or cURL.
      </p>

      {createdKey ? (
        <div style={{ background: t.hover, border: `1px solid ${t.ok}`, padding: 16, borderRadius: 10, marginBottom: 16 }}>
          <div style={{ fontSize: 13, fontWeight: 600, color: t.ok, marginBottom: 6 }}>Key Created Successfully!</div>
          <div style={{ fontSize: 12, color: t.textDim, marginBottom: 8 }}>Copy this key now. For your security, it will not be shown in full again.</div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <input
              readOnly
              value={createdKey}
              style={{
                flex: 1,
                background: t.surface,
                color: t.text,
                border: `1px solid ${t.border}`,
                padding: "8px 12px",
                borderRadius: 6,
                fontFamily: MONO,
                fontSize: 13,
              }}
            />
            <button
              onClick={() => copy(createdKey)}
              style={{
                background: t.accent,
                color: "#fff",
                border: "none",
                borderRadius: 6,
                padding: "8px 14px",
                fontWeight: 600,
                cursor: "pointer",
                fontSize: 13,
              }}
            >
              {copied ? "Copied!" : "Copy Key"}
            </button>
          </div>
          <button
            onClick={() => setCreatedKey(null)}
            style={{
              background: "none",
              border: "none",
              color: t.textDim,
              fontSize: 12,
              marginTop: 10,
              cursor: "pointer",
              textDecoration: "underline",
            }}
          >
            Done
          </button>
        </div>
      ) : (
        <div style={{ display: "flex", gap: 8, marginBottom: 20 }}>
          <input
            placeholder="Key description (e.g. VS Code, CI Bot)"
            value={newKeyName}
            onChange={(e) => setNewKeyName(e.target.value)}
            style={{
              flex: 1,
              background: t.surface,
              color: t.text,
              border: `1px solid ${t.border}`,
              padding: "8px 12px",
              borderRadius: 8,
              fontSize: 14,
            }}
          />
          <button
            onClick={handleCreate}
            style={{
              background: t.accent,
              color: "#fff",
              border: "none",
              borderRadius: 8,
              padding: "0 16px",
              fontWeight: 600,
              fontSize: 13.5,
              cursor: "pointer",
            }}
          >
            + Create API Key
          </button>
        </div>
      )}

      <div style={{ borderTop: `1px solid ${t.border}`, paddingTop: 14 }}>
        <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 10, color: t.text }}>Active Keys</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 220, overflowY: "auto" }}>
          {keys.map((k) => (
            <div
              key={k.id}
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                padding: "10px 12px",
                background: t.hover,
                borderRadius: 8,
                border: `1px solid ${t.border}`,
              }}
            >
              <div>
                <div style={{ fontSize: 13.5, fontWeight: 500 }}>{k.name}</div>
                <div style={{ fontSize: 12, fontFamily: MONO, color: t.textDim }}>
                  {k.key.slice(0, 15)}••••••••{k.key.slice(-4)}
                </div>
              </div>
              <button
                onClick={() => copy(k.key)}
                title="Copy Key"
                style={{
                  background: "transparent",
                  border: `1px solid ${t.border}`,
                  borderRadius: 6,
                  padding: "4px 10px",
                  fontSize: 12,
                  color: t.text,
                  cursor: "pointer",
                }}
              >
                Copy
              </button>
            </div>
          ))}
        </div>
      </div>
      <div style={{ marginTop: 16, fontSize: 12, color: t.textDim, display: "flex", justifyContent: "space-between" }}>
        <span>Rate Limit: 60 RPM · 100,000 TPM</span>
        <span style={{ color: t.ok }}>● 100% Local Sovereign Offline</span>
      </div>
    </Modal>
  );
}

export function GetCodeModal({
  open,
  onClose,
  model = "saleha-coder-v1",
  promptText = "Fix tests and verify mathematical safety invariants",
  temperature = 0.2,
}: {
  open: boolean;
  onClose: () => void;
  model?: string;
  promptText?: string;
  temperature?: number;
}) {
  const t = useTheme();
  const [tab, setTab] = useState<"python" | "curl" | "ts" | "cli">("python");
  const [copied, setCopied] = useState(false);

  const cleanPrompt = (promptText || "Hello Saleha").replace(/"/g, '\\"');

  const snippets = {
    python: `import saleha

client = saleha.Client(api_key="YOUR_SALEHA_API_KEY")

response = client.models.generate_content(
    model="${model}",
    contents="${cleanPrompt}",
    config={"temperature": ${temperature}, "formal_verification": True}
)

print(response.text)
print("Proof Status:", response.verification_receipt)`,
    curl: `curl http://127.0.0.1:8000/api/agents/run \\
  -H "Content-Type: application/json" \\
  -H "X-Saleha-Token: YOUR_SALEHA_API_KEY" \\
  -d '{
    "agent": "agent_software_engineer",
    "task": "${cleanPrompt}",
    "model": "${model}",
    "temperature": ${temperature}
  }'`,
    ts: `import { SalehaClient } from "@saleha/sdk";

const saleha = new SalehaClient({
  apiKey: process.env.SALEHA_API_KEY || "YOUR_KEY",
  baseUrl: "http://127.0.0.1:8000"
});

const result = await saleha.agents.run({
  model: "${model}",
  task: "${cleanPrompt}",
  temperature: ${temperature}
});

console.log(result.content);
console.log("Proof:", result.checks);`,
    cli: `saleha run --model ${model} --temp ${temperature} "${cleanPrompt}"`,
  };

  const copy = () => {
    navigator.clipboard?.writeText(snippets[tab]);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <Modal open={open} onClose={onClose} title="Export Code" width={640}>
      <div style={{ display: "flex", gap: 6, marginBottom: 14 }}>
        {(["python", "curl", "ts", "cli"] as const).map((id) => (
          <button
            key={id}
            onClick={() => setTab(id)}
            style={{
              padding: "6px 14px",
              borderRadius: 6,
              border: "none",
              cursor: "pointer",
              background: tab === id ? t.accent : t.hover,
              color: tab === id ? "#fff" : t.text,
              fontWeight: 500,
              fontSize: 13,
              textTransform: "uppercase",
            }}
          >
            {id === "ts" ? "TypeScript" : id}
          </button>
        ))}
      </div>
      <div style={{ position: "relative" }}>
        <CodeBlock code={snippets[tab]} title={tab} />
        <button
          onClick={copy}
          style={{
            position: "absolute",
            top: 8,
            right: 8,
            background: t.accent,
            color: "#fff",
            border: "none",
            borderRadius: 6,
            padding: "5px 12px",
            fontSize: 12,
            fontWeight: 600,
            cursor: "pointer",
          }}
        >
          {copied ? "Copied!" : "Copy Snippet"}
        </button>
      </div>
    </Modal>
  );
}
