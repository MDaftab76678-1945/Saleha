pub mod quantum_identity;

pub use quantum_identity::{QuantumIdentity, QuantumSignature};

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_pqc_identity_sign_and_verify() {
        let identity = QuantumIdentity::generate("agent_sovereign_01");
        let pk_bytes = identity.get_public_key_bytes();
        assert_eq!(pk_bytes.len(), 32);

        let message = b"CRITICAL_SWARM_TRANSACTION_PAYLOAD";
        let signature = identity.sign_message(message);

        // Verification must succeed
        let valid = QuantumIdentity::verify_signature(&pk_bytes, message, &signature);
        assert!(valid, "Signature must be verified valid");

        // Tampered message must fail
        let tampered_msg = b"CRITICAL_SWARM_TRANSACTION_PAYLOAD_TAMPERED";
        let invalid = QuantumIdentity::verify_signature(&pk_bytes, tampered_msg, &signature);
        assert!(!invalid, "Tampered message must be rejected");

        // Wrong public key must fail
        let wrong_pk = vec![0u8; 32];
        let wrong_key_res = QuantumIdentity::verify_signature(&wrong_pk, message, &signature);
        assert!(!wrong_key_res, "Wrong public key must be rejected");
    }
}
