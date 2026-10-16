use serde::{Serialize, Deserialize};

// A transaction is no longer just a token transfer, but a 'cognitive work'
#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct CognitiveTransaction {
    pub agent_did: String,          // the agent's decentralised identity
    pub nonce: u64,
    pub zkml_proof: Vec<u8>,        // ZK proof of the agent's work
    pub causal_outcome_hash: [u8; 32], // hash of the counterfactual simulation
    pub encrypted_payload: Vec<u8>, // FHE-encrypted data (payment or memory)
    pub gas_limit: u64,             // compute limit
}

// In place of a traditional block, a 'cognitive batch' (DAG node)
#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct CognitiveBlock {
    pub height: u64,
    pub timestamp: u64,
    pub proposer_did: String,       // the agent/validator proposing the block

    // Roots of the 5-layer pipeline (Merkle roots)
    pub zkml_aggregate_proof: Vec<u8>, // aggregate proof of all transactions' ZK proofs
    pub causal_state_root: [u8; 32],   // state root of the causal simulation
    pub fhe_state_root: [u8; 32],      // root of the encrypted world state

    pub transactions: Vec<CognitiveTransaction>,

    // Validator signatures for PoVC consensus
    pub validator_signatures: Vec<Vec<u8>>,
}