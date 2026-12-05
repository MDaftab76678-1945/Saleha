#!/usr/bin/env python3
"""Kanerva Hyperdimensional Computing (HDC) Associative Memory Store.

Embeds bug patterns, variable bindings, and surgical repairs into 10,000-D
bipolar vectors {-1, +1} with true VSA algebraic operations:
- Binding (element-wise product)
- Bundling (majority sign superposition)
- Permutation (cyclic coordinate shift)
- Associative unbinding cleanup memory
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

DIMENSION = 10000
DEFAULT_HDC_PATH = Path(".agents/scratch/hdc_memory.json")


def hash_string_to_vector(text: str, dim: int = DIMENSION) -> List[int]:
    """Generates a deterministic pseudo-orthogonal bipolar hypervector {-1, 1} from text.

    Uses sha256 chunks with block hashing for high performance.
    """
    vector: List[int] = []
    # 32 bytes per sha256 = 256 bits
    blocks_needed = (dim + 255) // 256
    text_bytes = text.encode("utf-8")
    for b in range(blocks_needed):
        h = hashlib.sha256(text_bytes + b.to_bytes(4, "big")).digest()
        for byte_val in h:
            for bit in range(8):
                if len(vector) < dim:
                    vector.append(1 if (byte_val & (1 << bit)) != 0 else -1)
                else:
                    break
            if len(vector) >= dim:
                break
    return vector


def vsa_bind(v1: List[int], v2: List[int]) -> List[int]:
    """VSA Binding operator: element-wise product.

    In bipolar {-1, +1} space, bind(v1, v2) is self-inverse:
    bind(v1, bind(v1, v2)) == v2.
    """
    return [a * b for a, b in zip(v1, v2, strict=False)]


def vsa_bundle(vectors: List[List[int]]) -> List[int]:
    """VSA Bundling operator: superposition via majority voting with sign().

    Retains high similarity to all constituent vectors in the bundle.
    """
    if not vectors:
        return [1] * DIMENSION
    dim = len(vectors[0])
    sums = [0] * dim
    for v in vectors:
        for i in range(dim):
            sums[i] += v[i]
    # Sign function with positive bias on ties
    return [1 if s >= 0 else -1 for s in sums]


def vsa_permute(vector: List[int], shift: int = 1) -> List[int]:
    """VSA Permutation operator: cyclic shift for representing sequence/order."""
    if not vector:
        return []
    shift = shift % len(vector)
    return vector[-shift:] + vector[:-shift]


def cosine_similarity(v1: List[int], v2: List[int]) -> float:
    """Computes cosine similarity between two bipolar hypervectors."""
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2, strict=False))
    norm = math.sqrt(len(v1)) * math.sqrt(len(v2))
    return dot / norm if norm > 0 else 0.0


class HDCMemoryStore:
    """Associative hypervector memory store with true VSA binding and unbinding."""

    def __init__(self, storage_path: Path = DEFAULT_HDC_PATH) -> None:
        self.storage_path = storage_path
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self.memories: List[Dict[str, Any]] = self._load()
        # Item memory codebook for unbinding cleanup
        self.fix_codebook: Dict[str, List[int]] = {}
        for mem in self.memories:
            fix = mem.get("fix_pattern", "")
            if fix and fix not in self.fix_codebook:
                self.fix_codebook[fix] = hash_string_to_vector(fix)

    def _load(self) -> List[Dict[str, Any]]:
        if self.storage_path.exists():
            try:
                return json.loads(self.storage_path.read_text(encoding="utf-8"))
            except Exception:
                return []
        return []

    def _save(self) -> None:
        self.storage_path.write_text(json.dumps(self.memories, indent=2), encoding="utf-8")

    def store_pattern(self, bug_signature: str, fix_pattern: str) -> Dict[str, Any]:
        """Binds bug hypervector with fix hypervector using VSA binding operator."""
        v_bug = hash_string_to_vector(bug_signature)
        v_fix = hash_string_to_vector(fix_pattern)
        # Real VSA binding: v_bound = v_bug * v_fix
        v_bound = vsa_bind(v_bug, v_fix)

        self.fix_codebook[fix_pattern] = v_fix

        record = {
            "id": len(self.memories) + 1,
            "bug_signature": bug_signature,
            "fix_pattern": fix_pattern,
            "bug_vector": v_bug,
            "bound_vector": v_bound,
        }
        self.memories.append(record)
        self._save()
        return record

    def query_memory(
        self, query_signature: str, top_k: int = 1
    ) -> List[Tuple[float, Dict[str, Any]]]:
        """Associatively recalls the closest fix patterns using cosine distance and unbinding."""
        if not self.memories:
            return []

        v_query = hash_string_to_vector(query_signature)
        scored: List[Tuple[float, Dict[str, Any]]] = []

        for mem in self.memories:
            # Check bug similarity
            bug_sim = cosine_similarity(v_query, mem.get("bug_vector", mem.get("vector", [])))
            # If bound vector exists, unbind: v_unbound = v_query * v_bound
            bound_vec = mem.get("bound_vector")
            fix_sim = 0.0
            if bound_vec:
                v_unbound = vsa_bind(v_query, bound_vec)
                expected_fix = self.fix_codebook.get(mem["fix_pattern"])
                if expected_fix:
                    fix_sim = cosine_similarity(v_unbound, expected_fix)

            total_sim = max(bug_sim, fix_sim)
            scored.append((total_sim, mem))

        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:top_k]

    def build_superposed_memory(self) -> List[int]:
        """Bundles all bound memory traces into a single global memory hypervector."""
        bound_vectors = [m["bound_vector"] for m in self.memories if "bound_vector" in m]
        return vsa_bundle(bound_vectors)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Kanerva Hyperdimensional Computing (HDC) Memory Engine with VSA."
    )
    parser.add_argument("--store", action="store_true", help="Store a bug-fix memory pattern.")
    parser.add_argument("--query", "-q", default=None, help="Query memory for a bug signature.")
    parser.add_argument("--bug", default="", help="Bug description signature.")
    parser.add_argument("--fix", default="", help="Surgical fix pattern description.")
    parser.add_argument("--bundle", action="store_true", help="Build single bundled superposed memory vector.")
    parser.add_argument("--output", "-o", default=None, help="Save report to JSON file.")

    args = parser.parse_args()
    store = HDCMemoryStore()

    if args.store:
        if not args.bug or not args.fix:
            sys.stderr.write("Error: --bug and --fix are required to store a pattern.\n")
            return 1
        rec = store.store_pattern(args.bug, args.fix)
        print(f"Stored HDC Memory Pattern #{rec['id']} for '{args.bug}' with VSA Binding")
        return 0

    if args.bundle:
        bundle_vec = store.build_superposed_memory()
        print(f"Built VSA Bundled Superposition Vector across {len(store.memories)} memories (dim={len(bundle_vec)})")
        return 0

    if args.query:
        results = store.query_memory(args.query, top_k=3)
        if not results:
            print("No matching memory patterns found in HDC memory.")
            return 0
        print(f"HDC Associative Recall Results for query: '{args.query}':")
        for sim, mem in results:
            print(f"  [Similarity: {sim:.3f}] Bug: {mem['bug_signature']}")
            print(f"     Fix Pattern: {mem['fix_pattern']}")
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
