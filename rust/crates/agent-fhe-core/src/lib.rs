pub mod encrypted_inference;

pub use encrypted_inference::{
    ClientKey, EncryptedPrompt, FHEError, FHEInferenceEngine, FheCiphertext, ServerKey,
};

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_fhe_encryption_and_decryption() {
        let client_key = ClientKey::generate();
        let message = 42u8;

        let ct = FheCiphertext::encrypt(message, &client_key);
        let decrypted = client_key.decrypt(&ct);
        assert_eq!(decrypted, message, "Decrypted plaintext should match original");
    }

    #[test]
    fn test_fhe_homomorphic_addition() {
        let client_key = ClientKey::generate();
        let m1 = 15u8;
        let m2 = 25u8;

        let ct1 = FheCiphertext::encrypt(m1, &client_key);
        let ct2 = FheCiphertext::encrypt(m2, &client_key);

        // Homomorphic sum without decryption
        let ct_sum = ct1.add(&ct2);
        let decrypted_sum = client_key.decrypt(&ct_sum);
        assert_eq!(decrypted_sum, m1 + m2, "Homomorphic sum should equal 40");
    }

    #[test]
    fn test_fhe_inference_engine_pipeline() {
        let client_key = ClientKey::generate();
        let engine = FHEInferenceEngine::new();

        let raw_bytes = vec![65u8, 66u8]; // 'A', 'B'
        let mut ciphertexts = Vec::new();
        for &b in &raw_bytes {
            ciphertexts.push(FheCiphertext::encrypt(b, &client_key).serialize());
        }

        let prompt = EncryptedPrompt {
            ciphertexts,
            nonce: 1001,
        };

        let processed = engine.process_encrypted_prompt(&prompt).unwrap();
        assert_eq!(processed.len(), 2);

        // Decrypt results: each was shifted by +1
        let out0 = FheCiphertext::deserialize(&processed[0]).unwrap();
        let out1 = FheCiphertext::deserialize(&processed[1]).unwrap();

        assert_eq!(client_key.decrypt(&out0), 66u8); // 'A' + 1 = 'B'
        assert_eq!(client_key.decrypt(&out1), 67u8); // 'B' + 1 = 'C'
    }
}
