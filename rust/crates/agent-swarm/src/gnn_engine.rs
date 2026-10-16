use crate::{AgentNode, SwarmMorphogenesis, SwarmTopology, SynapticEdge};
use anyhow::Result;
use async_trait::async_trait;

pub struct MorphogeneticEngine {
    available_agents: Vec<AgentNode>,
}

impl MorphogeneticEngine {
    pub fn new(agents: Vec<AgentNode>) -> Self {
        Self { available_agents: agents }
    }
}

#[async_trait]
impl SwarmMorphogenesis for MorphogeneticEngine {
    async fn form_dynamic_topology(&self, task_complexity: f32) -> Result<SwarmTopology> {
        // Decide the number of nodes needed based on complexity
        let required_nodes = ((task_complexity * 10.0) as usize).min(self.available_agents.len());

        // Select the best agents by compute capacity
        let mut selected_agents = self.available_agents.clone();
        selected_agents.sort_by(|a, b| b.compute_capacity.partial_cmp(&a.compute_capacity).unwrap());
        let selected = selected_agents.into_iter().take(required_nodes).collect::<Vec<_>>();

        // Build edges between agents via GNN message passing
        let mut edges = Vec::new();
        for i in 0..selected.len() {
            for j in (i + 1)..selected.len() {
                // A real GNN inference (such as GraphSAGE) will go here.
                // For now a heuristic weight is used.
                let weight = (selected[i].compute_capacity * selected[j].compute_capacity).sqrt();
                edges.push(SynapticEdge {
                    source_did: selected[i].did.clone(),
                    target_did: selected[j].did.clone(),
                    weight,
                });
            }
        }

        Ok(SwarmTopology {
            nodes: selected,
            edges,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn test_morphogenetic_swarm_topology() {
        let agents = vec![
            AgentNode {
                did: "agent-1".to_string(),
                compute_capacity: 0.9,
            },
            AgentNode {
                did: "agent-2".to_string(),
                compute_capacity: 0.8,
            },
            AgentNode {
                did: "agent-3".to_string(),
                compute_capacity: 0.5,
            },
        ];

        let engine = MorphogeneticEngine::new(agents);
        let topology = engine.form_dynamic_topology(0.3).await.unwrap();
        assert_eq!(topology.nodes.len(), 3);
        assert!(!topology.edges.is_empty());
    }
}
