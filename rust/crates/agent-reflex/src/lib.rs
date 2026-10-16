pub mod snn_engine;

pub use snn_engine::{
    LIFNeuron, NeuromorphicEngine, NeuromorphicReflex, ReflexState,
};

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn test_neuromorphic_safe_input() {
        let engine = NeuromorphicEngine::new(10);
        // Low intensity inputs (small bytes)
        let input = vec![10u8, 20u8, 15u8, 12u8];
        let state = engine.check_safety_reflex(&input).await.unwrap();
        assert!(state.is_safe, "Low intensity inputs should be safe");
        assert!(state.threat_vector < 0.75);
    }

    #[tokio::test]
    async fn test_neuromorphic_anomalous_burst() {
        let engine = NeuromorphicEngine::new(10);
        // High intensity continuous burst (max bytes)
        let input = vec![255u8; 100];
        let state = engine.check_safety_reflex(&input).await.unwrap();
        // A huge burst causes sustained firing
        assert!(!state.spike_trains.is_empty());
    }

    #[tokio::test]
    async fn test_empty_input_handled_gracefully() {
        let engine = NeuromorphicEngine::new(10);
        let state = engine.check_safety_reflex(&[]).await.unwrap();
        assert!(state.is_safe);
        assert_eq!(state.threat_vector, 0.0);
    }
}
