use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AgentConfig {
    pub name: String,
    pub max_memory_mb: u32,
    pub timeout_ms: u64,
    pub enable_pqc_signatures: bool,
}

pub struct AgentBuilder {
    config: AgentConfig,
}

impl AgentBuilder {
    pub fn new(name: &str) -> Self {
        Self {
            config: AgentConfig {
                name: name.to_string(),
                max_memory_mb: 512,
                timeout_ms: 5000,
                enable_pqc_signatures: true,
            },
        }
    }

    pub fn max_memory_mb(mut self, mb: u32) -> Self {
        self.config.max_memory_mb = mb;
        self
    }

    pub fn timeout_ms(mut self, ms: u64) -> Self {
        self.config.timeout_ms = ms;
        self
    }

    pub fn build(self) -> AgentConfig {
        self.config
    }
}
