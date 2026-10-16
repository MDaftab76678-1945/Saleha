pub mod fhe_engine;

pub use fhe_engine::{AggregatedGradient, EncryptedGradient, FheAggregator, FheAggregatorEngine};

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_homomorphic_gradient_aggregation() {
        let engine = FheAggregatorEngine::new();

        let g1 = EncryptedGradient {
            party_id: "agent_node_1".to_string(),
            ciphertexts: vec![100, 200, 300],
            proof_bytes: vec![],
        };

        let g2 = EncryptedGradient {
            party_id: "agent_node_2".to_string(),
            ciphertexts: vec![50, 150, 250],
            proof_bytes: vec![],
        };

        let res = engine.aggregate_gradients(&[g1, g2]).unwrap();
        assert_eq!(res.num_parties, 2);
        assert_eq!(res.sum_ciphertexts, vec![150, 350, 550]);
    }

    #[test]
    fn test_mismatched_dimension_rejected() {
        let engine = FheAggregatorEngine::new();
        let g1 = EncryptedGradient {
            party_id: "n1".to_string(),
            ciphertexts: vec![1, 2],
            proof_bytes: vec![],
        };
        let g2 = EncryptedGradient {
            party_id: "n2".to_string(),
            ciphertexts: vec![1, 2, 3],
            proof_bytes: vec![],
        };

        let res = engine.aggregate_gradients(&[g1, g2]);
        assert!(res.is_err());
    }
}
