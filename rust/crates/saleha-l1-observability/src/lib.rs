pub mod zk_metrics;

pub use zk_metrics::{ZkMetricProof, ZkObservabilityEngine};

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn test_prove_total_supply() {
        let engine = ZkObservabilityEngine::new();
        let encrypted_balances = vec![vec![1, 2, 3], vec![4, 5, 6]];
        let proof = engine.prove_total_supply(&encrypted_balances, 1_000_000).await.unwrap();

        assert_eq!(proof.metric_name, "total_nex_supply");
        assert!(proof.claim.contains("1000000"));
        assert!(engine.verify_metric_proof(&proof));
    }

    #[tokio::test]
    async fn test_prove_system_health() {
        let engine = ZkObservabilityEngine::new();
        let proof = engine.prove_system_health(2, 10).await.unwrap();

        assert_eq!(proof.metric_name, "system_health");
        assert!(proof.claim.contains("<= 10"));
        assert!(engine.verify_metric_proof(&proof));
    }
}
