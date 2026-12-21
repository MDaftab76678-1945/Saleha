"""
Unit tests for Saleha EGAR (Evidence-Gated Adaptive Runtime) and REA Architecture.
Validates:
1. EvidenceGraph (DAG soundness, cycle prevention, refutation cascading).
2. FencingTokenManager (Monotonicity, epoch lease safety, stale token rejection).
3. SemanticBridgeCompiler (Obligation extraction, vacuity rejection, Lean 4 coverage).
4. DynamicTopologyRouter (Multi-objective optimization J(pi), topology selection).
5. AutonomousConjectureProver integration (Verified receipts backed by evidence DAG).
"""

from __future__ import annotations

import time

import pytest

from saleha.core.research.millennium_os.autonomous_prover import (
    AutonomousConjectureProver,
)
from saleha.core.research.millennium_os.contracts import (
    MillenniumDomain,
)
from saleha.core.swarm.dynamic_topology_router import (
    DynamicTopologyRouter,
    TopologyType,
)
from saleha.core.swarm.fencing_token import (
    FencingToken,
    FencingTokenManager,
    StaleFencingTokenError,
)
from saleha.core.verification.evidence_graph import (
    EvidenceGraph,
    EvidenceNode,
    EvidenceNodeType,
    EvidenceStatus,
)
from saleha.core.verification.semantic_bridge import (
    SemanticBridgeCompiler,
)


def test_evidence_graph_dag_and_cycle_prevention() -> None:
    graph = EvidenceGraph()

    n1 = EvidenceNode(
        node_id="n1",
        node_type=EvidenceNodeType.ASSUMPTION,
        content="Domain smooth manifold M",
        status=EvidenceStatus.VERIFIED,
    )
    n2 = EvidenceNode(
        node_id="n2",
        node_type=EvidenceNodeType.CLAIM,
        content="Energy decay on M",
        status=EvidenceStatus.HYPOTHESIZED,
    )
    n3 = EvidenceNode(
        node_id="n3",
        node_type=EvidenceNodeType.THEOREM,
        content="Global regularity",
        status=EvidenceStatus.HYPOTHESIZED,
    )

    graph.add_node(n1)
    graph.add_node(n2)
    graph.add_node(n3)

    graph.add_dependency(child_id="n2", parent_id="n1")
    graph.add_dependency(child_id="n3", parent_id="n2")

    assert graph.has_cycle() is False
    order = graph.topological_sort()
    assert order == ["n1", "n2", "n3"]

    # Self-loop must be rejected
    with pytest.raises(ValueError, match="Self-loop"):
        graph.add_dependency(child_id="n1", parent_id="n1")

    # Directed cycle must be rejected and rolled back
    with pytest.raises(ValueError, match="creates a cycle"):
        graph.add_dependency(child_id="n1", parent_id="n3")

    assert graph.has_cycle() is False


def test_evidence_graph_refutation_cascading() -> None:
    graph = EvidenceGraph()

    graph.add_node(EvidenceNode("root", EvidenceNodeType.ASSUMPTION, "Axiom 1", status=EvidenceStatus.VERIFIED))
    graph.add_node(EvidenceNode("lemma1", EvidenceNodeType.CLAIM, "Lemma 1", status=EvidenceStatus.VERIFIED))
    graph.add_node(EvidenceNode("lemma2", EvidenceNodeType.CLAIM, "Lemma 2", status=EvidenceStatus.VERIFIED))
    graph.add_node(EvidenceNode("main_thm", EvidenceNodeType.THEOREM, "Main Theorem", status=EvidenceStatus.VERIFIED))

    graph.add_dependency("lemma1", "root")
    graph.add_dependency("lemma2", "lemma1")
    graph.add_dependency("main_thm", "lemma2")

    # Path should initially be sound
    sound, msg, trace = graph.verify_path("main_thm")
    assert sound is True
    assert "main_thm" in trace

    # Now refute lemma1 with a concrete counterexample
    compromised = graph.refute_node("lemma1", counterexample={"x": -1.0}, refuter_id="z3_hunter")
    assert "lemma2" in compromised
    assert "main_thm" in compromised

    assert graph.nodes["lemma1"].status == EvidenceStatus.REFUTED
    assert graph.nodes["lemma2"].status == EvidenceStatus.COMPROMISED
    assert graph.nodes["main_thm"].status == EvidenceStatus.COMPROMISED

    # Verify path now fails closed
    sound_after, msg_after, _ = graph.verify_path("main_thm")
    assert sound_after is False
    assert "compromised" in msg_after.lower()


def test_fencing_token_monotonicity_and_lease_validation() -> None:
    mgr = FencingTokenManager()
    res = "code_workspace_task1"

    t1 = mgr.acquire_lease(res, worker_id="worker_A", ttl_seconds=5.0)
    assert t1.epoch == 1
    assert t1.token_id == 1

    t2 = mgr.acquire_lease(res, worker_id="worker_B", ttl_seconds=5.0)
    assert t2.epoch == 1
    assert t2.token_id == 2
    assert t2.token_id > t1.token_id  # Strict monotonicity

    # Commit with newer token t2 succeeds
    committed_val = []
    success, res_val = mgr.validate_and_commit(t2, lambda: committed_val.append("commit_t2"))
    assert success is True
    assert "commit_t2" in committed_val

    # Commit with older/stale token t1 must fail with StaleFencingTokenError
    with pytest.raises(StaleFencingTokenError, match="Commit rejected: Token 1 is <= last committed token 2"):
        mgr.validate_and_commit(t1, lambda: committed_val.append("commit_t1"))

    # Epoch advancement invalidates outstanding leases
    new_epoch = mgr.revoke_and_advance_epoch(res, reason="split_brain_prevention")
    assert new_epoch == 2

    # Attempting to commit with t2 under old epoch fails
    t3 = FencingToken(
        resource_id=res,
        worker_id="worker_C",
        epoch=1,
        token_id=3,
        issued_at=time.time(),
        expires_at=time.time() + 10.0,
    )
    with pytest.raises(StaleFencingTokenError, match="superseded by current epoch"):
        mgr.validate_and_commit(t3)


