//! agent-crdt-core crate
//! Conflict-free Replicated Data Type (CRDT) gossip state primitives.

#![allow(dead_code)]

pub mod bare_metal;
pub mod gossip_state;

pub use bare_metal::{
    BareMetalStateConvergenceMatrix, CrdtStateElement, MonotonicTimestamp, STATE_CAPACITY,
};
pub use gossip_state::{GossipNetwork, LwwElementSet};
