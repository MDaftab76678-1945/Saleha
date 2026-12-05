"""Saleha evolving herself: a DNA change is promoted only after a twin measures it.

One loop, no shortcuts:

1. A change becomes a candidate genome under the active parent.
2. The candidate and the active baseline both run the caller's check in the
   Digital Twin (disposable copies, bounded timeout).
3. Only a measured pass promotes the candidate, and the promotion records the
   comparison as evidence. A regression, a refusal, a timeout, or an identical
   genome leaves the active genome untouched.

The engine never invents a check and never promotes on a claim. When the twin
cannot run it returns ``did_run=False``; when the store refuses the promotion
after a measured pass it says so instead of reporting success.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional

from saleha.core.identity.digital_dna import DNAError, DNAStore, DNAStoreError
from saleha.core.identity.digital_twin import (
    DigitalTwinRunner,
    TwinCheck,
    TwinComparison,
)


@dataclass(frozen=True)
class EvolutionResult:
    did_run: bool
    measured: bool
    promoted: bool
    reason: str
    baseline_id: Optional[str]
    candidate_id: Optional[str]
    comparison: Optional[TwinComparison]

    def as_dict(self) -> Dict[str, Any]:
        return {
            "did_run": self.did_run,
            "measured": self.measured,
            "promoted": self.promoted,
            "reason": self.reason,
            "baseline_id": self.baseline_id,
            "candidate_id": self.candidate_id,
            "comparison": self.comparison.as_dict() if self.comparison else None,
        }


class SelfEvolutionEngine:
    """Propose a genome, measure it in the twin, and promote on evidence."""

    def __init__(self, store: DNAStore, twin: Optional[DigitalTwinRunner] = None):
        self.store = store
        self.twin = twin or DigitalTwinRunner()

    def propose(
        self,
        changes: Mapping[str, Any],
        check: TwinCheck,
        parent_id: Optional[str] = None,
        author: str = "saleha",
        notes: str = "",
        promote: bool = True,
    ) -> EvolutionResult:
        try:
            parent = self.store.load(parent_id) if parent_id else self.store.active()
        except DNAError as exc:
            return self._refused(f"cannot load the parent genome: {exc}")
        if parent is None:
            return self._refused(
                "no active genome to evolve; run `saleha dna init` before self-evolution"
            )
        try:
            candidate = self.store.evolve(
                parent.genome_id, changes, author=author, notes=notes
            )
        except DNAError as exc:
            return EvolutionResult(
                did_run=False,
                measured=False,
                promoted=False,
                reason=f"candidate refused: {exc}",
                baseline_id=parent.genome_id,
                candidate_id=None,
                comparison=None,
            )

        comparison = self.twin.compare(parent, candidate, check)
        if not comparison.did_run:
            return EvolutionResult(
                did_run=False,
                measured=False,
                promoted=False,
                reason=f"twin did not run: {comparison.reason}",
                baseline_id=parent.genome_id,
                candidate_id=candidate.genome_id,
                comparison=comparison,
            )
        if not comparison.promoted:
            return EvolutionResult(
                did_run=True,
                measured=True,
                promoted=False,
                reason=comparison.reason,
                baseline_id=parent.genome_id,
                candidate_id=candidate.genome_id,
                comparison=comparison,
            )
        if not promote:
            return EvolutionResult(
                did_run=True,
                measured=True,
                promoted=False,
                reason="the twin measured a pass; promotion skipped because promote=False",
                baseline_id=parent.genome_id,
                candidate_id=candidate.genome_id,
                comparison=comparison,
            )

        reason = notes.strip() or "candidate kept the baseline check green in the Digital Twin"
        try:
            self.store.promote(candidate.genome_id, comparison.as_dict(), author=author, reason=reason)
        except DNAStoreError as exc:
            return EvolutionResult(
                did_run=True,
                measured=True,
                promoted=False,
                reason=f"twin measured a pass but the store refused promotion: {exc}",
                baseline_id=parent.genome_id,
                candidate_id=candidate.genome_id,
                comparison=comparison,
            )
        return EvolutionResult(
            did_run=True,
            measured=True,
            promoted=True,
            reason=reason,
            baseline_id=parent.genome_id,
            candidate_id=candidate.genome_id,
            comparison=comparison,
        )

    @staticmethod
    def _refused(reason: str) -> EvolutionResult:
        return EvolutionResult(
            did_run=False,
            measured=False,
            promoted=False,
            reason=reason,
            baseline_id=None,
            candidate_id=None,
            comparison=None,
        )
