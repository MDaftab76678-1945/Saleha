"use client";

import React, { useState } from "react";
import { BookOpen, Code2, PenLine, ShieldCheck, Wrench } from "lucide-react";
import { Composer, ComposerProps } from "./Composer";
import { FONT, Mark, SERIF, useTheme } from "./ui";

function greeting(): string {
  const h = new Date().getHours();
  if (h < 5) return "Up late? Let's build something";
  if (h < 12) return "Morning, what are we building?";
  if (h < 17) return "Afternoon, what are we building?";
  return "Evening, what are we building?";
}

/** Starting points: each one picks the right mode and agent and starts the sentence. */
const STARTERS: Array<{ label: string; icon: any; mode: "chat" | "fix"; agent?: string; text: string }> = [
  { label: "Write code", icon: Code2, mode: "chat", agent: "agent_programmer", text: "Write a Python function that " },
  { label: "Fix tests", icon: Wrench, mode: "fix", text: "" },
  { label: "Review code", icon: ShieldCheck, mode: "chat", agent: "agent_security_engineer", text: "Review this code for bugs and security problems:\n\n" },
  { label: "Explain", icon: BookOpen, mode: "chat", agent: "agent_software_engineer", text: "Explain simply: " },
  { label: "Plan a feature", icon: PenLine, mode: "chat", agent: "agent_product_manager", text: "Write a short plan with acceptance criteria for " },
];

export function HomeView({ composer, notice }: { composer: ComposerProps; notice?: React.ReactNode }) {
  const t = useTheme();
  const [hover, setHover] = useState(-1);
  const known = new Set(composer.agents.map((a) => a.id));

  return (
    <div style={{ minHeight: "100%", display: "flex", flexDirection: "column", justifyContent: "center", padding: "48px 32px 12vh" }}>
      <div style={{ width: "100%", maxWidth: 800, margin: "0 auto" }}>
        <h1 style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 14, margin: "0 0 30px",
          fontFamily: SERIF, fontWeight: 400, fontSize: 44, letterSpacing: "-0.015em", color: t.text }}>
          <Mark size={40} /> {greeting()}
        </h1>
        {notice && <div style={{ marginBottom: 14 }}>{notice}</div>}
        <Composer {...composer} />
        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "center", gap: 10, marginTop: 20 }}>
          {STARTERS.map((s, i) => (
            <button key={s.label} type="button" onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(-1)}
              onClick={() => {
                composer.setMode(s.mode);
                if (s.agent && known.has(s.agent)) composer.setAgentId(s.agent);
                composer.setValue(s.text);
              }}
              style={{ display: "inline-flex", alignItems: "center", gap: 8, height: 38, padding: "0 14px", borderRadius: 10,
                border: `1px solid ${t.border}`, background: hover === i ? t.hover : "transparent", color: t.text,
                fontFamily: FONT, fontSize: 14.5, cursor: "pointer" }}>
              <s.icon size={16} strokeWidth={1.7} style={{ color: t.textDim }} /> {s.label}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
