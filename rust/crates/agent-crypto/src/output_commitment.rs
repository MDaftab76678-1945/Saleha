//! Domain-separated commitment to a byte blob (typically one model run's
//! output), for integrity of a stored output.
//!
//! `commit` is SHA3-256 over a fixed prefix and the output; `verify`
//! recomputes and compares. This binds bytes you already hold: it hides
//! nothing and proves nothing about how the output was produced -- it is
//! NOT a zero-knowledge proof and NOT a STARK. This module replaces
//! `zkml_prover.rs`, whose "proof" was exactly one SHA3-256 hash compared
//! for equality while its type claimed to be a STARK zkML prover (see the
//! D3-fix entry in NOTEBOOK_IMPORT.md).

use sha3::{Digest, Sha3_256};

const COMMITMENT_PREFIX: &[u8] = b"SALEHA_OUTPUT_COMMITMENT_V1";

pub struct ModelOutputCommitment;

impl ModelOutputCommitment {
    /// Commit to an output. Deterministic: the same bytes always commit to
    /// the same value.
    pub fn commit(output: &[u8]) -> Vec<u8> {
        let mut hasher = Sha3_256::new();
        hasher.update(COMMITMENT_PREFIX);
        hasher.update(output);
        hasher.finalize().to_vec()
    }

    /// True only if `commitment` is the commitment of exactly these bytes.
    pub fn verify(output: &[u8], commitment: &[u8]) -> bool {
        Self::commit(output) == commitment
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn committing_is_deterministic() {
        let out = b"inference_vector_12345";
        assert_eq!(
            ModelOutputCommitment::commit(out),
            ModelOutputCommitment::commit(out)
        );
    }

    #[test]
    fn verify_accepts_the_real_output_and_rejects_changed_bytes() {
        let output = b"inference_vector_12345";
        let commitment = ModelOutputCommitment::commit(output);
        assert!(ModelOutputCommitment::verify(output, &commitment));
        assert!(!ModelOutputCommitment::verify(
            b"inference_vector_12346",
            &commitment
        ));
        assert!(!ModelOutputCommitment::verify(output, &[0u8; 32]));
    }

    #[test]
    fn different_outputs_commit_differently() {
        assert_ne!(
            ModelOutputCommitment::commit(b"output_a"),
            ModelOutputCommitment::commit(b"output_b")
        );
    }

    #[test]
    fn the_prefix_is_part_of_the_binding() {
        // A bare SHA3 of the output must not collide with the commitment:
        // the domain-separation prefix is what keeps them apart.
        let output = b"same_bytes";
        let mut bare = Sha3_256::new();
        bare.update(output);
        let bare: Vec<u8> = bare.finalize().to_vec();
        assert_ne!(ModelOutputCommitment::commit(output), bare);
    }
}
