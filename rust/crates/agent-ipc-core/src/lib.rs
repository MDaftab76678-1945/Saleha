//! agent-ipc-core
//! High-performance, lock-free, zero-copy inter-agent communication primitives.

#![allow(dead_code)]

pub mod ring_buffer;

pub use ring_buffer::{CachePadded, RingBuffer};
