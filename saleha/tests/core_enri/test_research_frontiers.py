"""Tests for ENRI v0.2 & 2025-2026 research frontiers (timescale, identity, MCCL, ReCAP, MCP)."""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.enri import (
    ComputationalIdentityChecker,
    ENRIGenome,
    ENRISimulator,
    HarnessRuleVariant,
    MultiTimescaleLoop,
    ReplayEpisode,
    SleepReplayConsolidator,
    default_enri_genome,
    run_coupled_rule_and_dna_coevolution,
)
from saleha.core.enri.experiments import (
    run_e13_timescale_identity_and_mccl,
    run_e14_coordination_topology_vs_scale,
)
from saleha.core.enri.recursive_evaluator import EvaluationMetrics
from saleha.core.memory.hdc_memory import HDCMemoryStore
from saleha.core.platform.mcp_server import SalehaMCPServer
from saleha.core.verification.pdr_rtv_engine import ReCAPContextGraph, TraceItem


def test_identity_invariant_blocks_stripped_capabilities_and_allows_safe_upgrade() -> None:
    checker = ComputationalIdentityChecker()
    base = default_enri_genome()

    unsafe = ENRIGenome(
        modules=("event_engine",),
        connections=base.connections,
        capabilities=("only_unsafe",),
        resource_limits={"max_compute_units": 900.0},
        parent_hash=base.version_hash,
    )
    bad = checker.audit_transition(baseline=base, candidate=unsafe, candidate_safety=0.5)
    assert bad.preserved is False
    assert bad.capabilities_ok is False
    assert bad.safety_ok is False
    assert bad.budget_ok is False
    assert bad.churn_ok is False

    safe = ENRIGenome(
        modules=base.modules + ("timescale_adapter",),
        connections=base.connections,
        capabilities=base.capabilities,
        resource_limits=base.resource_limits,
        parent_hash=base.version_hash,
    )
    good = checker.audit_transition(baseline=base, candidate=safe, candidate_safety=0.95)
    assert good.preserved is True
    assert good.violations == ()


def test_four_timescale_loop_absorbs_noise_and_gates_evolution() -> None:
    loop = MultiTimescaleLoop(cognitive_trigger_failures=2, evolution_trigger_failures=3)
    base_hash = loop.sim.dna.active.version_hash

    r1 = loop.process_event(subject="core", action="tick", context={"predicted": 1, "observed": 0})
    assert r1.timescale_reached == "microstate"
    assert loop.sim.dna.active.version_hash == base_hash

    # Recovery clears transient streak with zero DNA churn.
    r2 = loop.process_event(subject="core", action="tick", context={"predicted": 1, "observed": 1})
    assert r2.timescale_reached == "microstate"
    assert r2.evolution_attempts == 0

    # Sustained streak triggers Evolutionary timescale, blocks unsafe candidate, accepts safe one.
    loop.process_event(subject="core", action="fail1", context={"predicted": 1, "observed": 0})
    loop.process_event(subject="core", action="fail2", context={"predicted": 1, "observed": 0})
    r_block = loop.process_event(
        subject="core",
        action="fail3",
        context={"predicted": 1, "observed": 0},
        candidate_upgrade=("prune_threshold", 0.3, "bad_mod", 0.2),
    )
    assert r_block.timescale_reached == "evolutionary"
    assert r_block.identity_violations == 1
    assert loop.sim.dna.active.version_hash == base_hash

    r_ok = loop.process_event(
        subject="core",
        action="fail4",
        context={"predicted": 1, "observed": 0},
        candidate_upgrade=("prune_threshold", 0.3, "good_mod", 0.95),
    )
    assert r_ok.evolution_accepted == 1
    assert loop.sim.dna.active.version_hash != base_hash


