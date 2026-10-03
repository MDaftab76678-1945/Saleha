"use client";

import React, { useState } from "react";
import { useTheme, FONT, MONO } from "./ui";
import { Activity, Bot, CheckCircle2, ChevronRight, Play, Shield, Terminal, Zap } from "lucide-react";

export function SwarmView({ onStartGoal }: { onStartGoal?: (goal: string) => void }) {
  const t = useTheme();
  const [selectedAgent, setSelectedAgent] = useState("coder");
  const [goalInput, setGoalInput] = useState("");

  const glassCard: React.CSSProperties = {
    background: t.isFrosted ? "rgba(255, 255, 255, 0.78)" : t.surface,
    backdropFilter: "blur(16px)",
    border: `1px solid ${t.isFrosted ? "rgba(255, 255, 255, 0.85)" : t.border}`,
    borderRadius: 16,
    padding: 20,
    boxShadow: t.isFrosted
      ? "0 10px 30px -5px rgba(37, 99, 235, 0.06), 0 4px 12px 0 rgba(0, 0, 0, 0.02)"
      : "0 8px 24px -4px rgba(0, 0, 0, 0.3)",
  };

  const agents = [
    {
      id: "planner",
      name: "PlannerAgent",
      role: "Architecture & Task Decomposition",
      icon: Activity,
      color: "#2563eb",
      desc: "Breaks user goals into atomic, dependency-ordered execution steps and pre-evaluates blast radius.",
      model: "qwen3.5:4b",
      tools: ["cpg_slicer", "repo_graph", "dependency_analyzer"],
    },
    {
      id: "coder",
      name: "CoderAgent",
      role: "Surgical AST Code Synthesis",
      icon: Zap,
      color: "#06b6d4",
      desc: "Synthesizes targeted AST edits with strict attention budget (under 150 lines per generation).",
      model: "qwen2.5-coder:3b",
      tools: ["ast_patcher", "grammar_constrained_engine", "read_file"],
    },
    {
      id: "tester",
      name: "TesterAgent",
      role: "Physical Sandbox Verification",
      icon: CheckCircle2,
      color: "#10b981",
      desc: "Executes test runner in process jail and verifies exit code 0 without mock stubs.",
      model: "python:pytest",
      tools: ["sandbox_jail", "pytest_runner", "coverage_inspector"],
    },
    {
      id: "verifier",
      name: "FormalVerifier",
      role: "SMT Mathematical Proof Engine",
      icon: Shield,
      color: "#8b5cf6",
      desc: "Submits pre/post-conditions to Z3 solver to prove zero-division and array bounds safety.",
      model: "z3:smt",
      tools: ["formal_smt_verifier", "z3_prover", "contract_checker"],
    },
  ];

  const current = agents.find((a) => a.id === selectedAgent) || agents[0];

  return (
    <div style={{ padding: "24px 32px", maxWidth: 1380, margin: "0 auto", fontFamily: FONT }}>
      <div style={{ marginBottom: 24 }}>
        <h1 style={{ margin: 0, fontSize: 26, fontWeight: 700, color: t.text, letterSpacing: "-0.5px" }}>
          Autonomous Swarm Topology & Consensus DAG
        </h1>
        <p style={{ margin: "4px 0 0", fontSize: 14, color: t.textDim }}>
          Multi-agent coordination network: heterogeneous model routing, Byzantine consensus, and formal verification gates.
        </p>
      </div>

      {/* Goal Launch Bar */}
      <div style={{ ...glassCard, marginBottom: 24, padding: "14px 20px" }}>
        <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, color: t.accent, fontWeight: 600, fontSize: 14, flex: "none" }}>
            <Bot size={18} /> Swarm Mission:
          </div>
          <input
            placeholder="Assign a goal to the autonomous swarm (e.g. 'Refactor memory store and add Z3 bounds proof')..."
            value={goalInput}
            onChange={(e) => setGoalInput(e.target.value)}
            style={{
              flex: 1,
              background: t.surface,
              color: t.text,
              border: `1px solid ${t.border}`,
              borderRadius: 8,
              padding: "10px 14px",
              fontSize: 14,
            }}
          />
          <button
            onClick={() => onStartGoal && onStartGoal(goalInput)}
            style={{
              background: t.accent,
              color: "#fff",
              border: "none",
              borderRadius: 8,
              padding: "10px 20px",
              fontWeight: 600,
              fontSize: 13.5,
              cursor: "pointer",
              display: "flex",
              alignItems: "center",
              gap: 6,
              flex: "none",
            }}
          >
            <Play size={15} fill="#fff" /> Dispatch Swarm
          </button>
        </div>
      </div>

      {/* Main Grid: Interactive Swarm Network + Agent Inspector */}
      <div style={{ display: "grid", gridTemplateColumns: "1.8fr 1.2fr", gap: 20 }}>
        {/* Interactive Neural Visualizer */}
        <div style={glassCard}>
          <div style={{ fontSize: 16, fontWeight: 600, color: t.text, marginBottom: 16 }}>
            Consensus Pipeline & Routing Matrix
          </div>

          <div
            style={{
              background: t.isFrosted ? "rgba(238, 242, 248, 0.7)" : "rgba(19, 19, 20, 0.7)",
              borderRadius: 14,
              border: `1px solid ${t.border}`,
              padding: 30,
              position: "relative",
            }}
          >
            <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
              {agents.map((ag, i) => {
                const Icon = ag.icon;
                const isSelected = selectedAgent === ag.id;
                return (
                  <div
                    key={ag.id}
                    onClick={() => setSelectedAgent(ag.id)}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 16,
                      padding: "14px 18px",
                      borderRadius: 12,
                      background: isSelected ? t.surface : t.hover,
                      border: `1.5px solid ${isSelected ? ag.color : t.border}`,
                      cursor: "pointer",
                      boxShadow: isSelected ? `0 6px 20px -4px ${ag.color}33` : "none",
                      transition: "all 0.15s ease",
                    }}
                  >
                    <div
                      style={{
                        width: 44,
                        height: 44,
                        borderRadius: 10,
                        background: ag.color,
                        color: "#fff",
                        display: "grid",
                        placeItems: "center",
                        flex: "none",
                      }}
                    >
                      <Icon size={22} />
                    </div>

                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span style={{ fontSize: 15, fontWeight: 600, color: t.text }}>{ag.name}</span>
                        <span style={{ fontSize: 12, fontFamily: MONO, color: t.textDim, padding: "2px 8px", borderRadius: 4, background: t.hover }}>
                          {ag.model}
                        </span>
                      </div>
                      <div style={{ fontSize: 13, color: t.textDim, marginTop: 2 }}>{ag.role}</div>
                    </div>

                    <ChevronRight size={18} color={isSelected ? ag.color : t.textFaint} />
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Selected Agent Inspector */}
        <div style={glassCard}>
          <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 18 }}>
            <div
              style={{
                width: 42,
                height: 42,
                borderRadius: 10,
                background: current.color,
                color: "#fff",
                display: "grid",
                placeItems: "center",
              }}
            >
              <current.icon size={22} />
            </div>
            <div>
              <div style={{ fontSize: 17, fontWeight: 700, color: t.text }}>{current.name}</div>
              <div style={{ fontSize: 13, color: t.textDim }}>{current.role}</div>
            </div>
          </div>

          <p style={{ fontSize: 14, color: t.text, lineHeight: 1.6, marginBottom: 20 }}>
            {current.desc}
          </p>

          <div style={{ borderTop: `1px solid ${t.border}`, paddingTop: 16, marginBottom: 16 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: t.textDim, textTransform: "uppercase", letterSpacing: 1, marginBottom: 10 }}>
              Designated Model
            </div>
            <div style={{ fontSize: 14, fontFamily: MONO, color: t.accent, fontWeight: 600 }}>
              {current.model}
            </div>
          </div>

          <div style={{ borderTop: `1px solid ${t.border}`, paddingTop: 16 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: t.textDim, textTransform: "uppercase", letterSpacing: 1, marginBottom: 10 }}>
              Authorized Tools
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              {current.tools.map((tool, idx) => (
                <span
                  key={idx}
                  style={{
                    fontSize: 12,
                    fontFamily: MONO,
                    padding: "4px 10px",
                    borderRadius: 6,
                    background: t.hover,
                    color: t.text,
                    border: `1px solid ${t.border}`,
                  }}
                >
                  {tool}
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
