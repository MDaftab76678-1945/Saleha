//! Merkle tree over (key, value) entries with inclusion proofs.
//!
//! This is NOT a verkle tree: it is a plain SHA3-256 binary Merkle tree --
//! no vector commitments, no inner-product arguments, no polynomial
//! commitments. It replaces `verkle_tree.rs`, which hashed concatenated
//! entries (so `{"ab", "c"}` and `{"a", "bc"}` produced the same root) and
//! whose `generate_witness` returned a fixed `vec![0u8; 150]` (see the
//! D3-fix entry in NOTEBOOK_IMPORT.md).
//!
//! Hashes:
//! - leaf: `SHA3-256(0x01 || key_len_le || key || value_len_le || value)`
//! - node: `SHA3-256(0x00 || left || right)`
//!
//! Both levels carry a one-byte domain tag and both sides of a key/value
//! pair carry length prefixes, so no two different entries concatenate to
//! the same preimage. An odd node at any level pairs with itself (both
//! when the tree is built and inside proofs), so `verify` walks exactly
//! the tree that `build` made. Entry order is part of the root: the tree
//! commits to the sequence it was given.

use sha3::{Digest, Sha3_256};

/// Sibling path from a leaf up to the root: `siblings[0]` is the leaf
/// level's sibling, and the leaf's position in the tree is `index`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct InclusionProof {
    pub index: usize,
    pub siblings: Vec<[u8; 32]>,
}

pub struct MerkleRegistry {
    keys: Vec<Vec<u8>>,
    values: Vec<Vec<u8>>,
    /// `layers[0]` is the leaf hashes; the last layer holds one node.
    layers: Vec<Vec<[u8; 32]>>,
}

impl MerkleRegistry {
    /// Build the tree over the given entries, in the given order.
    pub fn build(entries: &[(&str, &[u8])]) -> Self {
        let keys: Vec<Vec<u8>> = entries.iter().map(|(k, _)| k.as_bytes().to_vec()).collect();
        let values: Vec<Vec<u8>> = entries.iter().map(|(_, v)| v.to_vec()).collect();
        let mut level: Vec<[u8; 32]> = entries
            .iter()
            .map(|(key, value)| leaf_hash(key.as_bytes(), value))
            .collect();

        let mut layers = Vec::new();
        if !level.is_empty() {
            layers.push(level.clone());
            while level.len() > 1 {
                let mut next = Vec::with_capacity(level.len().div_ceil(2));
                for pair in level.chunks(2) {
                    let left = pair[0];
                    let right = *pair.get(1).unwrap_or(&left);
                    next.push(node_hash(left, right));
                }
                layers.push(next.clone());
                level = next;
            }
        }
        Self {
            keys,
            values,
            layers,
        }
    }

    /// Root of the tree; the empty registry has its own domain-separated
    /// root rather than a fabricated zero.
    pub fn root(&self) -> [u8; 32] {
        match self.layers.last().and_then(|top| top.first()) {
            Some(node) => *node,
            None => {
                let mut hasher = Sha3_256::new();
                hasher.update(b"SALEHA_MERKLE_EMPTY_V1");
                hasher.finalize().into()
            }
        }
    }

    pub fn len(&self) -> usize {
        self.keys.len()
    }

    pub fn is_empty(&self) -> bool {
        self.keys.is_empty()
    }

    /// Inclusion proof for `key`. On duplicate keys the first entry wins
    /// (the tree stores every entry; `verify` checks the value it is
    /// given). Returns None when the key is absent.
    pub fn prove(&self, key: &str) -> Option<InclusionProof> {
        if self.layers.is_empty() {
            return None;
        }
        let index = self.keys.iter().position(|k| k == key.as_bytes())?;
        let mut siblings = Vec::with_capacity(self.layers.len().saturating_sub(1));
        let mut node_index = index;
        for level in &self.layers[..self.layers.len() - 1] {
            let sibling_index = node_index ^ 1;
            let sibling = level
                .get(sibling_index)
                .copied()
                .unwrap_or_else(|| level[node_index]);
            siblings.push(sibling);
            node_index /= 2;
        }
        Some(InclusionProof { index, siblings })
    }

    /// Recompute the leaf for (key, value), walk the sibling path, and
    /// compare against `root`. A wrong value, a wrong sibling, a wrong
    /// root, or a path shorter than the tree all fail.
    pub fn verify(root: [u8; 32], key: &str, value: &[u8], proof: &InclusionProof) -> bool {
        let mut node = leaf_hash(key.as_bytes(), value);
        let mut node_index = proof.index;
        for sibling in &proof.siblings {
            node = if node_index.is_multiple_of(2) {
                node_hash(node, *sibling)
            } else {
                node_hash(*sibling, node)
            };
            node_index /= 2;
        }
        node == root
    }
}

