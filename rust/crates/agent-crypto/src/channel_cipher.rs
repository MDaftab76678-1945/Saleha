//! Keyed stream cipher with a MAC -- the balance-blob cipher for the M2M
//! payment channel.
//!
//! Construction: SHAKE-256 over the 32-byte key and an 8-byte counter
//! nonce produces the keystream; a blob is `nonce || value_xor || tag`
//! with `tag = SHA3-256(tag_key || nonce || value_xor)` and
//! `tag_key = SHA3-256(key || "saleha-channel-mac-key")` (encrypt-then-MAC,
//! tag verified in constant time before any plaintext is produced).
//! Keys come from the OS via `getrandom`.
//!
//! What this is NOT: homomorphic encryption. `add` and `subtract` open both
//! operands with the key, combine them in the clear, and re-seal -- the
//! ciphertexts themselves are not addable and the engine holds the key.
//! This module replaces `fhe_machine.rs`, whose "encrypt" returned the
//! plaintext bytes unmodified and whose "homomorphic add" decrypted both
//! sides before adding (see the D3-fix entry in NOTEBOOK_IMPORT.md).
//!
//! Stated limitations: the nonce is a per-instance counter, so one key must
//! never be shared by two cipher instances (nonce reuse would leak the XOR
//! of the plaintexts); this is a SHAKE/SHA3 construction, not AES-GCM or
//! any NIST-standardized AEAD, and it is not post-quantum asymmetric
//! cryptography.

use anyhow::{anyhow, Result};
use sha3::digest::{ExtendableOutput, Update, XofReader};
use sha3::{Digest, Sha3_256, Shake256};

/// nonce (8) || ciphertext (8) || tag (32)
const BLOB_LEN: usize = 48;

pub struct SharedKeyCipher {
    key: [u8; 32],
    tag_key: [u8; 32],
    counter: u64,
}

impl SharedKeyCipher {
    /// Build a cipher with a fresh OS-random key.
    pub fn generate() -> Result<Self> {
        let mut key = [0u8; 32];
        getrandom::getrandom(&mut key).map_err(|err| anyhow!("OS key generation failed: {err}"))?;
        Ok(Self::with_key(key))
    }

    /// Build a cipher from an explicit key (tests, key rotation callers
    /// that manage their own key material).
    pub fn with_key(key: [u8; 32]) -> Self {
        let tag_key: [u8; 32] = Sha3_256::new()
            .chain(key)
            .chain(b"saleha-channel-mac-key")
            .finalize()
            .into();
        Self {
            key,
            tag_key,
            counter: 0,
        }
    }

    /// Seal a value into a 48-byte blob. Each call consumes one counter
    /// nonce, so the same value never produces the same blob twice.
    pub fn seal(&mut self, value: u64) -> Result<Vec<u8>> {
        let nonce = self.counter.to_le_bytes();
        self.counter = self
            .counter
            .checked_add(1)
            .ok_or_else(|| anyhow!("cipher nonce counter exhausted; a fresh key is required"))?;
        let keystream = u64::from_le_bytes(self.keystream(&nonce));
        let ciphertext = (value ^ keystream).to_le_bytes();

        let mut blob = Vec::with_capacity(BLOB_LEN);
        blob.extend_from_slice(&nonce);
        blob.extend_from_slice(&ciphertext);
        blob.extend_from_slice(&self.tag(&nonce, &ciphertext));
        Ok(blob)
    }

    /// Open a sealed blob. Length and MAC are checked before any plaintext
    /// is derived; a tampered blob fails loudly instead of decrypting.
    pub fn open(&self, blob: &[u8]) -> Result<u64> {
        if blob.len() != BLOB_LEN {
            return Err(anyhow!(
                "expected {BLOB_LEN}-byte sealed blob, got {} bytes",
                blob.len()
            ));
        }
        let (nonce, ciphertext, tag) = (&blob[..8], &blob[8..16], &blob[16..]);
        if !ct_eq(&self.tag(nonce, ciphertext), tag) {
            return Err(anyhow!("MAC verification failed: blob was altered"));
        }
        let keystream = u64::from_le_bytes(self.keystream(nonce));
        let mut plain = [0u8; 8];
        plain.copy_from_slice(ciphertext);
        Ok(u64::from_le_bytes(plain) ^ keystream)
    }