def test_semantic_bridge_compiler_and_vacuity_rejection() -> None:
    compiler = SemanticBridgeCompiler()

    spec = {
        "name": "NAVIER_STOKES_ENERGY_DECAY",
        "target_symbol": "energy",
        "relation": "monotonic_decay",
        "has_energy_decay": True,
        "requires_smoothness": True,
    }

    obligations = compiler.compile_spec(spec)
    assert len(obligations) >= 2
    obligation_ids = [ob.obligation_id for ob in obligations]
    assert "NAVIER_STOKES_ENERGY_DECAY_primary_bound" in obligation_ids
    assert "NAVIER_STOKES_ENERGY_DECAY_energy_decay" in obligation_ids

    # 1. Reject formal statement with 'sorry' stub
    fake_lean = """
    theorem navier_stokes_energy_fake (u : VelocityField) (t : Real) :
      energy u t <= energy u 0 := by
      sorry
    """
    receipt_sorry = compiler.verify_soundness(obligations, fake_lean)
    assert receipt_sorry.is_valid is False
    assert any("sorry" in v for v in receipt_sorry.vacuous_premises_detected)

    # 2. Reject vacuous contradiction in premises
    vacuous_lean = """
    theorem navier_stokes_energy_vacuous (h : False) (u : VelocityField) (t : Real) :
      energy u t <= energy u 0 := by
      contradiction
    """
    receipt_vacuous = compiler.verify_soundness(obligations, vacuous_lean)
    assert receipt_vacuous.is_valid is False
    assert len(receipt_vacuous.vacuous_premises_detected) >= 1

    # 3. Accept complete non-vacuous formal theorem covering symbols
    valid_lean = """
    theorem navier_stokes_energy_cegis_certified (u : VelocityField) (t : Real) (ht : 0 <= t) :
      energy u t <= energy u 0 * Real.exp (- t) := by
      apply energy_monotonic_decay_bound ht
    """
    receipt_valid = compiler.verify_soundness(obligations[:2], valid_lean)
    assert receipt_valid.is_valid is True
    assert receipt_valid.coverage_score == 1.0
    assert len(receipt_valid.provenance_digest) == 64


def test_dynamic_topology_router_selection() -> None:
    router = DynamicTopologyRouter(alpha=0.2, beta=0.2, gamma=0.4, delta=0.2)

    # Low complexity -> Fast Linear Pipeline
    plan_low = router.route_task("fix_syntax_typo", task_type="code_fix", complexity_hint=0.1)
    assert plan_low.topology == TopologyType.LINEAR_PIPELINE
    assert "qwen2.5-coder:3b" in plan_low.designated_engines

    # High complexity / Mathematical conjecture -> Adversarial Bipartite or Recursive
    plan_high = router.route_task("prove_bsd_conjecture", task_type="math_proof", complexity_hint=0.9)
    assert plan_high.topology in (TopologyType.ADVERSARIAL_BIPARTITE, TopologyType.RECURSIVE_DECOMPOSITION)
    assert "z3_smt_solver" in plan_high.designated_engines


def test_dynamic_topology_router_uses_measured_outcomes() -> None:
    router = DynamicTopologyRouter()
    first = router.route_task("fix_syntax_typo", task_type="code_fix", complexity_hint=0.1)
    assert first.metadata["risk_measured"] is False
    assert first.metadata["latency_basis"] == "static_prior_not_measured"
    assert router.observed_failure_risk("fast_linear") is None

    for _ in range(5):
        router.record_outcome("fast_linear", succeeded=False)
    assert router.observed_failure_risk("fast_linear") == 1.0
    second = router.route_task("fix_syntax_typo", task_type="code_fix", complexity_hint=0.1)
    assert "fast_linear" in second.metadata["measured_paths"]
    assert second.metadata["risk_measured"] is False  # selected path itself is unmeasured
    assert second.selected_path == "adversarial_bipartite"


def test_autonomous_prover_egar_integration() -> None:
    prover = AutonomousConjectureProver()
    report = prover.run_conjecture_proving_campaign(
        target_domains=[MillenniumDomain.BIRCH_SWINNERTON_DYER],
        generations=1,
    )

    assert report.theorems_proved == 1
    assert report.evidence_graph is not None

    # Inspect generated EvidenceGraph
    eg_data = report.evidence_graph
    assert eg_data["node_count"] >= 3
    assert eg_data["edge_count"] >= 1

    # Node IDs must include problem, counterexample, and verified theorem
    node_ids = [n["node_id"] for n in eg_data["nodes"]]
    assert "prob_birch_swinnerton_dyer" in node_ids
    assert "thm_bsd_hasse_bound" in node_ids

    # Check semantic bridge receipts
    assert len(report.semantic_bridge_receipts) >= 1
    receipt = report.semantic_bridge_receipts[0]
    assert receipt["is_valid"] is True
    assert receipt["coverage_score"] == 1.0
