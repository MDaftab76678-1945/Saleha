use crate::cognitive_state::{SwarmTopology, CausalOutcome};
use anyhow::Result;

pub struct CausalEngine;

impl CausalEngine {
    pub fn new() -> Self { Self }
}

impl super::CausalSimulator for CausalEngine {
    async fn simulate_counterfactuals(&self, topology: &SwarmTopology) -> Result<CausalOutcome> {
        // 1. Observational data (state of the real world)
        let observational_utility = self.calculate_expected_utility(topology, false);

        // 2. Intervention do(action) -- counterfactual simulation.
        // Removing or replacing one edge of the topology shows what happens.
        let mut max_counterfactual_regret = 0.0;
        let mut best_action = "execute_standard".to_string();

        for edge in &topology.edges {
            // "If this edge (connection) fails, what happens?"
            let counterfactual_utility = self.calculate_expected_utility_with_removed_edge(topology, edge);
            let regret = observational_utility - counterfactual_utility;
            
            if regret > max_counterfactual_regret {
                max_counterfactual_regret = regret;
                // If the regret is high, that edge has to be made redundant
                best_action = format!("add_redundancy_for_{}", edge.source_did);
            }
        }

        Ok(CausalOutcome {
            chosen_action: best_action,
            expected_utility: observational_utility,
            counterfactual_regret: max_counterfactual_regret,
            causal_graph_hash: [0u8; 32], // production: SHA256 of the graph
        })
    }
}

impl CausalEngine {
    fn calculate_expected_utility(&self, topology: &SwarmTopology, _is_intervention: bool) -> f32 {
        // Sum of the graph's connectivity and the nodes' capacity
        topology.edges.iter().map(|e| e.weight).sum::<f32>() + 
        topology.nodes.iter().map(|n| n.compute_capacity).sum::<f32>()
    }

    fn calculate_expected_utility_with_removed_edge(&self, topology: &SwarmTopology, target_edge: &SynapticEdge) -> f32 {
        let filtered_edges: Vec<_> = topology.edges.iter()
            .filter(|e| e.source_did != target_edge.source_did || e.target_did != target_edge.target_did)
            .collect();
        
        filtered_edges.iter().map(|e| e.weight).sum::<f32>() + 
        topology.nodes.iter().map(|n| n.compute_capacity).sum::<f32>()
    }
}
