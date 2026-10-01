"use client";

import React, { createContext, useContext, useState } from "react";
import { THEME_PRESETS, ThemeTokens } from "@saleha/ui";
import { ArrowLeft, Check, Copy, Loader2 } from "lucide-react";

export const ThemeContext = createContext<ThemeTokens>(THEME_PRESETS.paper);
export const useTheme = () => useContext(ThemeContext);

export const FONT = "'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif";
export const SERIF = "'Newsreader', Georgia, serif";
export const MONO = "'JetBrains Mono', ui-monospace, Consolas, monospace";

export function PageHeader({ title, subtitle, onBack, actions }: {
  title: string; subtitle?: string; onBack?: () => void; actions?: React.ReactNode;
}) {
  const t = useTheme();
  return (
    <div style={{ display: "flex", alignItems: "flex-start", gap: 14, marginBottom: 28 }}>
      {onBack && (
        <button onClick={onBack} title="Back" aria-label="Back"
          style={{ marginTop: 4, width: 34, height: 34, flex: "none", borderRadius: 9, border: `1px solid ${t.borderSubtle}`,
            background: t.bgSurface, color: t.textBright, display: "grid", placeItems: "center", cursor: "pointer" }}>
          <ArrowLeft size={16} strokeWidth={1.8} />
        </button>
      )}
      <div style={{ flex: 1, minWidth: 0 }}>
        <h1 style={{ margin: 0, fontSize: 26, fontWeight: 600, letterSpacing: "-0.02em", color: t.textBright }}>{title}</h1>
        {subtitle && <p style={{ margin: "6px 0 0", fontSize: 14.5, color: t.textDim, maxWidth: 680, lineHeight: 1.5 }}>{subtitle}</p>}
      </div>
      {actions && <div style={{ display: "flex", gap: 8, flex: "none" }}>{actions}</div>}
    </div>
  );
}

export function Button({ children, onClick, variant = "secondary", disabled, type = "button", title, style }: {
  children: React.ReactNode; onClick?: () => void; variant?: "primary" | "secondary" | "ghost";
  disabled?: boolean; type?: "button" | "submit"; title?: string; style?: React.CSSProperties;
}) {
  const t = useTheme();
  const base: React.CSSProperties = {
    height: 38, padding: "0 16px", borderRadius: 9, fontSize: 14, fontWeight: 500, fontFamily: FONT,
    display: "inline-flex", alignItems: "center", justifyContent: "center", gap: 8,
    cursor: disabled ? "not-allowed" : "pointer", opacity: disabled ? 0.5 : 1, whiteSpace: "nowrap",
    border: "1px solid transparent",
  };
  const look: React.CSSProperties =
    variant === "primary" ? { background: t.textBright, color: t.bgBase }
      : variant === "ghost" ? { background: "transparent", color: t.textMain }
        : { background: t.bgSurface, color: t.textBright, borderColor: t.borderSubtle };
  return (
    <button type={type} onClick={onClick} disabled={disabled} title={title} style={{ ...base, ...look, ...style }}>
      {children}
    </button>
  );
}

export function Card({ children, style, onClick }: { children: React.ReactNode; style?: React.CSSProperties; onClick?: () => void }) {
  const t = useTheme();
  return (
    <div onClick={onClick}
      style={{ background: t.bgSurface, border: `1px solid ${t.borderSubtle}`, borderRadius: 14,
        cursor: onClick ? "pointer" : "default", ...style }}>
      {children}
    </div>
  );
}

export function Badge({ tone = "neutral", children }: { tone?: "ok" | "bad" | "warn" | "neutral"; children: React.ReactNode }) {
  const t = useTheme();
  const color = tone === "ok" ? t.accentGreen : tone === "bad" ? t.accentRed : tone === "warn" ? t.accentAmber : t.textDim;
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "3px 10px", borderRadius: 999,
      fontSize: 12, fontWeight: 600, color, border: `1px solid ${t.borderSubtle}`, background: t.bgElevated, letterSpacing: "0.01em" }}>
      <span style={{ width: 6, height: 6, borderRadius: "50%", background: color }} />
      {children}
    </span>
  );
}

export function Spinner({ label }: { label?: string }) {
  const t = useTheme();
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 8, color: t.textDim, fontSize: 14 }}>
      <Loader2 size={16} strokeWidth={2} style={{ animation: "saleha-spin 0.9s linear infinite" }} />
      {label}
      <style>{"@keyframes saleha-spin { to { transform: rotate(360deg); } }"}</style>
    </span>
  );
}

