use serde::{Deserialize, Serialize};

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct AgentState {
    pub did: String,
    pub verkle_commitment: Vec<u8>,
    pub reputation_score: f32,
}

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct Validator {
    pub did: String,
    pub vrf_private_key: Vec<u8>,
    pub stake_weighted_threshold: u64,
}

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct SynapticEdge {
    pub source_did: String,
    pub target_did: String,
    pub vrf_proof: Vec<u8>,
}

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct GenesisBlock {
    pub height: u64,
    pub timestamp: u64,
    pub message: String,
    pub initial_validators: Vec<EncryptedValidatorStake>,
    pub initial_agent_state: Vec<EncryptedAgentGenesisState>,
    pub dark_state_root: [u8; 32],
}

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct EncryptedValidatorStake {
    pub validator_did: String,
    pub encrypted_nex_stake: Vec<u8>,
    pub bls_public_key: Vec<u8>,
}

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct EncryptedAgentGenesisState {
    pub agent_did: String,
    pub encrypted_nex_balance: Vec<u8>,
    pub initial_psi_reputation: f32,
}
