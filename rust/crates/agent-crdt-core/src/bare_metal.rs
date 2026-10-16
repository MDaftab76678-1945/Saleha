//! Heapless Bare-Metal CRDT State Convergence Engine.
//!
//! Ported directly from NotebookLM "Core Engineering & Technical Implementation"
//! (Source 04: Cryptographic Acceleration, RNS-NTT & Bare-Metal CRDT).
//!
//! Guarantees eventual consistency and lock-free state synchronization across
//! unmanaged memory without allocator or OS mutex locks.

pub const STATE_CAPACITY: usize = 512;

/// Monotonically increasing logical + physical clock timestamp.
#[derive(Copy, Clone, PartialOrd, PartialEq, Eq, Debug, Default)]
#[repr(C)]
pub struct MonotonicTimestamp {
    pub vdf_wall_clock: u64,
    pub core_sequence: u64,
}

impl MonotonicTimestamp {
    pub const fn new(vdf_wall_clock: u64, core_sequence: u64) -> Self {
        Self {
            vdf_wall_clock,
            core_sequence,
        }
    }
}

/// A 64-byte cache-line aligned CRDT state element.
#[derive(Copy, Clone, Debug)]
#[repr(C, align(64))]
pub struct CrdtStateElement {
    pub element_key: [u8; 16],
    pub last_mutation_time: MonotonicTimestamp,
    pub state_value_payload: [u64; 4],
}

impl Default for CrdtStateElement {
    fn default() -> Self {
        Self {
            element_key: [0u8; 16],
            last_mutation_time: MonotonicTimestamp::default(),
            state_value_payload: [0u64; 4],
        }
    }
}

/// 64-byte aligned fixed-capacity state matrix.
/// Enforces Last-Write-Wins (LWW) conflict-free convergence.
#[repr(C, align(64))]
pub struct BareMetalStateConvergenceMatrix {
    pub tracking_registry: [CrdtStateElement; STATE_CAPACITY],
    pub total_active_keys: usize,
}

impl Default for BareMetalStateConvergenceMatrix {
    fn default() -> Self {
        Self::new()
    }
}

impl BareMetalStateConvergenceMatrix {
    /// Creates a new empty convergence matrix with zero allocations.
    pub const fn new() -> Self {
        let dummy = CrdtStateElement {
            element_key: [0u8; 16],
            last_mutation_time: MonotonicTimestamp {
                vdf_wall_clock: 0,
                core_sequence: 0,
            },
            state_value_payload: [0u64; 4],
        };
        Self {
            tracking_registry: [dummy; STATE_CAPACITY],
            total_active_keys: 0,
        }
    }

    /// Injects a mutation into the convergence matrix.
    ///
    /// Respects the Last-Write-Wins (LWW) invariant using volatile memory writes.
    /// Returns `true` if the mutation was applied, `false` if rejected (older timestamp or table full).
    pub unsafe fn inject_local_mutation(
        &mut self,
        key: &[u8; 16],
        value: &[u64; 4],
        timestamp: MonotonicTimestamp,
    ) -> bool {
        let mut target_index = STATE_CAPACITY;
        let mut i = 0;
        while i < self.total_active_keys {
            if self.tracking_registry[i].element_key == *key {
                target_index = i;
                break;
            }
            i += 1;
        }

        if target_index == STATE_CAPACITY {
            if self.total_active_keys >= STATE_CAPACITY {
                return false;
            }
            target_index = self.total_active_keys;
            self.tracking_registry[target_index].element_key.copy_from_slice(key);
            self.total_active_keys += 1;
        }

        let slot = &mut self.tracking_registry[target_index];
        // Last-Write-Wins (LWW) invariant
        if timestamp > slot.last_mutation_time {
            slot.last_mutation_time = timestamp;
            core::ptr::write_volatile(&mut slot.state_value_payload, *value);
            return true;
        }
        false
    }

    /// Reads value for a given key.
    pub fn get(&self, key: &[u8; 16]) -> Option<(&[u64; 4], MonotonicTimestamp)> {
        for i in 0..self.total_active_keys {
            if self.tracking_registry[i].element_key == *key {
                return Some((
                    &self.tracking_registry[i].state_value_payload,
                    self.tracking_registry[i].last_mutation_time,
                ));
            }
        }
        None
    }

    /// Merges state from a peer node without allocations or OS locks.
    /// Returns the number of elements updated.
    pub unsafe fn merge_peer(&mut self, peer: &BareMetalStateConvergenceMatrix) -> usize {
        let mut updated = 0;
        for i in 0..peer.total_active_keys {
            let elem = &peer.tracking_registry[i];
            if self.inject_local_mutation(&elem.element_key, &elem.state_value_payload, elem.last_mutation_time) {
                updated += 1;
            }
        }
        updated
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_bare_metal_crdt_insertion_and_get() {
        let mut matrix = Box::new(BareMetalStateConvergenceMatrix::new());
        let key = [1u8; 16];
        let val = [100, 200, 300, 400];
        let ts = MonotonicTimestamp::new(1000, 1);

        unsafe {
            let ok = matrix.inject_local_mutation(&key, &val, ts);
            assert!(ok);
        }

        assert_eq!(matrix.total_active_keys, 1);
        let result = matrix.get(&key);
        assert!(result.is_some());
        let (stored_val, stored_ts) = result.unwrap();
        assert_eq!(*stored_val, val);
        assert_eq!(stored_ts, ts);
    }

    #[test]
    fn test_bare_metal_crdt_lww_conflict_resolution() {
        let mut matrix = Box::new(BareMetalStateConvergenceMatrix::new());
        let key = [2u8; 16];
        let val_early = [10, 20, 30, 40];
        let val_late = [50, 60, 70, 80];

        let ts_early = MonotonicTimestamp::new(1000, 1);
        let ts_late = MonotonicTimestamp::new(1000, 2);

        unsafe {
            assert!(matrix.inject_local_mutation(&key, &val_early, ts_early));
            // Newer timestamp should overwrite
            assert!(matrix.inject_local_mutation(&key, &val_late, ts_late));
            assert_eq!(matrix.get(&key).unwrap().0, &val_late);

            // Stale timestamp should be rejected
            assert!(!matrix.inject_local_mutation(&key, &val_early, ts_early));
            assert_eq!(matrix.get(&key).unwrap().0, &val_late);
        }
    }

    #[test]
    fn test_bare_metal_crdt_peer_merge() {
        let mut node_a = Box::new(BareMetalStateConvergenceMatrix::new());
        let mut node_b = Box::new(BareMetalStateConvergenceMatrix::new());

        let key_1 = [10u8; 16];
        let key_2 = [20u8; 16];

        unsafe {
            node_a.inject_local_mutation(&key_1, &[1, 1, 1, 1], MonotonicTimestamp::new(500, 1));
            node_b.inject_local_mutation(&key_2, &[2, 2, 2, 2], MonotonicTimestamp::new(600, 1));

            // Merge B into A
            let updated = node_a.merge_peer(&node_b);
            assert_eq!(updated, 1);
            assert_eq!(node_a.total_active_keys, 2);

            assert!(node_a.get(&key_1).is_some());
            assert!(node_a.get(&key_2).is_some());
        }
    }
}
