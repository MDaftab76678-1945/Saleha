"""
Saleha Core: Topology-Aware Dynamic Model & Swarm Router (EGAR)

Selects and configures computational topology based on task complexity, uncertainty,
token budget, and formal verification requirements.

Optimization Objective:
    J(pi) = alpha * C(pi) + beta * L(pi) + gamma * R(pi) + delta * U(pi)
where:
    C(pi): Token and compute cost
    L(pi): Expected latency delay
    R(pi): Probability of unverified failure
    U(pi): Unresolved epistemic uncertainty

Topologies Supported:
1. LINEAR_PIPELINE: Fast sequential execution for well-defined mechanical edits (Coder -> TestRunner).
2. ADVERSARIAL_BIPARTITE: Game-theoretic search (Prover <-> Counterexample Hunter -> SMT Verifier).
3. RECURSIVE_DECOMPOSITION: Hierarchical multi-agent tree for open-ended or frontier exploration.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class TopologyType(str, Enum):
    """Execution topology chosen for the task graph."""

    LINEAR_PIPELINE = "linear_pipeline"
    ADVERSARIAL_BIPARTITE = "adversarial_bipartite"
    RECURSIVE_DECOMPOSITION = "recursive_decomposition"


@dataclass
class CandidatePath:
    """A candidate computational execution path through models and verifiers."""

    name: str
    topology: TopologyType
    designated_engines: List[str]
    estimated_tokens: int
    estimated_latency_ms: float
    failure_risk: float  # 0.0 to 1.0; empirical when risk_measured else a prior
    uncertainty: float   # 0.0 to 1.0; prior assumption, not measured
    risk_measured: bool = False


@dataclass
class RoutingPlan:
    """The optimal routing and computational topology decision."""

    task_id: str
    topology: TopologyType
    selected_path: str
    designated_engines: List[str]
    objective_score: float
    estimated_tokens: int
    estimated_latency_ms: float
    explanation: str
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "topology": self.topology.value,
            "selected_path": self.selected_path,
            "designated_engines": self.designated_engines,
            "objective_score": self.objective_score,
            "estimated_tokens": self.estimated_tokens,
            "estimated_latency_ms": self.estimated_latency_ms,
            "explanation": self.explanation,
            "metadata": self.metadata,
        }


class DynamicTopologyRouter:
    """Calculates optimal swarm topology and engine routing via multi-objective loss."""

    def __init__(
        self,
        alpha: float = 0.25,  # Cost weight
        beta: float = 0.15,   # Latency weight
        gamma: float = 0.35,  # Failure risk weight (safety-first)
        delta: float = 0.25,  # Uncertainty reduction weight
    ) -> None:
        if min(alpha, beta, gamma, delta) < 0:
            raise ValueError("objective weights must be non-negative")
        self.alpha = alpha
        self.beta = beta
        self.gamma = gamma
        self.delta = delta
        self._outcomes: Dict[str, List[bool]] = {}
        self.min_risk_samples = 5

    def record_outcome(self, path_name: str, succeeded: bool) -> None:
        """Records a real run outcome for a routing path."""
        self._outcomes.setdefault(path_name, []).append(bool(succeeded))

    def observed_failure_risk(self, path_name: str) -> Optional[float]:
        """Empirical failure rate, or None until min_risk_samples runs exist."""
        runs = self._outcomes.get(path_name, [])
        if len(runs) < self.min_risk_samples:
            return None
        failures = sum(1 for ok in runs if not ok)
        return failures / len(runs)

    def compute_objective(self, path: CandidatePath) -> float:
        """Evaluates J(pi) = alpha * C + beta * L + gamma * R + delta * U."""
        # Normalize cost (assuming max reasonable tokens = 50,000)
        norm_cost = min(path.estimated_tokens / 50000.0, 1.0)
        # Normalize latency (assuming max reasonable latency = 10,000ms)
        norm_latency = min(path.estimated_latency_ms / 10000.0, 1.0)
        norm_risk = min(max(path.failure_risk, 0.0), 1.0)
        norm_uncertainty = min(max(path.uncertainty, 0.0), 1.0)

        score = (
            self.alpha * norm_cost
            + self.beta * norm_latency
            + self.gamma * norm_risk
            + self.delta * norm_uncertainty
        )
        return score

    def route_task(
        self,
        task_id: str,
        task_type: str,
        complexity_hint: float = 0.5,
        token_budget_limit: int = 100000,
    ) -> RoutingPlan:
        """Selects the best topology and assigns specialized engines."""
        candidate_paths: List[CandidatePath] = []

        # 1. Fast Linear Path
        candidate_paths.append(
            CandidatePath(
                name="fast_linear",
                topology=TopologyType.LINEAR_PIPELINE,
                designated_engines=["qwen2.5-coder:3b", "pytest_runner"],
                estimated_tokens=800,
                estimated_latency_ms=450.0,
                # Prior assumptions (unmeasured); replaced by observed outcomes
                # once record_outcome() has enough samples for this path.
                failure_risk=0.35 if complexity_hint > 0.4 else 0.05,
                uncertainty=0.4 if complexity_hint > 0.4 else 0.1,
            )
        )

        # 2. Adversarial Bipartite Path (Prover <-> Counterexample Hunter -> Z3 SMT)
        candidate_paths.append(
            CandidatePath(
                name="adversarial_bipartite",
                topology=TopologyType.ADVERSARIAL_BIPARTITE,
                designated_engines=["qwen3.5:4b", "z3_smt_solver", "lean4_kernel"],
                estimated_tokens=3500,
                estimated_latency_ms=1800.0,
                failure_risk=0.04,  # Prior assumption; NOT derived from measured runs
                uncertainty=0.05,
            )
        )

        # 3. Recursive Decomposition Path (Hierarchical Search Swarm)
        candidate_paths.append(
            CandidatePath(
                name="recursive_swarm",
                topology=TopologyType.RECURSIVE_DECOMPOSITION,
                designated_engines=[
                    "qwen3.5:4b",
                    "qwen2.5-coder:3b",
                    "z3_smt_solver",
                    "lean4_kernel",
                    "ast_indexer",
                ],
                estimated_tokens=12000,
                estimated_latency_ms=5200.0,
                failure_risk=0.01,
                uncertainty=0.02,
            )
        )

        # Replace prior failure risk with measured risk where enough runs exist.
        measured_paths: List[str] = []
        for path in candidate_paths:
            observed = self.observed_failure_risk(path.name)
            if observed is not None:
                path.failure_risk = observed
                path.risk_measured = True
                measured_paths.append(path.name)

        # Filter paths exceeding budget
        valid_paths = [p for p in candidate_paths if p.estimated_tokens <= token_budget_limit]
        if not valid_paths:
            valid_paths = [candidate_paths[0]]  # Fallback to minimal path

        # Calculate scores and pick minimum J(pi)
        scored_paths: List[Tuple[float, CandidatePath]] = [
            (self.compute_objective(p), p) for p in valid_paths
        ]
        scored_paths.sort(key=lambda item: item[0])

        best_score, best_path = scored_paths[0]

        # Generate human-readable explanation
        explanation = (
            f"Selected {best_path.topology.value} ({best_path.name}) with objective loss {best_score:.3f}. "
            f"Engines: {', '.join(best_path.designated_engines)}. Estimated cost: {best_path.estimated_tokens} tokens."
        )

        return RoutingPlan(
            task_id=task_id,
            topology=best_path.topology,
            selected_path=best_path.name,
            designated_engines=best_path.designated_engines,
            objective_score=best_score,
            estimated_tokens=best_path.estimated_tokens,
            estimated_latency_ms=best_path.estimated_latency_ms,
            explanation=explanation,
            metadata={
                "candidate_count": len(candidate_paths),
                "complexity_hint": complexity_hint,
                "risk_measured": best_path.risk_measured,
                "measured_paths": measured_paths,
                "latency_basis": "static_prior_not_measured",
                "uncertainty_basis": "static_prior_not_measured",
            },
        )