fn leaf_hash(key: &[u8], value: &[u8]) -> [u8; 32] {
    let mut hasher = Sha3_256::new();
    hasher.update([0x01u8]);
    hasher.update((key.len() as u64).to_le_bytes());
    hasher.update(key);
    hasher.update((value.len() as u64).to_le_bytes());
    hasher.update(value);
    hasher.finalize().into()
}

fn node_hash(left: [u8; 32], right: [u8; 32]) -> [u8; 32] {
    let mut hasher = Sha3_256::new();
    hasher.update([0x00u8]);
    hasher.update(left);
    hasher.update(right);
    hasher.finalize().into()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn registry() -> MerkleRegistry {
        MerkleRegistry::build(&[
            ("account:1", b"balance:100".as_slice()),
            ("account:2", b"balance:200".as_slice()),
            ("account:3", b"balance:300".as_slice()),
        ])
    }

    #[test]
    fn root_is_deterministic_and_entry_sensitive() {
        let a = registry();
        let b = registry();
        assert_eq!(a.root(), b.root());

        let changed = MerkleRegistry::build(&[
            ("account:1", b"balance:100".as_slice()),
            ("account:2", b"balance:201".as_slice()),
            ("account:3", b"balance:300".as_slice()),
        ]);
        assert_ne!(a.root(), changed.root());
    }

    #[test]
    fn different_key_value_splits_no_longer_collide() {
        // The old concatenated hash gave these two the same root.
        let first = MerkleRegistry::build(&[("ab", b"c".as_slice())]);
        let second = MerkleRegistry::build(&[("a", b"bc".as_slice())]);
        assert_ne!(first.root(), second.root());
    }

    #[test]
    fn every_entry_has_a_verifiable_proof() {
        let tree = registry();
        let entries = [
            ("account:1", b"balance:100".as_slice()),
            ("account:2", b"balance:200".as_slice()),
            ("account:3", b"balance:300".as_slice()),
        ];
        for (key, value) in entries {
            let proof = tree.prove(key).expect("present key must prove");
            assert!(MerkleRegistry::verify(tree.root(), key, value, &proof));
        }
    }

    #[test]
    fn a_proof_for_the_wrong_value_fails() {
        let tree = registry();
        let proof = tree.prove("account:2").expect("present key must prove");
        assert!(!MerkleRegistry::verify(
            tree.root(),
            "account:2",
            b"balance:999",
            &proof
        ));
        assert!(!MerkleRegistry::verify(
            tree.root(),
            "account:1",
            b"balance:100",
            &proof
        ));
    }

    #[test]
    fn a_proof_reused_against_a_different_root_fails() {
        let tree = registry();
        let other = MerkleRegistry::build(&[("account:1", b"balance:100".as_slice())]);
        let proof = tree.prove("account:1").expect("present key must prove");
        assert!(!MerkleRegistry::verify(
            other.root(),
            "account:1",
            b"balance:100",
            &proof
        ));
    }

    #[test]
    fn a_truncated_path_fails() {
        let tree = registry();
        let mut proof = tree.prove("account:3").expect("present key must prove");
        proof.siblings.pop();
        assert!(!MerkleRegistry::verify(
            tree.root(),
            "account:3",
            b"balance:300",
            &proof
        ));
    }

    #[test]
    fn single_entry_tree_proves_with_an_empty_path() {
        let tree = MerkleRegistry::build(&[("only", b"1".as_slice())]);
        let proof = tree.prove("only").expect("present key must prove");
        assert!(proof.siblings.is_empty());
        assert!(MerkleRegistry::verify(tree.root(), "only", b"1", &proof));
        assert!(!MerkleRegistry::verify(tree.root(), "only", b"2", &proof));
    }

    #[test]
    fn absent_keys_do_not_prove() {
        let tree = registry();
        assert!(tree.prove("account:404").is_none());
    }

    #[test]
    fn empty_registry_has_a_domain_separated_root() {
        let empty = MerkleRegistry::build(&[]);
        assert!(empty.is_empty());
        assert_eq!(empty.len(), 0);
        assert_ne!(empty.root(), [0u8; 32]);
        assert!(empty.prove("anything").is_none());
        // Nothing verifies against the empty root with a real leaf path.
        assert!(!MerkleRegistry::verify(
            empty.root(),
            "k",
            b"v",
            &InclusionProof {
                index: 0,
                siblings: vec![],
            }
        ));
    }
}
