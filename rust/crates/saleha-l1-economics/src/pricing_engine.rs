use anyhow::Result;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ReflexMetric {
    pub spike_counts: Vec<usize>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SwarmTopologyMetric {
    pub node_count: usize,
    pub edge_count: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ZkProofMetric {
    pub proof_bytes_len: usize,
}

pub struct DynamicPricingEngine {
    pub alpha_snn: f64,
    pub beta_gnn: f64,
    pub gamma_zkml: f64,
    pub delta_fhe: f64,
    pub base_gas_price: u64,
}

impl DynamicPricingEngine {
    pub fn new() -> Self {
        Self {
            alpha_snn: 0.01,  // SNN spikes are fast microsecond events
            beta_gnn: 0.50,   // GNN routing is GPU-bound
            gamma_zkml: 5.00, // zkML proving is computationally heavy
            delta_fhe: 10.00, // FHE operations are memory intensive
            base_gas_price: 100,
        }
    }

    pub fn calculate_task_cost(
        &self,
        reflex: &ReflexMetric,
        topology: &SwarmTopologyMetric,
        proof: &ZkProofMetric,
        fhe_ops_count: u64,
    ) -> Result<u64> {
        let snn_load = reflex.spike_counts.iter().sum::<usize>() as f64;
        let gnn_load = (topology.node_count + topology.edge_count) as f64;
        let zkml_load = (proof.proof_bytes_len as f64) / 1024.0;
        let fhe_load = fhe_ops_count as f64;

        let dynamic_cost = (self.alpha_snn * snn_load)
            + (self.beta_gnn * gnn_load)
            + (self.gamma_zkml * zkml_load)
            + (self.delta_fhe * fhe_load);

        let total_ecu_cost = self.base_gas_price + (dynamic_cost.ceil() as u64);
        Ok(total_ecu_cost)
    }

    pub fn apply_reputation_discount(&self, base_cost: u64, psi_score: f32) -> u64 {
        let discount_multiplier = 1.0 - (psi_score * 0.5).min(0.5) as f64;
        (base_cost as f64 * discount_multiplier).ceil() as u64
    }
}
