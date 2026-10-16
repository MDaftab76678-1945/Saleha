//! agent-zk-core crate
//! Zero-Knowledge Proof of Thought generator and verifier for AI reasoning paths.

#![allow(dead_code)]

pub mod proof_of_thought;

pub use proof_of_thought::{ProofOfThoughtGenerator, ThoughtStep, ZKProofOfThought};
