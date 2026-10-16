pub mod concept_distiller;

pub use concept_distiller::{ConceptDistiller, ConceptToken};

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_concept_distillation_and_injection() {
        let mut distiller = ConceptDistiller::new(4, 3);
        distiller.set_codebook_entry(0, vec![1.0, 0.0, 0.0]);
        distiller.set_codebook_entry(1, vec![0.0, 1.0, 0.0]);
        distiller.set_codebook_entry(2, vec![0.0, 0.0, 1.0]);
        distiller.set_codebook_entry(3, vec![0.5, 0.5, 0.5]);

        let state = vec![0.05, 0.95, 0.02]; // Very close to entry 1
        let token = distiller.distill_concept(&state, "agent-node-alpha");

        assert_eq!(token.codebook_index, 1);
        assert_eq!(token.creator_agent, "agent-node-alpha");
        assert!(token.concept_id != 0);

        let injected = distiller.inject_concept(&token);
        assert_eq!(injected, vec![0.0, 1.0, 0.0]);
    }
}
