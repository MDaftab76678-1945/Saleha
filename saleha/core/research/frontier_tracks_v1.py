"""New v1.0 Executable Specifications for Unrecovered Historical Workstreams.

IMPORTANT PROVENANCE NOTE:
Original chat transcripts for NAIF v0.1, CQ v0.1, RTRH v0.9, Nerul Quantum, WS-14,
and WS-15 were not recovered from the repository. The classes below are NEW v1.0
engineering implementations authored from scratch -- they are NOT claimed to be
the lost historical definitions, and contain zero fabricated external datasets or
claims of physical/quantum advantage.
"""

from __future__ import annotations

import cmath
import hashlib
import math
import random
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

# ============================================================================
# 1. NAIF v1.0 -- Normalized Adaptive Intelligence Framework
# ============================================================================


@dataclass
class NAIFState:
    weights: Dict[str, float]
    scores: Dict[str, float]
    step: int = 0
    history: List[float] = field(default_factory=list)


class NAIFEngine:
    """Maintains normalized adaptive weights over signals with bounded updates."""

    def __init__(self, initial_weights: Dict[str, float], learning_rate: float = 0.2) -> None:
        if not initial_weights:
            raise ValueError("initial_weights must be non-empty")
        if not (0.0 < learning_rate <= 1.0):
            raise ValueError("learning_rate must be in (0.0, 1.0]")
        self.learning_rate = learning_rate
        self.state = NAIFState(
            weights=self._normalize(initial_weights),
            scores={k: 0.0 for k in initial_weights},
            step=0,
        )

    @staticmethod
    def _normalize(weights: Dict[str, float]) -> Dict[str, float]:
        clipped = {k: max(1e-6, float(v)) for k, v in weights.items()}
        total = sum(clipped.values())
        return {k: v / total for k, v in clipped.items()}

    def update(self, signal_scores: Dict[str, float]) -> float:
        """Updates normalized weights using observed bounded scores in [0.0, 1.0]."""
        for key in self.state.weights:
            if key in signal_scores:
                val = max(0.0, min(1.0, float(signal_scores[key])))
                self.state.scores[key] = val
                self.state.weights[key] *= 1.0 + self.learning_rate * (val - 0.5)
        self.state.weights = self._normalize(self.state.weights)
        composite = sum(self.state.weights[k] * self.state.scores[k] for k in self.state.weights)
        self.state.step += 1
        self.state.history.append(round(composite, 6))
        return round(composite, 6)


# ============================================================================
# 2. CQ v1.0 -- Calibrated Quality / Confidence Quotient
# ============================================================================


@dataclass
class CQReport:
    quality_score: float
    brier_score: float
    overconfident_claims: int
    quotient: float
    calibrated: bool


class CQEngine:
    """Computes calibrated quality quotient penalizing overconfident errors."""

    @staticmethod
    def evaluate(
        correctness: float,
        reproducibility: float,
        evidence_coverage: float,
        predictions: List[Tuple[float, bool]],
    ) -> CQReport:
        for name, val in (
            ("correctness", correctness),
            ("reproducibility", reproducibility),
            ("evidence_coverage", evidence_coverage),
        ):
            if not (0.0 <= val <= 1.0):
                raise ValueError(f"{name} must be in [0.0, 1.0], got {val}")
        base_q = (0.45 * correctness) + (0.30 * reproducibility) + (0.25 * evidence_coverage)
        if predictions:
            brier = sum((max(0.0, min(1.0, p)) - (1.0 if y else 0.0)) ** 2 for p, y in predictions) / len(predictions)
            overconf = sum(1 for p, y in predictions if p >= 0.8 and not y)
        else:
            brier = 0.0
            overconf = 0
        quotient = max(0.0, min(1.0, base_q * (1.0 - 0.5 * brier)))
        return CQReport(
            quality_score=round(base_q, 4),
            brier_score=round(brier, 4),
            overconfident_claims=overconf,
            quotient=round(quotient, 4),
            calibrated=(brier <= 0.15 and overconf == 0),
        )


# ============================================================================
# 3. RTRH v1.0 -- Formal Discrete Transition System Simulator
# ============================================================================


@dataclass(frozen=True)
class RTRHSystemState:
    t_physical: float
    n_order: int
    observer_id: str
    values: Tuple[float, ...]


