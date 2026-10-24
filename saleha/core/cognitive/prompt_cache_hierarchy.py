"""Saleha Core: Hierarchical KV Prompt-Cache Optimization Engine.

Provides deterministic, prefix-stabilized prompt layering inspired by advanced
hierarchical caching architectures. By separating static invariants, workspace/tool
schemas, and ephemeral turn context into discrete tiers, this engine maximizes
KV-cache hits on local models (Ollama/llama.cpp) and cloud providers supporting
prompt caching.

Architecture Tiers:
- Tier 0: STATIC_INVARIANTS (Never changes across turns; 100% KV-cache hit rate).
- Tier 1: WORKSPACE_SCHEMAS (Stable per session; tool schemas and architecture).
- Tier 2: EPHEMERAL_CONTEXT (Appended at tail; turn delta and user inputs).
"""

from __future__ import annotations

import enum
import hashlib
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


class PromptCacheTier(enum.Enum):
    """Tiers defining the stability and caching lifecycle of prompt blocks."""
    STATIC_INVARIANTS = "static_invariants"    # Tier 0: Kernel rules, safety constraints
    WORKSPACE_SCHEMAS = "workspace_schemas"    # Tier 1: Tool definitions, active contracts
    EPHEMERAL_CONTEXT = "ephemeral_context"    # Tier 2: Active turn messages, tool outputs


@dataclass
class CacheBlock:
    """A single deterministic block in the hierarchical prompt cache."""
    key: str
    tier: PromptCacheTier
    content: str
    digest: str = ""
    estimated_tokens: int = 0

    def __post_init__(self) -> None:
        if not self.digest:
            self.digest = hashlib.sha256(self.content.encode("utf-8")).hexdigest()[:16]
        if not self.estimated_tokens:
            # Conservative standard: ~4 chars per token for English/code
            self.estimated_tokens = max(1, len(self.content) // 4)


@dataclass
class CacheMetrics:
    """Telemetry metrics tracking prompt cache prefix stability."""
    static_tokens: int
    schema_tokens: int
    ephemeral_tokens: int
    total_tokens: int
    prefix_digest: str
    is_prefix_stable: bool


@dataclass
class PromptAssembly:
    """Composite prompt assembly output with prefix cache fingerprints."""
    full_prompt: str
    prefix_cache_key: str
    metrics: CacheMetrics


class PromptCacheHierarchy:
    """Orchestrates multi-tier prompt composition for optimal prefix reuse."""

    @staticmethod
    def build_prompt(
        static_system: str,
        workspace_context: str,
        ephemeral_history: str,
        include_delimiters: bool = False,
    ) -> PromptAssembly:
        """High-level builder that constructs a prefix-stabilized prompt assembly."""
        hierarchy = PromptCacheHierarchy()
        hierarchy.set_invariant("system_invariants", static_system)
        if workspace_context.strip():
            hierarchy.set_schema("workspace_context", workspace_context)
        prompt = hierarchy.compose_prompt(ephemeral_history, include_delimiters=include_delimiters)
        metrics = hierarchy.evaluate_metrics(ephemeral_history)
        return PromptAssembly(
            full_prompt=prompt,
            prefix_cache_key=metrics.prefix_digest,
            metrics=metrics,
        )

    def __init__(self) -> None:
        self._invariants: Dict[str, CacheBlock] = {}
        self._schemas: Dict[str, CacheBlock] = {}
        self._last_prefix_digest: Optional[str] = None

    def set_invariant(self, key: str, content: str) -> CacheBlock:
        """Sets a Tier 0 invariant block (e.g. system personality, security rails)."""
        block = CacheBlock(key=key, tier=PromptCacheTier.STATIC_INVARIANTS, content=content.strip())
        self._invariants[key] = block
        return block

    def remove_invariant(self, key: str) -> bool:
        """Removes a Tier 0 invariant block."""
        return self._invariants.pop(key, None) is not None

    def set_schema(self, key: str, content: str) -> CacheBlock:
        """Sets a Tier 1 schema block (e.g. tool JSON schema, workspace tree)."""
        block = CacheBlock(key=key, tier=PromptCacheTier.WORKSPACE_SCHEMAS, content=content.strip())
        self._schemas[key] = block
        return block

    def remove_schema(self, key: str) -> bool:
        """Removes a Tier 1 schema block."""
        return self._schemas.pop(key, None) is not None

    def get_prefix_digest(self) -> str:
        """Computes a SHA256 fingerprint of the frozen prefix (Tiers 0 and 1)."""
        hasher = hashlib.sha256()
        for k in sorted(self._invariants.keys()):
            hasher.update(self._invariants[k].content.encode("utf-8"))
        for k in sorted(self._schemas.keys()):
            hasher.update(self._schemas[k].content.encode("utf-8"))
        return hasher.hexdigest()[:16]

    def compose_prompt(
        self,
        ephemeral_text: str,
        include_delimiters: bool = False,
    ) -> str:
        """Composes the full prompt with prefix-stabilized ordering.

        Guarantees that Tier 0 and Tier 1 always appear first in deterministic order,
        ensuring local llama.cpp / Ollama KV caches never invalidate on turn deltas.
        """
        parts: List[str] = []

        # 1. Tier 0: Invariants (Deterministic sorting by key)
        if self._invariants:
            if include_delimiters:
                parts.append("<!-- BEGIN: STATIC_INVARIANTS (Tier 0) -->")
            for k in sorted(self._invariants.keys()):
                parts.append(self._invariants[k].content)
            if include_delimiters:
                parts.append("<!-- END: STATIC_INVARIANTS -->")

        # 2. Tier 1: Schemas (Deterministic sorting by key)
        if self._schemas:
            if include_delimiters:
                parts.append("<!-- BEGIN: WORKSPACE_SCHEMAS (Tier 1) -->")
            for k in sorted(self._schemas.keys()):
                parts.append(self._schemas[k].content)
            if include_delimiters:
                parts.append("<!-- END: WORKSPACE_SCHEMAS -->")

        # 3. Tier 2: Ephemeral Turn Context (Always at the tail)
        clean_ephemeral = ephemeral_text.strip()
        if clean_ephemeral:
            if include_delimiters:
                parts.append("<!-- BEGIN: EPHEMERAL_CONTEXT (Tier 2) -->")
            parts.append(clean_ephemeral)
            if include_delimiters:
                parts.append("<!-- END: EPHEMERAL_CONTEXT -->")

        return "\n\n".join(parts)

    def evaluate_metrics(self, ephemeral_text: str) -> CacheMetrics:
        """Evaluates token allocation and prefix stability metrics."""
        curr_digest = self.get_prefix_digest()
        is_stable = (self._last_prefix_digest == curr_digest) if self._last_prefix_digest else True
        self._last_prefix_digest = curr_digest

        static_toks = sum(b.estimated_tokens for b in self._invariants.values())
        schema_toks = sum(b.estimated_tokens for b in self._schemas.values())
        ephemeral_toks = max(1, len(ephemeral_text.strip()) // 4) if ephemeral_text.strip() else 0

        return CacheMetrics(
            static_tokens=static_toks,
            schema_tokens=schema_toks,
            ephemeral_tokens=ephemeral_toks,
            total_tokens=static_toks + schema_toks + ephemeral_toks,
            prefix_digest=curr_digest,
            is_prefix_stable=is_stable,
        )
