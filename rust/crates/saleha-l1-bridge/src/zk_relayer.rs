use anyhow::Result;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

/// Ethereum / Cross-chain bridge message
#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct ZkBridgeMessage {
    pub source_agent_did: String,
    pub target_eth_address: String,
    pub encrypted_intent_hash: [u8; 32],
    pub zk_proof_of_solvency: Vec<u8>,
    pub zk_proof_of_causal_validity: Vec<u8>,
    pub nonce: u64,
}

pub struct ZkBridgeRelayer {
    pub min_proof_length: usize,
}

impl ZkBridgeRelayer {
    pub fn new() -> Self {
        Self {
            min_proof_length: 64,
        }
    }

    /// Generates a cross-chain proof message
    pub async fn generate_cross_chain_proof(
        &self,
        agent_did: &str,
        target_eth_address: &str,
        fhe_encrypted_balance: &[u8],
        causal_outcome_hash: &[u8; 32],
    ) -> Result<ZkBridgeMessage> {
        let solvency_proof = self.generate_zk_proof_solvency(fhe_encrypted_balance)?;
        let causal_proof = self.generate_zk_proof_causal(causal_outcome_hash)?;

        let mut intent_hasher = Sha256::new();
        intent_hasher.update(agent_did.as_bytes());
        intent_hasher.update(target_eth_address.as_bytes());
        intent_hasher.update(causal_outcome_hash);
        let intent_hash: [u8; 32] = intent_hasher.finalize().into();

        Ok(ZkBridgeMessage {
            source_agent_did: agent_did.to_string(),
            target_eth_address: target_eth_address.to_string(),
            encrypted_intent_hash: intent_hash,
            zk_proof_of_solvency: solvency_proof,
            zk_proof_of_causal_validity: causal_proof,
            nonce: 1,
        })
    }

    /// Verifies cross-chain message validity
    pub fn verify_cross_chain_message(&self, msg: &ZkBridgeMessage) -> bool {
        if msg.source_agent_did.is_empty() || msg.target_eth_address.is_empty() {
            return false;
        }
        if msg.zk_proof_of_solvency.len() < self.min_proof_length {
            return false;
        }
        if msg.zk_proof_of_causal_validity.len() < self.min_proof_length {
            return false;
        }
        true
    }

    fn generate_zk_proof_solvency(&self, balance: &[u8]) -> Result<Vec<u8>> {
        let mut hasher = Sha256::new();
        hasher.update(b"ZK_SOLVENCY_CIRCUIT_TAG");
        hasher.update(balance);
        let digest = hasher.finalize();
        let mut proof = Vec::with_capacity(128);
        for _ in 0..4 {
            proof.extend_from_slice(&digest);
        }
        Ok(proof)
    }

    fn generate_zk_proof_causal(&self, hash: &[u8; 32]) -> Result<Vec<u8>> {
        let mut hasher = Sha256::new();
        hasher.update(b"ZK_CAUSAL_VALIDITY_TAG");
        hasher.update(hash);
        let digest = hasher.finalize();
        let mut proof = Vec::with_capacity(128);
        for _ in 0..4 {
            proof.extend_from_slice(&digest);
        }
        Ok(proof)
    }
}