class RTRHSimulator:
    """Formal discrete-time transition simulator checking conservation invariants.

    Computational model only; not a claim of physical reality theory.
    """

    def __init__(
        self,
        initial_values: Tuple[float, ...],
        invariant_fn: Callable[[Tuple[float, ...]], float],
        tolerance: float = 1e-6,
    ) -> None:
        self._invariant_fn = invariant_fn
        self._tolerance = tolerance
        self.baseline_invariant = float(invariant_fn(initial_values))
        self.trajectory: List[RTRHSystemState] = [
            RTRHSystemState(t_physical=0.0, n_order=0, observer_id="origin", values=initial_values)
        ]

    def step(
        self,
        transition_fn: Callable[[Tuple[float, ...]], Tuple[float, ...]],
        dt_physical: float,
        observer_id: str,
    ) -> Tuple[RTRHSystemState, bool]:
        """Applies one transition and reports whether the conservation invariant holds."""
        prev = self.trajectory[-1]
        nxt_vals = transition_fn(prev.values)
        if len(nxt_vals) != len(prev.values):
            raise ValueError("Transition must preserve state dimensionality")
        nxt_inv = float(self._invariant_fn(nxt_vals))
        conserved = abs(nxt_inv - self.baseline_invariant) <= self._tolerance
        state = RTRHSystemState(
            t_physical=round(prev.t_physical + dt_physical, 6),
            n_order=prev.n_order + 1,
            observer_id=observer_id,
            values=nxt_vals,
        )
        self.trajectory.append(state)
        return state, conserved


# ============================================================================
# 4. Nerul Quantum v1.0 -- Classical Statevector Simulator (1-6 qubits)
# ============================================================================


class NerulQuantumSim:
    """Exact pure-Python statevector simulator (no quantum advantage claimed)."""

    def __init__(self, num_qubits: int) -> None:
        if not (1 <= num_qubits <= 6):
            raise ValueError("num_qubits must be between 1 and 6 for local statevector simulation")
        self.num_qubits = num_qubits
        self.dim = 1 << num_qubits
        self.amplitudes: List[complex] = [0j] * self.dim
        self.amplitudes[0] = 1.0 + 0j

    def _apply_single(self, target: int, m00: complex, m01: complex, m10: complex, m11: complex) -> None:
        if not (0 <= target < self.num_qubits):
            raise IndexError(f"target qubit {target} out of range")
        bit = 1 << target
        nxt = list(self.amplitudes)
        for i in range(self.dim):
            if (i & bit) == 0:
                j = i | bit
                a0, a1 = self.amplitudes[i], self.amplitudes[j]
                nxt[i] = m00 * a0 + m01 * a1
                nxt[j] = m10 * a0 + m11 * a1
        self.amplitudes = nxt

    def h(self, target: int) -> None:
        s = 1.0 / math.sqrt(2.0)
        self._apply_single(target, s, s, s, -s)

    def x(self, target: int) -> None:
        self._apply_single(target, 0, 1, 1, 0)

    def z(self, target: int) -> None:
        self._apply_single(target, 1, 0, 0, -1)

    def ry(self, target: int, theta: float) -> None:
        c = math.cos(theta / 2.0)
        s = math.sin(theta / 2.0)
        self._apply_single(target, c, -s, s, c)

    def rx(self, target: int, theta: float) -> None:
        c = math.cos(theta / 2.0)
        s = -1j * math.sin(theta / 2.0)
        self._apply_single(target, c, s, s, c)

    def cnot(self, control: int, target: int) -> None:
        if control == target:
            raise ValueError("control and target must differ")
        if not (0 <= control < self.num_qubits and 0 <= target < self.num_qubits):
            raise IndexError("qubit index out of range")
        c_bit = 1 << control
        t_bit = 1 << target
        nxt = list(self.amplitudes)
        for i in range(self.dim):
            if (i & c_bit) and not (i & t_bit):
                j = i | t_bit
                nxt[i], nxt[j] = self.amplitudes[j], self.amplitudes[i]
        self.amplitudes = nxt

    def probabilities(self) -> Dict[str, float]:
        probs: Dict[str, float] = {}
        for i, amp in enumerate(self.amplitudes):
            p = abs(amp) ** 2
            if p > 1e-12:
                label = format(i, f"0{self.num_qubits}b")
                probs[label] = round(p, 8)
        return probs

    def sample(self, shots: int = 100, seed: int = 42) -> Dict[str, int]:
        rng = random.Random(seed)
        weights = [abs(a) ** 2 for a in self.amplitudes]
        labels = [format(i, f"0{self.num_qubits}b") for i in range(self.dim)]
        counts: Dict[str, int] = {}
        for idx in rng.choices(range(self.dim), weights=weights, k=shots):
            lbl = labels[idx]
            counts[lbl] = counts.get(lbl, 0) + 1
        return counts

    def norm(self) -> float:
        return math.sqrt(sum((a.real * a.real + a.imag * a.imag) for a in self.amplitudes))

    def phase_coherence(self, basis_index: int) -> float:
        return round(cmath.phase(self.amplitudes[basis_index]), 6)


