pub mod zk_relayer;

pub use zk_relayer::{ZkBridgeMessage, ZkBridgeRelayer};

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn test_generate_and_verify_cross_chain_message() {
        let relayer = ZkBridgeRelayer::new();
        let balance = vec![1, 2, 3, 4];
        let causal_hash = [0x55u8; 32];

        let msg = relayer
            .generate_cross_chain_proof(
                "did:saleha:agent_alpha",
                "0x71C84183204990235b2754e6162F4aeeeBB99CC7",
                &balance,
                &causal_hash,
            )
            .await
            .unwrap();

        assert_eq!(msg.source_agent_did, "did:saleha:agent_alpha");
        assert!(relayer.verify_cross_chain_message(&msg));
    }

    #[test]
    fn test_empty_address_rejected() {
        let relayer = ZkBridgeRelayer::new();
        let bad_msg = ZkBridgeMessage {
            source_agent_did: "did:saleha:agent_alpha".to_string(),
            target_eth_address: "".to_string(),
            encrypted_intent_hash: [0u8; 32],
            zk_proof_of_solvency: vec![0u8; 100],
            zk_proof_of_causal_validity: vec![0u8; 100],
            nonce: 1,
        };
        assert!(!relayer.verify_cross_chain_message(&bad_msg));
    }
}
