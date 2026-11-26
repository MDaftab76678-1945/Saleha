"""Externalized Knowledge Grounding & Test-Time Search Engine for ENRI.

Replaces parametric weight memorization with:
1. Externalized structured knowledge (language semantics, topology graph, HDC memory).
2. Test-Time Best-of-N search + physical verification (small generator + search > single-shot).
3. Experience compounding: verified solutions are bound into HDC + topology for O(1) recall.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Sequence, Tuple

from saleha.core.enri.resource_controller import ResourceController
from saleha.core.enri.topology_engine import TopologyEngine
from saleha.core.knowledge.language_core import brief_for_goal
from saleha.core.memory.hdc_memory import HDCMemoryStore


@dataclass(frozen=True)
class KnowledgeContext:
    """Externalized knowledge retrieved before generation or search."""

    goal: str
    language_brief: str
    recalled_solution: Optional[str]
    recalled_score: float
    topology_neighbors: Tuple[str, ...]


@dataclass(frozen=True)
class SearchVerifyResult:
    """Outcome of Test-Time Best-of-N search and experience compounding."""

    solved: bool
    solution: Optional[str]
    attempts: int
    recalled_from_hdc: bool
    compounded: bool


class ENRIKnowledgeEngine:
    """Externalized knowledge + test-time search + experience compounding."""

    def __init__(
        self,
        hdc: HDCMemoryStore,
        topology: TopologyEngine,
        resources: ResourceController,
        repo_root: Optional[Path] = None,
    ) -> None:
        self.hdc = hdc
        self.topology = topology
        self.resources = resources
        self.repo_root = repo_root or Path(".")

    def ground_external_knowledge(self, goal: str) -> KnowledgeContext:
        """Retrieve externalized language semantics, HDC recall, and topology context."""
        lang_brief = brief_for_goal(str(self.repo_root), goal, max_languages=2)
        matches = self.hdc.query_memory(goal, top_k=1)
        recalled_sol: Optional[str] = None
        recalled_score = 0.0
        if matches:
            score, record = matches[0]
            if float(score) >= 0.45:
                recalled_sol = str(record.get("fix_pattern", "")) or None
                recalled_score = float(score)

        neighbors = tuple(
            f"{edge.relation}->{edge.target}"
            for edge in self.topology.neighbors("enri_knowledge")
        )
        return KnowledgeContext(
            goal=goal,
            language_brief=lang_brief,
            recalled_solution=recalled_sol,
            recalled_score=recalled_score,
            topology_neighbors=neighbors,
        )

    def search_and_verify(
        self,
        goal: str,
        candidates: Sequence[str],
        verifier: Callable[[str], bool],
        cost_per_attempt: float = 0.5,
    ) -> SearchVerifyResult:
        """Recall from HDC if verified, else search candidates against verifier and compound."""
        grounded = self.ground_external_knowledge(goal)
        if grounded.recalled_solution is not None and verifier(grounded.recalled_solution):
            return SearchVerifyResult(
                solved=True,
                solution=grounded.recalled_solution,
                attempts=0,
                recalled_from_hdc=True,
                compounded=False,
            )

        attempts = 0
        for candidate in candidates:
            if not self.resources.can_consume(cost_per_attempt):
                break
            self.resources.consume(cost_per_attempt)
            attempts += 1
            if verifier(candidate):
                self.hdc.store_pattern(goal, candidate)
                self.topology.upsert_edge(
                    source="enri_knowledge",
                    target=goal[:48],
                    relation="verified_solution",
                    weight=1.0,
                )
                return SearchVerifyResult(
                    solved=True,
                    solution=candidate,
                    attempts=attempts,
                    recalled_from_hdc=False,
                    compounded=True,
                )

        return SearchVerifyResult(
            solved=False,
            solution=None,
            attempts=attempts,
            recalled_from_hdc=False,
            compounded=False,
        )
