"""
Saleha Core: Kanerva Hyperdimensional Computing (HDC) Memory Engine.

Embeds bug patterns, variable bindings, and surgical repairs into 10,000-D
bipolar vectors {-1, +1} using Vector Symbolic Architecture (VSA) algebra:
- Binding: element-wise product (self-inverse in bipolar space)
- Bundling: majority voting superposition across vector memories
- Permutation: cyclic shift for sequence/order preservation
- Associative unbinding & cleanup memory matching

Persistence stores text only. Vectors are deterministic and are rebuilt on
load, which keeps the file small: the old format wrote two 10,000-integer
arrays per record and produced a 5 MB JSON file for 25 records.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

DIMENSION = 10000
DEFAULT_HDC_PATH = Path(".saleha/hdc_memory.json")

_TOKEN_RE = re.compile(r"[a-z0-9_]+")
_RECORD_FIELDS = ("id", "bug_signature", "fix_pattern", "file_context")


def _tokens(text: str) -> Set[str]:
    """Lowercase word tokens used by the lexical index (len >= 3)."""
    return {tok for tok in _TOKEN_RE.findall((text or "").lower()) if len(tok) >= 3}


def hash_string_to_vector(text: str, dim: int = DIMENSION) -> List[int]:
    """Generates a deterministic pseudo-orthogonal bipolar hypervector {-1, 1} from text."""
    vector: List[int] = []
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
    """VSA Binding operator: element-wise product."""
    return [a * b for a, b in zip(v1, v2, strict=False)]


def vsa_bundle(vectors: List[List[int]]) -> List[int]:
    """VSA Bundling operator: superposition via majority voting with sign().

    For even N where sum == 0, uses unbiased alternating tie-breaking to maintain zero-mean.
    """
    if not vectors:
        return [1] * DIMENSION
    dim = len(vectors[0])
    sums = [0] * dim
    for v in vectors:
        for i in range(dim):
            sums[i] += v[i]
    result: List[int] = []
    for i, s in enumerate(sums):
        if s > 0:
            result.append(1)
        elif s < 0:
            result.append(-1)
        else:
            result.append(1 if (i % 2 == 0) else -1)
    return result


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


def encode_sequence(tokens: List[str], dim: int = DIMENSION) -> List[int]:
    """Encodes an ordered sequence of tokens using VSA cyclic permutation and bundling.

    v_seq = Bundle(Pi^0(t_0), Pi^1(t_1), ..., Pi^k(t_k)).
    Preserves token identity and ordinal position.
    """
    if not tokens:
        return [1] * dim
    seq = list(tokens)
    # Ensure odd number of vectors for unbiased majority voting
    if len(seq) % 2 == 0:
        seq.insert(0, f"__seq_anchor_{len(tokens)}_{tokens[0][:10]}__")

    permuted_vectors: List[List[int]] = []
    for idx, token in enumerate(seq):
        v = hash_string_to_vector(token, dim=dim)
        v_perm = vsa_permute(v, shift=idx + 1)
        permuted_vectors.append(v_perm)
    return vsa_bundle(permuted_vectors)


def encode_stack_trace(trace_text: str, dim: int = DIMENSION) -> List[int]:
    """Encodes a multi-line stack trace into a position-preserved hypervector."""
    lines = [line.strip() for line in trace_text.strip().splitlines() if line.strip()]
    if not lines:
        return [1] * dim
    return encode_sequence(lines, dim=dim)


class HDCMemoryStore:
    """Associative hypervector memory store with true VSA binding and unbinding.

    On disk every memory is four text/integer fields. Hypervectors and the
    repair codebook are derived in memory, so a corrupt or legacy file can be
    re-read without trusting serialized vectors.
    """

    def __init__(self, storage_path: Optional[Path] = None) -> None:
        if storage_path is None:
            # Defer directory creation until _save() so importing does not touch cwd.
            self.storage_path = Path(".saleha") / "hdc_memory.json"
        else:
            self.storage_path = Path(storage_path)

        self.last_load_error: str = ""
        self.last_save_error: str = ""
        self.memories: List[Dict[str, Any]] = []
        self.fix_codebook: Dict[str, List[int]] = {}
        self._vector_cache: Dict[str, List[int]] = {}
        self._postings: Dict[str, Set[int]] = {}

        loaded, had_legacy_vectors = self._load()
        self.memories = loaded
        self._reindex()

        if had_legacy_vectors:
            # Compact the old vector-bearing file once, deterministically.
            try:
                self._save()
            except RuntimeError as exc:
                self.last_save_error = str(exc)

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load(self) -> Tuple[List[Dict[str, Any]], bool]:
        """Read compact records; ignore and flag legacy vector payloads."""
        if not self.storage_path.exists():
            return [], False
        try:
            raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self.last_load_error = f"{self.storage_path}: {exc}"
            return [], False
        if not isinstance(raw, list):
            self.last_load_error = f"{self.storage_path}: expected a JSON list"
            return [], False

        records: List[Dict[str, Any]] = []
        legacy = False
        seen: Set[Tuple[str, str, str]] = set()
        used_ids: Set[int] = set()
        next_id = 1

        for item in raw:
            if not isinstance(item, dict):
                legacy = True
                continue
            bug = str(item.get("bug_signature", "")).strip()
            fix = str(item.get("fix_pattern", "")).strip()
            context = str(item.get("file_context", "") or "")
            if not bug or not fix:
                legacy = True
                continue
            key = (bug, fix, context)
            if key in seen:
                legacy = True
                continue
            seen.add(key)
            if "bug_vector" in item or "bound_vector" in item or "vector" in item:
                legacy = True

            rec_id = item.get("id")
            if not isinstance(rec_id, int) or isinstance(rec_id, bool) or rec_id <= 0 or rec_id in used_ids:
                while next_id in used_ids:
                    next_id += 1
                rec_id = next_id
                legacy = True
            used_ids.add(rec_id)
            next_id = max(next_id, rec_id + 1)

            records.append({
                "id": rec_id,
                "bug_signature": bug,
                "fix_pattern": fix,
                "file_context": context,
            })
        return records, legacy

    def _save(self) -> None:
        """Atomically write compact records. Raises RuntimeError on failure."""
        payload = [
            {field: mem.get(field, "") if field != "id" else mem.get(field, 0) for field in _RECORD_FIELDS}
            for mem in self.memories
        ]
        tmp_path = self.storage_path.with_name(self.storage_path.name + ".tmp")
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2, ensure_ascii=False)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, self.storage_path)
        except OSError as exc:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            self.last_save_error = str(exc)
            raise RuntimeError(
                f"HDC memory save failed for {self.storage_path}: {exc}"
            ) from exc
        self.last_save_error = ""

    # ------------------------------------------------------------------
    # In-memory indexes
    # ------------------------------------------------------------------

    def _vector_for(self, text: str) -> List[int]:
        cached = self._vector_cache.get(text)
        if cached is None:
            cached = hash_string_to_vector(text)
            self._vector_cache[text] = cached
        return cached

    def _reindex(self) -> None:
        """Rebuild the repair codebook and lexical token postings."""
        self.fix_codebook = {}
        self._postings = {}
        for idx, mem in enumerate(self.memories):
            fix = mem.get("fix_pattern", "")
            if fix and fix not in self.fix_codebook:
                self.fix_codebook[fix] = self._vector_for(fix)
            text = " ".join(
                str(mem.get(key, ""))
                for key in ("bug_signature", "fix_pattern", "file_context")
            )
            for token in _tokens(text):
                self._postings.setdefault(token, set()).add(idx)

    def _shortlist(self, query_tokens: Set[str]) -> List[int]:
        candidates: Set[int] = set()
        for token in query_tokens:
            candidates.update(self._postings.get(token, set()))
        return sorted(candidates)

    @staticmethod
    def _lexical_score(query_tokens: Set[str], text: str) -> float:
        candidate = _tokens(text)
        if not query_tokens or not candidate:
            return 0.0
        union = query_tokens | candidate
        return len(query_tokens & candidate) / len(union) if union else 0.0

    def _next_id(self) -> int:
        return max((int(m.get("id", 0)) for m in self.memories), default=0) + 1

    # ------------------------------------------------------------------
    # Mutations
    # ------------------------------------------------------------------

    def _store_record(self, bug_signature: str, fix_pattern: str, file_context: str) -> Dict[str, Any]:
        for mem in self.memories:
            if (
                mem.get("bug_signature") == bug_signature
                and mem.get("fix_pattern") == fix_pattern
            ):
                # Duplicate: update context in place instead of growing the file.
                if file_context and mem.get("file_context") != file_context:
                    mem["file_context"] = file_context
                    self._reindex()
                    self._save()
                return dict(mem)

        record = {
            "id": self._next_id(),
            "bug_signature": bug_signature,
            "fix_pattern": fix_pattern,
            "file_context": file_context,
        }
        self.memories.append(record)
        self._reindex()
        try:
            self._save()
        except RuntimeError:
            self.memories.pop()
            self._reindex()
            raise
        return dict(record)

    def store_pattern(self, bug_signature: str, fix_pattern: str) -> Dict[str, Any]:
        """Binds bug hypervector with fix hypervector using VSA binding operator."""
        bug_signature = (bug_signature or "").strip()
        fix_pattern = (fix_pattern or "").strip()
        if not bug_signature or not fix_pattern:
            return {}
        return self._store_record(bug_signature, fix_pattern, "")

    def bind_repair(
        self, bug_trace: str, fix_pattern: str, file_context: Optional[str] = None
    ) -> Dict[str, Any]:
        """Binds a full stack trace to a surgical fix pattern, optionally with context."""
        bug_trace = (bug_trace or "").strip()
        fix_pattern = (fix_pattern or "").strip()
        if not bug_trace or not fix_pattern:
            return {}
        return self._store_record(bug_trace[:300], fix_pattern, file_context or "")

    # ------------------------------------------------------------------
    # Recall
    # ------------------------------------------------------------------

    def query_memory(
        self, query_signature: str, top_k: int = 1
    ) -> List[Tuple[float, Dict[str, Any]]]:
        """Associatively recalls the closest fix patterns using a token index + VSA."""
        if not self.memories or not query_signature.strip():
            return []

        query_tokens = _tokens(query_signature)
        candidates = self._shortlist(query_tokens)
        if not candidates:
            return []

        v_query = self._vector_for(query_signature)
        scored: List[Tuple[float, Dict[str, Any]]] = []

        for idx in candidates:
            mem = self.memories[idx]
            bug_text = str(mem.get("bug_signature", ""))
            fix_text = str(mem.get("fix_pattern", ""))

            bug_sim = cosine_similarity(v_query, self._vector_for(bug_text))
            fix_sim = 0.0
            expected_fix = self.fix_codebook.get(fix_text)
            if expected_fix is not None:
                bound = vsa_bind(self._vector_for(bug_text), expected_fix)
                v_unbound = vsa_bind(v_query, bound)
                fix_sim = cosine_similarity(v_unbound, expected_fix)

            lexical = self._lexical_score(query_tokens, bug_text)
            total_sim = max(bug_sim, fix_sim, lexical)
            if total_sim > 0.0:
                scored.append((total_sim, mem))

        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:top_k]

    def recall_repair(
        self, bug_trace: str, file_context: Optional[str] = None, top_k: int = 1
    ) -> List[Tuple[float, Dict[str, Any]]]:
        """Associatively recalls candidate fixes from a stack trace using unbinding."""
        if not self.memories or not bug_trace.strip():
            return []

        query_text = f"{bug_trace}\n{file_context or ''}"
        query_tokens = _tokens(query_text)
        candidates = self._shortlist(query_tokens)
        if not candidates:
            return []

        v_trace = encode_stack_trace(bug_trace, dim=DIMENSION)
        v_ctx = hash_string_to_vector(file_context, dim=DIMENSION) if file_context else None
        scored: List[Tuple[float, Dict[str, Any]]] = []

        for idx in candidates:
            mem = self.memories[idx]
            trace_text = str(mem.get("bug_signature", ""))
            fix_text = str(mem.get("fix_pattern", ""))
            context_text = str(mem.get("file_context", ""))

            trace_sim = cosine_similarity(v_trace, encode_stack_trace(trace_text, dim=DIMENSION))
            fix_sim = 0.0
            expected_fix = self.fix_codebook.get(fix_text)
            if expected_fix is not None:
                if v_ctx is not None and context_text:
                    bound = vsa_bind(
                        vsa_bind(encode_stack_trace(trace_text, dim=DIMENSION), hash_string_to_vector(context_text, dim=DIMENSION)),
                        expected_fix,
                    )
                    v_unbound = vsa_bind(vsa_bind(v_trace, v_ctx), bound)
                else:
                    bound = vsa_bind(encode_stack_trace(trace_text, dim=DIMENSION), expected_fix)
                    v_unbound = vsa_bind(v_trace, bound)
                fix_sim = cosine_similarity(v_unbound, expected_fix)

            lexical = self._lexical_score(query_tokens, f"{trace_text} {context_text}")
            total_sim = max(trace_sim, fix_sim, lexical)
            if total_sim > 0.0:
                scored.append((total_sim, mem))

        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:top_k]

    def build_superposed_memory(self) -> List[int]:
        """Bundles all bound memory traces into a single global memory hypervector."""
        bound_vectors = [
            vsa_bind(
                self._vector_for(str(mem.get("bug_signature", ""))),
                self._vector_for(str(mem.get("fix_pattern", ""))),
            )
            for mem in self.memories
            if mem.get("bug_signature") and mem.get("fix_pattern")
        ]
        return vsa_bundle(bound_vectors)


class _LazyHDCMemoryStore:
    """Defer HDCMemoryStore instantiation until first attribute access."""

    def __init__(self) -> None:
        self._instance: Optional[HDCMemoryStore] = None

    def _get(self) -> HDCMemoryStore:
        if self._instance is None:
            self._instance = HDCMemoryStore()
        return self._instance

    def __getattr__(self, name: str) -> Any:
        return getattr(self._get(), name)


hdc_memory_store = _LazyHDCMemoryStore()