# ============================================================================
# 5. WS-14 -- Structured AI Outcome Evidence Analyzer
# ============================================================================


@dataclass(frozen=True)
class OutcomeStudyRecord:
    study_id: str
    domain: str
    sample_size: int
    effect_size: float
    controlled: bool
    replicated: bool


@dataclass
class EvidenceSynthesis:
    study_count: int
    total_sample_size: int
    weighted_effect_size: float
    controlled_fraction: float
    replicated_fraction: float
    strength_label: str  # "insufficient", "preliminary", "moderate", "strong"


class AIOutcomeEvidenceAnalyzer:
    """Aggregates empirical studies while separating controlled vs observational data."""

    def __init__(self) -> None:
        self.studies: List[OutcomeStudyRecord] = []

    def add_study(self, study: OutcomeStudyRecord) -> None:
        if study.sample_size <= 0:
            raise ValueError("sample_size must be positive")
        self.studies.append(study)

    def synthesize(self, domain: Optional[str] = None) -> EvidenceSynthesis:
        subset = [s for s in self.studies if domain is None or s.domain == domain]
        if not subset:
            return EvidenceSynthesis(0, 0, 0.0, 0.0, 0.0, "insufficient")
        total_n = sum(s.sample_size for s in subset)
        w_eff = sum(s.effect_size * s.sample_size for s in subset) / total_n
        ctrl_frac = sum(1 for s in subset if s.controlled) / len(subset)
        rep_frac = sum(1 for s in subset if s.replicated) / len(subset)

        if len(subset) >= 3 and ctrl_frac >= 0.66 and rep_frac >= 0.66:
            label = "strong"
        elif ctrl_frac >= 0.5 and rep_frac >= 0.33:
            label = "moderate"
        elif total_n >= 30:
            label = "preliminary"
        else:
            label = "insufficient"

        return EvidenceSynthesis(
            study_count=len(subset),
            total_sample_size=total_n,
            weighted_effect_size=round(w_eff, 4),
            controlled_fraction=round(ctrl_frac, 4),
            replicated_fraction=round(rep_frac, 4),
            strength_label=label,
        )


# ============================================================================
# 6. WS-15 -- Information Provenance & Claim Integrity Ledger
# ============================================================================


@dataclass
class ProvenanceClaim:
    claim_id: str
    statement: str
    source_id: str
    content_hash: str
    corroborating_sources: List[str] = field(default_factory=list)
    disputing_sources: List[str] = field(default_factory=list)
    status: str = "unverified"  # "unverified", "corroborated", "contested", "tampered"


class ProvenanceIntegrityEngine:
    """Content-hashed claim ledger detecting tampering, corroboration, and disputes."""

    def __init__(self) -> None:
        self.claims: Dict[str, ProvenanceClaim] = {}

    @staticmethod
    def _hash_statement(statement: str, source_id: str) -> str:
        return hashlib.sha256(f"{source_id}:{statement}".encode("utf-8")).hexdigest()

    def register_claim(self, claim_id: str, statement: str, source_id: str) -> ProvenanceClaim:
        if claim_id in self.claims:
            raise ValueError(f"Claim '{claim_id}' already exists")
        rec = ProvenanceClaim(
            claim_id=claim_id,
            statement=statement,
            source_id=source_id,
            content_hash=self._hash_statement(statement, source_id),
            status="unverified",
        )
        self.claims[claim_id] = rec
        return rec

    def attest(self, claim_id: str, source_id: str, supports: bool) -> ProvenanceClaim:
        rec = self.claims.get(claim_id)
        if rec is None:
            raise KeyError(f"Claim '{claim_id}' not found")
        if source_id == rec.source_id:
            raise ValueError("Origin source cannot independently corroborate its own claim")
        if supports:
            if source_id not in rec.corroborating_sources:
                rec.corroborating_sources.append(source_id)
        elif source_id not in rec.disputing_sources:
            rec.disputing_sources.append(source_id)

        if rec.corroborating_sources and rec.disputing_sources:
            rec.status = "contested"
        elif len(rec.corroborating_sources) >= 2:
            rec.status = "corroborated"
        elif rec.disputing_sources:
            rec.status = "contested"
        else:
            rec.status = "unverified"
        return rec

    def verify_integrity(self, claim_id: str) -> bool:
        rec = self.claims.get(claim_id)
        if rec is None:
            raise KeyError(f"Claim '{claim_id}' not found")
        intact = rec.content_hash == self._hash_statement(rec.statement, rec.source_id)
        if not intact:
            rec.status = "tampered"
        return intact
