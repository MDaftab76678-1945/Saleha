pub use agent_causal_core::*;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_causal_reexport() {
        let mut engine = CausalEngine::new();
        engine.add_variable("compute_load", vec![], 0.5);
        let inter = engine.do_intervention("compute_load", 0.9);
        assert_eq!(inter.get("compute_load"), Some(&0.9));
    }
}
