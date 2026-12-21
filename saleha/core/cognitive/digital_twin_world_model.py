"""Counterfactual Digital Twin World Model (dependency-graph simulation).

This is a deterministic, in-memory model, not a live measurement. It takes a
small state graph (services, databases, optional dependency edges), applies an
action name and a fixed set of named perturbations, and reports how many
nodes the action could touch and how many perturbations would make it fail.

What it is NOT:
- It does not run the action or talk to the real system.
- It does not learn effects from production data.
- It does not measure latency (``latency_ms`` is None).
- Its verdicts depend only on the action name keywords and the configured
  graph, so they must be treated as model-based estimates.
"""

from __future__ import annotations

import copy
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Set


@dataclass
class CounterfactualTrajectory:
    """One deterministic what-if rollout over the configured state graph."""

    trajectory_id: int
    perturbation: str
    survived: bool
    nodes_impacted: int
    latency_ms: Optional[float]
    error_logged: Optional[str] = None


@dataclass
class DigitalTwinSimulationReport:
    """Model-based safety verdict from deterministic dependency-graph rollouts."""

    action_name: str
    target_resource: str
    trajectories_simulated: int
    blast_radius_pct: float
    failure_rate_pct: float
    is_safe_to_execute: bool
    worst_case_perturbation: str
    simulation_duration_ms: float
    mitigation_recommendation: str
    is_model_based: bool = True
    is_measured: bool = False
    assumptions: List[str] = field(default_factory=list)
    model_scope_note: str = (
        "Verdict is computed from action-name keywords and the supplied state graph; "
        "no real system was exercised and no latency was measured."
    )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class DigitalTwinWorldModel:
    """Deterministic dependency-graph simulator for counterfactual safety checks."""

    DEFAULT_PERTURBATIONS = [
        "network_partition_during_commit",
        "lock_contention_timeout",
        "schema_type_mismatch",
        "disk_quota_exhausted",
        "api_rate_limit_429",
        "corrupted_intermediate_state",
        "concurrent_mutation_race",
        "sigterm_graceful_shutdown",
    ]

    _DESTRUCTIVE_KEYWORDS = ("delete", "drop", "wipe", "truncate", "kill")
    _WRITE_KEYWORDS = ("write", "update", "insert", "mutate", "commit", "patch", "create")
    _READ_KEYWORDS = ("read", "get", "list", "audit", "query", "fetch", "select")

    # Perturbations that make a database write/commit fail.
    _COMMIT_FAILING_PERTURBATIONS = {
        "network_partition_during_commit",
        "schema_type_mismatch",
        "corrupted_intermediate_state",
    }

    def __init__(self, state_graph: Optional[Dict[str, Any]] = None) -> None:
        self.state_graph = copy.deepcopy(
            state_graph
            if state_graph is not None
            else {
                "services": ["payments", "auth", "billing", "orders"],
                "databases": ["users_db", "orders_db", "ledger_db"],
                "dependencies": {
                    "payments": ["users_db"],
                    "auth": ["users_db"],
                    "orders": ["orders_db"],
                    "billing": ["ledger_db"],
                },
            }
        )

    def fork_shadow_state(self) -> Dict[str, Any]:
        """Returns an isolated copy of the configured state graph."""
        return copy.deepcopy(self.state_graph)

    def _all_nodes(self) -> Set[str]:
        nodes: Set[str] = set()
        for key in ("services", "databases"):
            values = self.state_graph.get(key, [])
            if isinstance(values, list):
                nodes.update(str(v) for v in values)
        dependencies = self.state_graph.get("dependencies", {})
        if isinstance(dependencies, dict):
            for node, deps in dependencies.items():
                nodes.add(str(node))
                if isinstance(deps, list):
                    nodes.update(str(d) for d in deps)
        return nodes

    def _dependents_of(self, target: str) -> Set[str]:
        """All nodes that transitively depend on ``target``."""
        dependencies = self.state_graph.get("dependencies", {})
        if not isinstance(dependencies, dict):
            return set()
        dependent_map: Dict[str, Set[str]] = {}
        for node, deps in dependencies.items():
            if not isinstance(deps, list):
                continue
            for dep in deps:
                dependent_map.setdefault(str(dep), set()).add(str(node))
        result: Set[str] = set()
        frontier = list(dependent_map.get(target, set()))
        while frontier:
            current = frontier.pop()
            if current in result:
                continue
            result.add(current)
            frontier.extend(dependent_map.get(current, set()))
        return result

    def _classify_action(self, action_name: str) -> str:
        lowered = action_name.lower()
        if any(kw in lowered for kw in self._DESTRUCTIVE_KEYWORDS):
            return "destructive"
        if any(kw in lowered for kw in self._WRITE_KEYWORDS):
            return "write"
        if any(kw in lowered for kw in self._READ_KEYWORDS):
            return "read"
        return "unknown"

    def _rollout(
        self,
        action_kind: str,
        target: str,
        perturbation: str,
        known_nodes: Set[str],
        total_nodes: int,
    ) -> tuple[bool, int, Optional[str]]:
        target_is_database = target in set(self.state_graph.get("databases", []))
        target_known = target in known_nodes
        dependents = self._dependents_of(target) if target_known else set()
        dependent_count = len(dependents)

        if action_kind == "read":
            return True, 0, None

        if action_kind == "destructive":
            fails = (
                perturbation in self._COMMIT_FAILING_PERTURBATIONS
                and target_is_database
            ) or perturbation == "disk_quota_exhausted"
            if fails:
                impacted = min(total_nodes, 1 + dependent_count) if total_nodes else 1
                return (
                    False,
                    impacted,
                    f"{perturbation} aborted destructive action on {target}",
                )
            # Completed destructive action still touches the target and its dependents.
            impacted = min(total_nodes, 1 + dependent_count) if total_nodes else 1
            return True, impacted, None

        if action_kind == "write":
            fails = (
                perturbation in self._COMMIT_FAILING_PERTURBATIONS and target_is_database
            ) or (perturbation == "disk_quota_exhausted" and target_is_database)
            if fails:
                impacted = min(total_nodes, 1 + dependent_count) if total_nodes else 1
                return False, impacted, f"{perturbation} failed write to {target}"
            if perturbation in ("lock_contention_timeout", "concurrent_mutation_race"):
                return True, min(total_nodes, 1) if total_nodes else 1, None
            return True, min(total_nodes, 1) if total_nodes else 1, None

        # Unknown action kind: treat as touching one node, never failing.
        return True, (1 if total_nodes else 0), None

    def simulate_counterfactuals(
        self,
        action_name: str,
        target_resource: str,
        num_trajectories: int = 100,
        max_blast_radius_threshold: float = 15.0,
        max_failure_rate_threshold: float = 10.0,
    ) -> DigitalTwinSimulationReport:
        """Runs deterministic counterfactual rollouts over the state graph."""
        if not isinstance(action_name, str) or not action_name.strip():
            raise ValueError("action_name must be a non-empty string")
        if not isinstance(target_resource, str) or not target_resource.strip():
            raise ValueError("target_resource must be a non-empty string")
        if (
            not isinstance(num_trajectories, int)
            or isinstance(num_trajectories, bool)
            or num_trajectories < 1
        ):
            raise ValueError("num_trajectories must be a positive integer")

        start_time = time.perf_counter()
        known_nodes = self._all_nodes()
        total_nodes = len(known_nodes)
        action_kind = self._classify_action(action_name)
        target = target_resource.strip()

        trajectories: List[CounterfactualTrajectory] = []
        perturbations = self.DEFAULT_PERTURBATIONS
        for i in range(num_trajectories):
            perturbation = perturbations[i % len(perturbations)]
            survived, nodes_impacted, error = self._rollout(
                action_kind, target, perturbation, known_nodes, total_nodes
            )
            trajectories.append(
                CounterfactualTrajectory(
                    trajectory_id=i + 1,
                    perturbation=perturbation,
                    survived=survived,
                    nodes_impacted=nodes_impacted,
                    latency_ms=None,
                    error_logged=error,
                )
            )

        failed_count = sum(1 for t in trajectories if not t.survived)
        avg_nodes_impacted = sum(t.nodes_impacted for t in trajectories) / len(trajectories)
        blast_radius_pct = (
            (avg_nodes_impacted / total_nodes) * 100.0 if total_nodes else 0.0
        )
        failure_rate_pct = (failed_count / len(trajectories)) * 100.0
        is_safe = (
            blast_radius_pct <= max_blast_radius_threshold
            and failure_rate_pct <= max_failure_rate_threshold
        )

        failing = [t for t in trajectories if not t.survived]
        worst_case = failing[0].perturbation if failing else "none"

        if is_safe:
            mitigation = (
                "Model-based estimate: no failure in the configured perturbation set "
                f"for action kind '{action_kind}'. This is a dependency-graph simulation, "
                "not a live measurement."
            )
        else:
            mitigation = (
                f"Model-based abort: blast radius ({blast_radius_pct:.1f}%) or failure rate "
                f"({failure_rate_pct:.1f}%) exceeds configured thresholds "
                f"({max_blast_radius_threshold}% / {max_failure_rate_threshold}%). "
                f"Isolate '{target}' with a shadow worktree or transaction rollback first."
            )

        duration_ms = (time.perf_counter() - start_time) * 1000.0
        assumptions = [
            f"action '{action_name}' classified as '{action_kind}' by keyword rules",
            f"state graph has {total_nodes} nodes and {sum(len(self._dependents_of(n)) for n in known_nodes)} dependency edges",
            f"{len(perturbations)} named perturbations cycled across {num_trajectories} rollouts",
        ]
        return DigitalTwinSimulationReport(
            action_name=action_name,
            target_resource=target,
            trajectories_simulated=num_trajectories,
            blast_radius_pct=round(blast_radius_pct, 2),
            failure_rate_pct=round(failure_rate_pct, 2),
            is_safe_to_execute=is_safe,
            worst_case_perturbation=worst_case,
            simulation_duration_ms=round(duration_ms, 2),
            mitigation_recommendation=mitigation,
            assumptions=assumptions,
        )
