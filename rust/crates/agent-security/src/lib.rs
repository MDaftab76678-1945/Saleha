//! agent-security crate
//! Red-teaming and adversarial robustness testing for swarms and zkML.

#![allow(dead_code)]

#[derive(Clone, Debug, Default)]
pub struct ZkProof {
    pub proof_bytes: Vec<u8>,
}

pub mod red_team_engine;

pub use red_team_engine::RedTeamEngine;
