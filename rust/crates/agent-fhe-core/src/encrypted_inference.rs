use rand::RngCore;
use serde::{Deserialize, Serialize};

const LWE_N: usize = 16;
const MODULUS: u64 = 65537; // Fermat prime 2^16 + 1
const DELTA: u64 = MODULUS / 256; // Quantization scaling factor for u8

/// Client Key (Private Secret Vector)
#[derive(Debug, Clone)]
pub struct ClientKey {
    secret_vector: [u64; LWE_N],
}

impl ClientKey {
    pub fn generate() -> Self {
        let mut rng = rand::thread_rng();
        let mut secret = [0u64; LWE_N];
        for s in secret.iter_mut() {
            // Binary or small ternary secret vector
            *s = (rng.next_u32() % 3) as u64; // 0, 1, 2
        }
        Self { secret_vector: secret }
    }

    /// Decrypts a ciphertext byte
    pub fn decrypt(&self, ct: &FheCiphertext) -> u8 {
        let mut dot = 0u64;
        for i in 0..LWE_N {
            dot = (dot + ct.a[i] * self.secret_vector[i]) % MODULUS;
        }
        let noisy_val = (ct.b + MODULUS - dot) % MODULUS;
        // Divide by scaling factor delta with rounding
        let round_half = DELTA / 2;
        let recovered = (noisy_val + round_half) / DELTA;
        (recovered & 0xFF) as u8
    }
}

/// Server Key for Homomorphic Evaluation
#[derive(Debug, Clone)]
pub struct ServerKey {
    pub modulus: u64,
}

/// A pure-Rust LWE Ciphertext: c = (a, b) where b = <a, s> + e + delta * m
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FheCiphertext {
    pub a: [u64; LWE_N],
    pub b: u64,
}

impl FheCiphertext {
    pub fn encrypt(val: u8, client_key: &ClientKey) -> Self {
        let mut rng = rand::thread_rng();
        let mut a = [0u64; LWE_N];
        let mut dot = 0u64;
        for i in 0..LWE_N {
            a[i] = (rng.next_u64()) % MODULUS;
            dot = (dot + a[i] * client_key.secret_vector[i]) % MODULUS;
        }
        let noise = (rng.next_u32() % 3) as u64; // Small noise
        let scaled_m = (val as u64 * DELTA) % MODULUS;
        let b = (dot + noise + scaled_m) % MODULUS;

        Self { a, b }
    }

    /// Homomorphic addition of two ciphertexts: c_sum = c1 + c2
    pub fn add(&self, other: &Self) -> Self {
        let mut a = [0u64; LWE_N];
        for i in 0..LWE_N {
            a[i] = (self.a[i] + other.a[i]) % MODULUS;
        }
        let b = (self.b + other.b) % MODULUS;
        Self { a, b }
    }

    /// Homomorphic scalar multiplication: c_scaled = k * c
    pub fn mul_scalar(&self, scalar: u64) -> Self {
        let mut a = [0u64; LWE_N];
        for i in 0..LWE_N {
            a[i] = (self.a[i] * (scalar % MODULUS)) % MODULUS;
        }
        let b = (self.b * (scalar % MODULUS)) % MODULUS;
        Self { a, b }
    }

    pub fn serialize(&self) -> Vec<u8> {
        bincode::serialize(self).unwrap_or_default()
    }

    pub fn deserialize(bytes: &[u8]) -> Result<Self, FHEError> {
        bincode::deserialize(bytes).map_err(|_| FHEError::DeserializationFailed)
    }
}

/// Represents an encrypted prompt from a user.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EncryptedPrompt {
    pub ciphertexts: Vec<Vec<u8>>, // Serialized FheCiphertext array
    pub nonce: u64,
}

/// The FHE Inference Engine.
/// Operates on encrypted prompts without ever decrypting.
pub struct FHEInferenceEngine {
    pub server_key: ServerKey,
}

impl FHEInferenceEngine {
    pub fn new() -> Self {
        Self {
            server_key: ServerKey { modulus: MODULUS },
        }
    }

    /// Performs homomorphic evaluation on encrypted prompt (e.g. shift/scale inference layer).
    pub fn process_encrypted_prompt(&self, prompt: &EncryptedPrompt) -> Result<Vec<Vec<u8>>, FHEError> {
        let mut results = Vec::new();

        for ct_bytes in &prompt.ciphertexts {
            let ct = FheCiphertext::deserialize(ct_bytes)?;
            // Homomorphically evaluate an encrypted neural transformation: y = (x + 1) mod 256
            // We homomorphically add 1 (represented as scalar shift on b by DELTA)
            let shifted = FheCiphertext {
                a: ct.a,
                b: (ct.b + DELTA) % MODULUS,
            };
            results.push(shifted.serialize());
        }

        Ok(results)
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum FHEError {
    DeserializationFailed,
    ComputationFailed,
}
