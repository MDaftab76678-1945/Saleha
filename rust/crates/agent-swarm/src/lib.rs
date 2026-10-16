//! agent-swarm crate
//! Morphogenetic GNN Swarm Coordination & Parallel Graph Convolutions.

#![allow(dead_code)]

use anyhow::Result;
use async_trait::async_trait;
use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct AgentNode {
    pub did: String,
    pub compute_capacity: f32,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SynapticEdge {
    pub source_did: String,
    pub target_did: String,
    pub weight: f32,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SwarmTopology {
    pub nodes: Vec<AgentNode>,
    pub edges: Vec<SynapticEdge>,
}

#[async_trait]
pub trait SwarmMorphogenesis: Send + Sync {
    async fn form_dynamic_topology(&self, task_complexity: f32) -> Result<SwarmTopology>;
}

pub mod gnn_engine;
pub mod gnn_parallel;

pub use gnn_engine::MorphogeneticEngine;
pub use gnn_parallel::ParallelGNN;