    /// Open both operands, add in the clear, re-seal. This is NOT a
    /// homomorphic operation -- it requires the key.
    pub fn add(&mut self, a: &[u8], b: &[u8]) -> Result<Vec<u8>> {
        let sum = self.open(a)?.wrapping_add(self.open(b)?);
        self.seal(sum)
    }

    /// Open both operands, subtract in the clear, re-seal. NOT homomorphic.
    pub fn subtract(&mut self, a: &[u8], b: &[u8]) -> Result<Vec<u8>> {
        let difference = self.open(a)?.wrapping_sub(self.open(b)?);
        self.seal(difference)
    }

    fn keystream(&self, nonce: &[u8]) -> [u8; 8] {
        let mut shake = Shake256::default();
        Update::update(&mut shake, &self.key);
        Update::update(&mut shake, nonce);
        let mut reader = shake.finalize_xof();
        let mut out = [0u8; 8];
        reader.read(&mut out);
        out
    }

    fn tag(&self, nonce: &[u8], ciphertext: &[u8]) -> [u8; 32] {
        Sha3_256::new()
            .chain(self.tag_key)
            .chain(nonce)
            .chain(ciphertext)
            .finalize()
            .into()
    }
}

/// Constant-time byte comparison so tag checking does not branch on the
/// secret-dependent data.
fn ct_eq(a: &[u8], b: &[u8]) -> bool {
    if a.len() != b.len() {
        return false;
    }
    let mut diff = 0u8;
    for (x, y) in a.iter().zip(b.iter()) {
        diff |= x ^ y;
    }
    diff == 0
}

#[cfg(test)]
mod tests {
    use super::*;

    fn cipher() -> SharedKeyCipher {
        SharedKeyCipher::with_key([7u8; 32])
    }

    #[test]
    fn seal_then_open_roundtrips() {
        let mut c = cipher();
        let blob = c.seal(42).expect("seal");
        assert_eq!(c.open(&blob).expect("open"), 42);
    }

    #[test]
    fn the_same_value_seals_differently_every_time() {
        let mut c = cipher();
        let first = c.seal(5).expect("seal");
        let second = c.seal(5).expect("seal");
        assert_ne!(first, second, "counter nonces must prevent blob reuse");
    }

    #[test]
    fn a_different_key_cannot_open_the_blob() {
        let mut c = cipher();
        let blob = c.seal(99).expect("seal");
        let other = SharedKeyCipher::with_key([8u8; 32]);
        assert!(other.open(&blob).is_err());
    }

    #[test]
    fn a_flipped_byte_is_rejected_by_the_mac() {
        let mut c = cipher();
        let blob = c.seal(1234).expect("seal");
        for flip_at in [0usize, 10, 47] {
            let mut tampered = blob.clone();
            tampered[flip_at] ^= 0x01;
            assert!(
                c.open(&tampered).is_err(),
                "byte {flip_at} flipped but the blob still opened"
            );
        }
        assert_eq!(c.open(&blob).expect("untampered blob"), 1234);
    }

    #[test]
    fn wrong_length_blobs_are_rejected() {
        let c = cipher();
        assert!(c.open(&[]).is_err());
        assert!(c.open(&[0u8; 47]).is_err());
        assert!(c.open(&[0u8; 49]).is_err());
    }

    #[test]
    fn add_and_subtract_combine_opened_values() {
        let mut c = cipher();
        let a = c.seal(30).expect("seal");
        let b = c.seal(12).expect("seal");
        let sum = c.add(&a, &b).expect("add");
        assert_eq!(c.open(&sum).expect("open"), 42);
        let back = c.subtract(&sum, &b).expect("subtract");
        assert_eq!(c.open(&back).expect("open"), 30);
    }

    #[test]
    fn counter_exhaustion_fails_instead_of_reusing_a_nonce() {
        let mut c = SharedKeyCipher::with_key([1u8; 32]);
        c.counter = u64::MAX - 1;
        assert!(
            c.seal(1).is_ok(),
            "the last nonce before exhaustion is usable"
        );
        assert!(
            c.seal(1).is_err(),
            "exhaustion must fail loudly, not wrap around to nonce 0"
        );
    }
}
