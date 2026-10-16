use rand::RngCore;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

const CHAIN_LEN: usize = 16;
const NUM_CHAINS: usize = 32;

/// A Quantum-Resistant Identity for an AI Agent based on Winternitz Hash-Based PQC.
pub struct QuantumIdentity {
    pub agent_id: String,
    private_seeds: Vec<[u8; 32]>,
    public_chains: Vec<[u8; 32]>,
    pub public_key_root: [u8; 32],
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct QuantumSignature {
    pub signature_chains: Vec<Vec<u8>>,
    pub message_hash: Vec<u8>,
}

impl QuantumIdentity {
    /// Generates a new Quantum-Resistant Keypair.
    pub fn generate(agent_id: &str) -> Self {
        let mut rng = rand::thread_rng();
        let mut private_seeds = Vec::with_capacity(NUM_CHAINS);
        let mut public_chains = Vec::with_capacity(NUM_CHAINS);

        for _ in 0..NUM_CHAINS {
            let mut seed = [0u8; 32];
            rng.fill_bytes(&mut seed);
            private_seeds.push(seed);

            // Compute hash chain endpoint H^16(seed)
            let mut chain = seed;
            for _ in 0..CHAIN_LEN {
                let mut hasher = Sha256::new();
                hasher.update(&chain);
                chain = hasher.finalize().into();
            }
            public_chains.push(chain);
        }

        // Public key root is hash of all chain endpoints
        let mut root_hasher = Sha256::new();
        for endpoint in &public_chains {
            root_hasher.update(endpoint);
        }
        let public_key_root = root_hasher.finalize().into();

        Self {
            agent_id: agent_id.to_string(),
            private_seeds,
            public_chains,
            public_key_root,
        }
    }

    pub fn public_key_root(&self) -> [u8; 32] {
        self.public_key_root
    }

    /// Signs a message using hash-based quantum-resistant signature.
    pub fn sign_message(&self, message: &[u8]) -> QuantumSignature {
        let mut hasher = Sha256::new();
        hasher.update(message);
        let msg_digest: [u8; 32] = hasher.finalize().into();

        let mut signature_chains = Vec::with_capacity(NUM_CHAINS);

        for i in 0..NUM_CHAINS {
            // Use 4-bit nibble from digest as the step count (0 to 15)
            let byte_idx = i / 2;
            let nibble = if i % 2 == 0 {
                (msg_digest[byte_idx] >> 4) & 0x0F
            } else {
                msg_digest[byte_idx] & 0x0F
            } as usize;

            let mut cur = self.private_seeds[i];
            for _ in 0..nibble {
                let mut h = Sha256::new();
                h.update(&cur);
                cur = h.finalize().into();
            }
            signature_chains.push(cur.to_vec());
        }

        QuantumSignature {
            signature_chains,
            message_hash: msg_digest.to_vec(),
        }
    }

    /// Verifies a signature against the public key root.
    pub fn verify_signature(
        public_key_bytes: &[u8],
        message: &[u8],
        signature: &QuantumSignature,
    ) -> bool {
        if public_key_bytes.len() != 32 || signature.signature_chains.len() != NUM_CHAINS {
            return false;
        }

        // Verify message hash
        let mut hasher = Sha256::new();
        hasher.update(message);
        let expected_digest: [u8; 32] = hasher.finalize().into();
        if signature.message_hash != expected_digest {
            return false;
        }

        let mut reconstructed_chains = Vec::with_capacity(NUM_CHAINS);

        for i in 0..NUM_CHAINS {
            if signature.signature_chains[i].len() != 32 {
                return false;
            }
            let byte_idx = i / 2;
            let nibble = if i % 2 == 0 {
                (expected_digest[byte_idx] >> 4) & 0x0F
            } else {
                expected_digest[byte_idx] & 0x0F
            } as usize;

            // Complete the remaining (CHAIN_LEN - nibble) hash steps
            let mut cur: [u8; 32] = signature.signature_chains[i].as_slice().try_into().unwrap();
            for _ in nibble..CHAIN_LEN {
                let mut h = Sha256::new();
                h.update(&cur);
                cur = h.finalize().into();
            }
            reconstructed_chains.push(cur);
        }

        // Hash reconstructed endpoints
        let mut root_hasher = Sha256::new();
        for endpoint in &reconstructed_chains {
            root_hasher.update(endpoint);
        }
        let computed_root: [u8; 32] = root_hasher.finalize().into();

        computed_root == public_key_bytes
    }

    pub fn get_public_key_bytes(&self) -> Vec<u8> {
        self.public_key_root.to_vec()
    }

    pub fn get_public_chains(&self) -> &[[u8; 32]] {
        &self.public_chains
    }
}
