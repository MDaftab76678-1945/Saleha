use anyhow::{bail, Result};
use serde::{Deserialize, Serialize};

/// Represents an encrypted gradient submitted by an agent node.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EncryptedGradient {
    pub party_id: String,
    pub ciphertexts: Vec<u64>, // Ring / integer homomorphic ciphertext slots
    pub proof_bytes: Vec<u8>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AggregatedGradient {
    pub sum_ciphertexts: Vec<u64>,
    pub num_parties: usize,
    pub aggregation_hash: [u8; 32],
}

pub trait FheAggregator: Send + Sync {
    fn aggregate_gradients(&self, gradients: &[EncryptedGradient]) -> Result<AggregatedGradient>;
}

pub struct FheAggregatorEngine {
    modulus: u64,
}

impl FheAggregatorEngine {
    pub fn new() -> Self {
        // Standard large prime for modular homomorphic addition
        Self {
            modulus: 0xFFFFFFFF00000001, // 2^64 - 2^32 + 1
        }
    }

    pub fn with_modulus(modulus: u64) -> Self {
        Self { modulus }
    }
}

impl FheAggregator for FheAggregatorEngine {
    fn aggregate_gradients(&self, gradients: &[EncryptedGradient]) -> Result<AggregatedGradient> {
        if gradients.is_empty() {
            bail!("Cannot aggregate an empty gradient list");
        }

        let dim = gradients[0].ciphertexts.len();
        if dim == 0 {
            bail!("Gradient dimension cannot be zero");
        }

        // Validate dimensional consistency across all parties
        for g in gradients {
            if g.ciphertexts.len() != dim {
                bail!("Mismatched gradient dimensions: expected {}, got {}", dim, g.ciphertexts.len());
            }
        }

        // Homomorphic Addition: C_sum = sum(C_i) mod q
        let mut sum_ciphertexts = vec![0u64; dim];
        for g in gradients {
            for i in 0..dim {
                sum_ciphertexts[i] = (sum_ciphertexts[i].wrapping_add(g.ciphertexts[i])) % self.modulus;
            }
        }

        // Compute 32-byte deterministic integrity hash of aggregated state
        let mut hash = [0u8; 32];
        for (i, &val) in sum_ciphertexts.iter().take(32).enumerate() {
            hash[i % 32] ^= (val & 0xFF) as u8;
        }

        Ok(AggregatedGradient {
            sum_ciphertexts,
            num_parties: gradients.len(),
            aggregation_hash: hash,
        })
    }
}
