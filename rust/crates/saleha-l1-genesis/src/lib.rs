pub mod omega_genesis;
pub mod primitives;

pub use omega_genesis::{
    execute_omega_genesis, MultiAssetPool, OmegaGenesisBlock, PufRegistry, TransparentStarkParams,
    VerkleTree, VrfTopology,
};
pub use primitives::{
    AgentState, EncryptedAgentGenesisState, EncryptedValidatorStake, GenesisBlock, SynapticEdge,
    Validator,
};

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_omega_genesis_execution() {
        let block = execute_omega_genesis().unwrap();
        assert_eq!(block.height, 0);
        assert_eq!(block.message, "EX NIHILO. THE AUTONOMOUS CIVILIZATION AWAKENS.");
        assert_ne!(block.verkle_state_root, [0u8; 32]);
    }

    #[test]
    fn test_verkle_root_with_agents() {
        let agents = vec![
            AgentState {
                did: "did:saleha:agent_01".to_string(),
                verkle_commitment: vec![1, 2, 3, 4],
                reputation_score: 0.99,
            },
            AgentState {
                did: "did:saleha:agent_02".to_string(),
                verkle_commitment: vec![5, 6, 7, 8],
                reputation_score: 0.85,
            },
        ];

        let tree = VerkleTree::compute_omega_state_root(&agents);
        assert_ne!(tree.root, [0u8; 32]);
    }
}
