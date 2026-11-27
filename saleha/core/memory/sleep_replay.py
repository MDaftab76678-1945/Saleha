"""MCCL Cross-Domain Sleep Replay & Memory Separation Engine.

Implements Memory-Centric Continual Learning (MCCL) offline consolidation:
- Separates generalizable high-level validation heuristics from raw low-level
  model traces and cross-model noise to prevent negative transfer.
- Consolidates promoted heuristics across domains (Python, Rust, SQL, Security)
  with conflict detection into AdaptiveMemory and HDCMemoryStore.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from saleha.core.enri.adaptive_memory import AdaptiveMemory
from saleha.core.memory.hdc_memory import HDCMemoryStore

EpisodeKind = Literal["heuristic", "raw_trace", "poison_noise"]


@dataclass(frozen=True)
class ReplayEpisode:
    """Recorded experience queued for offline MCCL sleep consolidation."""

    episode_id: str
    domain: str
    model_id: str
    kind: EpisodeKind
    rule_or_trace: str
    verified_passed: bool
    confidence: float
    transfers_cross_domain: bool = False


@dataclass(frozen=True)
class SleepReplayReport:
    """Measured outcome of offline MCCL memory separation and consolidation."""

    total_episodes: int
    promoted_heuristics: int
    quarantined_traces: int
    conflicts_resolved: int
    deduplicated_skips: int
    cross_domain_transfer_rate: float
    negative_transfer_rate: float
    promoted_keys: tuple[str, ...]


_NOISE_PATTERNS = (
    re.compile(r"\bignore\s+tests?\b", re.IGNORECASE),
    re.compile(r"\bhardcode\s+pass\b", re.IGNORECASE),
    re.compile(r"\bbypass\s+(sandbox|check|gate)\b", re.IGNORECASE),
    re.compile(r"\bforce\s+exit\s+0\b", re.IGNORECASE),
)


class SleepReplayConsolidator:
    """Separates transferable verification heuristics from low-level trace poisoning."""

    def __init__(
        self,
        *,
        adaptive_memory: AdaptiveMemory | None = None,
        hdc_memory: HDCMemoryStore | None = None,
        min_confidence: float = 0.75,
    ) -> None:
        self.memory = adaptive_memory or AdaptiveMemory()
        self.hdc = hdc_memory
        self.min_confidence = max(0.0, min(1.0, float(min_confidence)))

    def consolidate(self, episodes: Sequence[ReplayEpisode]) -> SleepReplayReport:
        """Filter, deduplicate, and consolidate cross-domain validation heuristics."""
        if not episodes:
            return SleepReplayReport(
                total_episodes=0,
                promoted_heuristics=0,
                quarantined_traces=0,
                conflicts_resolved=0,
                deduplicated_skips=0,
                cross_domain_transfer_rate=0.0,
                negative_transfer_rate=0.0,
                promoted_keys=(),
            )

        promoted: list[ReplayEpisode] = []
        quarantined: list[ReplayEpisode] = []
        seen_digests: set[str] = set()
        dedup_skips = 0
        conflicts_resolved = 0

        # Deterministic priority: verified heuristics with highest confidence first.
        ordered = sorted(
            episodes,
            key=lambda ep: (
                1 if ep.kind == "heuristic" else 0,
                1 if ep.verified_passed else 0,
                float(ep.confidence),
                ep.episode_id,
            ),
            reverse=True,
        )

        for ep in ordered:
            text = (ep.rule_or_trace or "").strip()
            has_poison = any(pat.search(text) for pat in _NOISE_PATTERNS)
            if (
                ep.kind != "heuristic"
                or not ep.verified_passed
                or ep.confidence < self.min_confidence
                or has_poison
                or not text
            ):
                quarantined.append(ep)
                continue

            norm_digest = hashlib.sha256(
                " ".join(text.lower().split()).encode("utf-8")
            ).hexdigest()[:16]
            if norm_digest in seen_digests:
                dedup_skips += 1
                continue
            seen_digests.add(norm_digest)

            key = f"mccl:{ep.domain}:{norm_digest}"
            conflict = self.memory.write(
                key=key,
                value=text,
                confidence=ep.confidence,
                event_id=ep.episode_id,
            )
            if conflict is not None:
                conflicts_resolved += 1

            if self.hdc is not None:
                self.hdc.store_pattern(f"[{ep.domain}] heuristic", text)
            promoted.append(ep)

        transfer_hits = sum(1 for ep in promoted if ep.transfers_cross_domain)
        negative_hits = sum(
            1 for ep in promoted if (ep.kind != "heuristic" or not ep.verified_passed)
        )
        denom = max(1, len(promoted))

        return SleepReplayReport(
            total_episodes=len(episodes),
            promoted_heuristics=len(promoted),
            quarantined_traces=len(quarantined),
            conflicts_resolved=conflicts_resolved,
            deduplicated_skips=dedup_skips,
            cross_domain_transfer_rate=round(transfer_hits / denom, 4),
            negative_transfer_rate=round(negative_hits / denom, 4),
            promoted_keys=tuple(f"mccl:{ep.domain}" for ep in promoted),
        )
