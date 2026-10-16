pub mod pricing_engine;
pub mod synapse_channel;

pub use pricing_engine::{
    DynamicPricingEngine, ReflexMetric, SwarmTopologyMetric, ZkProofMetric,
};
pub use synapse_channel::{SynapseChannelState, SynapseM2MEngine};

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_dynamic_pricing_calculation() {
        let engine = DynamicPricingEngine::new();
        let reflex = ReflexMetric { spike_counts: vec![100, 200] };
        let topology = SwarmTopologyMetric { node_count: 10, edge_count: 20 };
        let proof = ZkProofMetric { proof_bytes_len: 2048 }; // 2 KB -> 2 * 5 = 10 ECU

        let cost = engine.calculate_task_cost(&reflex, &topology, &proof, 5).unwrap();
        // 100 base + (0.01 * 300 = 3) + (0.5 * 30 = 15) + (5 * 2 = 10) + (10 * 5 = 50) = 178
        assert_eq!(cost, 178);

        // Reputation discount of 0.8 -> capped at 50% discount
        let discounted = engine.apply_reputation_discount(cost, 0.8);
        assert_eq!(discounted, 107); // 178 * 0.6 = 106.8 -> ceil = 107
    }

    #[tokio::test]
    async fn test_synapse_channel_payment_and_settlement() {
        let mut engine = SynapseM2MEngine::new();
        let ch_id = engine.open_channel("agent_alpha", "agent_beta", 1000, 500).await.unwrap();

        engine.execute_micro_payment(&ch_id, true, 200).await.unwrap();
        let state = engine.get_channel_state(&ch_id).unwrap();
        assert_eq!(state.balance_a, 800);
        assert_eq!(state.balance_b, 700);

        let (final_a, final_b) = engine.settle_and_close_channel(&ch_id).await.unwrap();
        assert_eq!(final_a, 800);
        assert_eq!(final_b, 700);
    }
}
