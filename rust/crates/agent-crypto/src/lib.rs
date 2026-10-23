//! agent-crypto crate
//! Cryptographic primitives: a keyed channel cipher, Merkle inclusion
//! proofs, model-output commitments, and the RNS-NTT polynomial kernel.

#![allow(dead_code)]

pub mod channel_cipher;
pub mod merkle_commitment;
pub mod output_commitment;
pub mod rns_ntt;

pub use channel_cipher::SharedKeyCipher;
pub use merkle_commitment::{InclusionProof, MerkleRegistry};
pub use output_commitment::ModelOutputCommitment;
pub use rns_ntt::{
    forward_ntt_channel, montgomery_reduce, mul_wide, RnsChannelContext, RnsPolynomial, N,
    RNS_CHANNELS,
};