export function Empty({ title, hint }: { title: string; hint?: string }) {
  const t = useTheme();
  return (
    <div style={{ padding: "40px 20px", textAlign: "center", color: t.textDim, border: `1px dashed ${t.borderSubtle}`, borderRadius: 14 }}>
      <div style={{ fontSize: 15, fontWeight: 600, color: t.textMain }}>{title}</div>
      {hint && <div style={{ fontSize: 13.5, marginTop: 6 }}>{hint}</div>}
    </div>
  );
}

export function ErrorNote({ message }: { message: string }) {
  const t = useTheme();
  return (
    <div role="alert" style={{ padding: "12px 14px", borderRadius: 10, border: `1px solid ${t.accentRed}55`,
      background: `${t.accentRed}12`, color: t.accentRed, fontSize: 14, lineHeight: 1.5 }}>
      {message}
    </div>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  const t = useTheme();
  return (
    <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <span style={{ fontSize: 13, fontWeight: 600, color: t.textBright }}>{label}</span>
      {children}
      {hint && <span style={{ fontSize: 12.5, color: t.textDim }}>{hint}</span>}
    </label>
  );
}

export function inputStyle(t: ThemeTokens): React.CSSProperties {
  return {
    height: 40, padding: "0 12px", borderRadius: 9, border: `1px solid ${t.borderSubtle}`, background: t.bgSurface,
    color: t.textBright, fontSize: 14, fontFamily: FONT, outline: "none", width: "100%",
  };
}

export function CodeBlock({ code, title, maxHeight = 420 }: { code: string; title?: string; maxHeight?: number }) {
  const t = useTheme();
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(code); setCopied(true); setTimeout(() => setCopied(false), 1400); } catch { /* ignore */ }
  };
  return (
    <div style={{ border: `1px solid ${t.borderSubtle}`, borderRadius: 12, overflow: "hidden", background: t.bgSurface }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "8px 12px",
        borderBottom: `1px solid ${t.borderSubtle}`, background: t.bgElevated, fontSize: 12.5, color: t.textDim }}>
        <span>{title || "Output"}</span>
        <button onClick={copy} style={{ border: "none", background: "transparent", color: t.textMain, cursor: "pointer",
          display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12.5, fontFamily: FONT }}>
          {copied ? <Check size={13} /> : <Copy size={13} />} {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre style={{ margin: 0, padding: "12px 14px", fontFamily: MONO, fontSize: 12.5, lineHeight: 1.65, color: t.textBright,
        whiteSpace: "pre-wrap", wordBreak: "break-word", maxHeight, overflow: "auto", fontVariantLigatures: "none" }}>
        {code}
      </pre>
    </div>
  );
}

export function Section({ title, children, right }: { title: string; children: React.ReactNode; right?: React.ReactNode }) {
  const t = useTheme();
  return (
    <section style={{ marginTop: 28 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
        <h2 style={{ margin: 0, fontSize: 15, fontWeight: 600, color: t.textBright }}>{title}</h2>
        {right}
      </div>
      {children}
    </section>
  );
}

export function timeAgo(ts?: string): string {
  if (!ts) return "";
  const d = new Date(ts.replace(" ", "T"));
  if (isNaN(d.getTime())) return ts;
  const s = (Date.now() - d.getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 86400 * 7) return `${Math.floor(s / 86400)}d ago`;
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

/** An answer: prose as text, fenced code blocks as code. */
export function RichText({ text }: { text: string }) {
  const t = useTheme();
  const parts = text.split(/```([\w+-]*)\n?([\s\S]*?)```/g);
  const out: React.ReactNode[] = [];
  for (let i = 0; i < parts.length; i += 3) {
    const prose = parts[i];
    if (prose && prose.trim()) {
      out.push(
        <div key={`p${i}`} style={{ whiteSpace: "pre-wrap", fontSize: 15, lineHeight: 1.65, color: t.textBright, margin: "4px 0 12px" }}>
          {prose.trim()}
        </div>
      );
    }
    if (i + 2 < parts.length) {
      out.push(<div key={`c${i}`} style={{ margin: "4px 0 14px" }}><CodeBlock code={parts[i + 2].replace(/\n$/, "")} title={parts[i + 1] || "code"} /></div>);
    }
  }
  return <Card style={{ padding: "16px 18px" }}>{out}</Card>;
}