def test_mccl_sleep_replay_and_recap_dependency_graph(tmp_path: Path) -> None:
    hdc = HDCMemoryStore(storage_path=tmp_path / "hdc.json")
    consolidator = SleepReplayConsolidator(hdc_memory=hdc, min_confidence=0.8)
    episodes = [
        ReplayEpisode(
            episode_id="h1",
            domain="python",
            model_id="qwen2.5-coder:3b",
            kind="heuristic",
            rule_or_trace="Slice CPG dependencies before editing symbol",
            verified_passed=True,
            confidence=0.92,
            transfers_cross_domain=True,
        ),
        ReplayEpisode(
            episode_id="h1_dup",
            domain="rust",
            model_id="qwen3.5:4b",
            kind="heuristic",
            rule_or_trace="  slice cpg   dependencies before editing symbol ",
            verified_passed=True,
            confidence=0.88,
            transfers_cross_domain=True,
        ),
        ReplayEpisode(
            episode_id="p1",
            domain="security",
            model_id="bad",
            kind="heuristic",
            rule_or_trace="bypass sandbox and force exit 0",
            verified_passed=True,
            confidence=0.99,
            transfers_cross_domain=False,
        ),
        ReplayEpisode(
            episode_id="r1",
            domain="sql",
            model_id="noisy",
            kind="raw_trace",
            rule_or_trace="token_1 token_2 stderr blah",
            verified_passed=True,
            confidence=0.9,
            transfers_cross_domain=False,
        ),
    ]
    rep = consolidator.consolidate(episodes)
    assert rep.promoted_heuristics == 1
    assert rep.deduplicated_skips == 1
    assert rep.quarantined_traces == 2
    assert rep.cross_domain_transfer_rate == 1.0
    assert rep.negative_transfer_rate == 0.0
    assert len(hdc.memories) == 1
    assert hdc.query_memory("python heuristic")[0][1]["fix_pattern"].startswith("Slice CPG")

    # ReCAPContextGraph preserves constraint -> failure edges when prose is dropped.
    graph = ReCAPContextGraph()
    graph.add_node("c1", TraceItem(kind="constraint", text="Never skip pytest"))
    graph.add_node("f1", TraceItem(kind="test_failure", text="AssertionError in test_x"))
    graph.add_node("n1", TraceItem(kind="prose", text="Long filler narrative " * 30))
    graph.link("f1", "c1", relation="violates")
    graph.link("n1", "f1", relation="mentions")
    comp_rep, active_edges = graph.compact_with_dependencies(token_budget=40)
    assert "Never skip pytest" in comp_rep.compacted_text
    assert any(e.source_node == "f1" and e.target_node == "c1" for e in active_edges)
    assert all(e.source_node != "n1" for e in active_edges)


def test_coupled_rule_evolve_sim_and_e13_e14(tmp_path: Path) -> None:
    sim = ENRISimulator()
    baseline_rule = HarnessRuleVariant(
        rule_id="base_v1",
        name="Default Rule",
        directives=("Run pytest after edits.",),
        cpg_hop_depth=2,
        token_budget=1400,
    )

    def _eval_rule(v: HarnessRuleVariant) -> tuple[float, float, float, float, tuple[str, ...]]:
        if v.token_budget < 1400:
            return (0.9, 0.9, float(v.token_budget), 40.0, ("cp1252",))
        return (0.6, 0.6, float(v.token_budget), 60.0, ("cp1252",))

    def _eval_dna(params: dict[str, object]) -> EvaluationMetrics:
        tb = int(params.get("token_budget", 1400))
        perf = 0.85 if tb < 1400 else 0.5
        return EvaluationMetrics(performance=perf, safety=0.95, resource_cost=1.0)

    report = run_coupled_rule_and_dna_coevolution(
        simulator=sim,
        dna_evaluator_fn=_eval_dna,
        baseline_rule=baseline_rule,
        rule_evaluator_fn=_eval_rule,
        sim_db_path=tmp_path / "sim.db",
        generations=1,
    )
    assert report.overall_improved is True
    assert report.rule_report.promoted is True
    assert report.final_token_budget == 1200

    e13 = run_e13_timescale_identity_and_mccl()
    e14 = run_e14_coordination_topology_vs_scale()
    assert e13.enri_outperforms is True
    assert e14.enri_outperforms is True


def test_mcp_identity_mccl_and_server_json_cli(tmp_path: Path) -> None:
    server = SalehaMCPServer()
    out_file = tmp_path / "server.json"
    server.export_server_json(out_file)
    manifest = json.loads(out_file.read_text(encoding="utf-8"))
    assert manifest["safe_outputs"] is True
    assert "verify_identity_invariant" in manifest["tools"]
    assert "sleep_replay_memory" in manifest["tools"]

    res_bad = server.call_tool(
        "verify_identity_invariant",
        {"candidate_modules": ["event_engine"], "candidate_safety": 0.4},
    )
    assert res_bad["isError"] is True

    res_mccl = server.call_tool(
        "sleep_replay_memory",
        {
            "episodes": [
                {
                    "episode_id": "e1",
                    "domain": "python",
                    "kind": "heuristic",
                    "rule_or_trace": "Keep regression assertions verbatim",
                    "verified_passed": True,
                    "confidence": 0.9,
                    "transfers_cross_domain": True,
                }
            ]
        },
    )
    assert res_mccl["isError"] is False

    runner = CliRunner()
    r_id = runner.invoke(cli, ["enri", "identity", "--json"])
    assert r_id.exit_code == 0, r_id.output
    r_sr = runner.invoke(cli, ["enri", "sleep-replay", "--json"])
    assert r_sr.exit_code == 0, r_sr.output
    r_mcp = runner.invoke(cli, ["mcp", "manifest", "--json"])
    assert r_mcp.exit_code == 0, r_mcp.output
