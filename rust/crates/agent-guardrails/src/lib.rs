//! agent-guardrails crate
//! Enterprise-grade symbolic and neuro-symbolic safety guardrails for agent actions.
//! Covers MITRE ATT&CK-classified cybersecurity rules, threat intelligence IOCs,
//! and neural risk thresholds.

#![allow(dead_code)]

pub mod neuro_symbolic;

pub use neuro_symbolic::{
    AgentAction, GuardrailResult, SafetyRule, SymbolicGuardrail,
    ThreatIntelligenceRegistry, ThreatSeverity,
};
