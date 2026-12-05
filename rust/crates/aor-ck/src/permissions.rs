//! Capability-based permission kernel enforcing Invariant I-01 and I-05.
//! Default deny. Zero privilege escalation. Task-scoped permissions.

use crate::contracts::{ActionSpec, AgentId, AgentSpec, Capability, PolicyDecision, RiskLevel};
use std::collections::HashMap;

pub struct PermissionKernel {
    agent_registry: HashMap<AgentId, AgentSpec>,
}

impl PermissionKernel {
    pub fn new() -> Self {
        Self {
            agent_registry: HashMap::new(),
        }
    }

    pub fn register_agent(&mut self, spec: AgentSpec) {
        self.agent_registry.insert(spec.agent_id.clone(), spec);
    }

    pub fn authorize(&self, principal_id: &AgentId, action: &ActionSpec) -> PolicyDecision {
        // 1. Identify principal
        let agent = match self.agent_registry.get(principal_id) {
            Some(a) => a,
            None => {
                return PolicyDecision::Deny {
                    reason: format!("Agent '{}' is not registered in permission kernel", principal_id),
                };
            }
        };

        // 2. Privilege Escalation Guard (Invariant I-05)
        // If operation attempts to modify permissions, grant capabilities, or elevate role:
        if action.operation == "grant_capability" || action.operation == "elevate_privilege" {
            return PolicyDecision::Deny {
                reason: "Invariant I-05 violation: Agents cannot grant themselves or others additional privileges".to_string(),
            };
        }

        // 3. Verify all required capabilities are held by principal (Default Deny)
        for req_cap in &action.required_permissions {
            if !agent.capabilities.contains(req_cap) {
                return PolicyDecision::Deny {
                    reason: format!("Principal lacks required capability: {:?}", req_cap),
                };
            }
        }

        // 4. Sandbox requirement for untrusted code execution
        if action.required_permissions.contains(&Capability::ExecuteSandboxedCode) {
            return PolicyDecision::SandboxRequired;
        }

        // 5. Risk-level policy rules
        match action.risk_level {
            RiskLevel::Critical => PolicyDecision::HumanApprovalRequired,
            RiskLevel::High => {
                if action.required_permissions.contains(&Capability::ModifyArchitecture)
                    || action.required_permissions.contains(&Capability::ModifyPersistentKnowledge)
                {
                    PolicyDecision::HumanApprovalRequired
                } else {
                    PolicyDecision::AllowWithLimits {
                        limits: vec!["audit_logged".to_string(), "sandboxed".to_string()],
                    }
                }
            }
            RiskLevel::Medium | RiskLevel::Low => PolicyDecision::Allow,
        }
    }
}
