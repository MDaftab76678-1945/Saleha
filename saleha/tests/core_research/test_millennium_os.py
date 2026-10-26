"""
Unit tests for Saleha Millennium Research OS v0.1.
Verifies problem registry, Poincare calibration, complexity barrier auditing,
and autonomous research cycle execution.
"""

from __future__ import annotations

import json
from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.research.millennium_os.contracts import (
    EvidenceLevel,
    MillenniumDomain,
    ProblemStatus,
    ResearchCandidate,
)
from saleha.core.research.millennium_os.millennium_registry import MillenniumRegistry
from saleha.core.research.millennium_os.engines.complexity_engine import ComplexityEngine
from saleha.core.research.millennium_os.engines.poincare_engine import PoincareBenchmarkEngine
from saleha.core.research.millennium_os.research_director import MillenniumResearchDirector
from saleha.core.research.millennium_os.candidate_generator import CandidateHypothesisGenerator
from saleha.core.research.millennium_os.counterexample_hunter import CounterexampleHunter
import z3


def test_registry_contains_all_seven_problems() -> None:
    problems = MillenniumRegistry.get_all_problems()
    assert len(problems) == 7

    # Exactly 1 solved benchmark (Poincare)
    solved = [p for p in problems.values() if p.status == ProblemStatus.SOLVED_BENCHMARK]
    assert len(solved) == 1
    assert solved[0].domain == MillenniumDomain.POINCARE_BENCHMARK

    # 6 open problems
    open_probs = [p for p in problems.values() if p.status == ProblemStatus.OPEN]
    assert len(open_probs) == 6


def test_poincare_benchmark_engine_calibration() -> None:
    engine = PoincareBenchmarkEngine()
    calib = engine.calibrate_prover()
    assert calib["calibrated"] is True
    assert calib["perelman_monotonicity_verified"] is True
    assert calib["expected_extinction_time"] == 1.0
    assert calib["steps_simulated"] > 0


def test_complexity_barrier_auditing() -> None:
    engine = ComplexityEngine()
    # Diagonalization should be caught by Relativization barrier
    report = engine.audit_proof_technique(
        technique_name="Diagonalization",
        assumptions=["Standard Turing Machine with relativizing oracle"],
    )
    assert report.is_relativizing is True
    assert report.can_resolve_p_vs_np is False
    assert any("Relativization Barrier" in b for b in report.blocked_by_barriers)

    # Clean non-relativizing / non-natural technique candidate
    clean_report = engine.audit_proof_technique(
        technique_name="GeometricComplexityTheory",
        assumptions=["Representation theory and algebraic geometry orbit closures"],
    )
    assert clean_report.is_relativizing is False
    assert clean_report.can_resolve_p_vs_np is True


def test_z3_sat_solver_verification() -> None:
    engine = ComplexityEngine()
    # Satisfiable instance: (x1 or x2) and (not x1 or x2) -> x2=True
    sat_res = engine.test_sat_instance([[1, 2], [-1, 2]], var_count=2)
    assert sat_res["satisfiable"] is True
    assert sat_res["status"] == "SAT"
    assert sat_res["assignment"]["x_2"] is True

    # Unsatisfiable instance: x1 and not x1
    unsat_res = engine.test_sat_instance([[1], [-1]], var_count=1)
    assert unsat_res["satisfiable"] is False
    assert unsat_res["status"] == "UNSAT"


def test_research_director_cycle_refutation() -> None:
    director = MillenniumResearchDirector()
    cand = ResearchCandidate(
        id="cand_test_01",
        domain=MillenniumDomain.P_VS_NP,
        statement="P != NP via oracle diagonalization",
        strategy="diagonalization",
        assumptions=["Relativizing oracle"],
    )
    result = director.execute_research_cycle(cand)
    assert result.counterexample_found is True
    assert result.final_status == EvidenceLevel.COUNTEREXAMPLE_REFUTED
    assert result.formal_verified is False


def test_research_director_cycle_computational_evidence() -> None:
    director = MillenniumResearchDirector()
    cand = ResearchCandidate(
        id="cand_rh_test",
        domain=MillenniumDomain.RIEMANN_HYPOTHESIS,
        statement="First 3 zeros on critical line",
        strategy="hardy_z_verification",
    )
    result = director.execute_research_cycle(cand)
    assert result.counterexample_found is False
    assert result.numerical_passed is True
    # Without formal proof term, it must not claim formal verification
    assert result.formal_verified is False
    assert result.final_status == EvidenceLevel.COMPUTATIONAL_EVIDENCE


def test_cli_frontier_millennium_list_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "millennium", "--list", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert isinstance(data, list)
    assert len(data) == 7


def test_cli_frontier_millennium_benchmark_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "millennium", "--benchmark", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["calibrated"] is True
    assert data["perelman_monotonicity_verified"] is True


def test_cli_frontier_millennium_cycle_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "millennium", "--cycle", "P_VS_NP", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["candidate_id"] == "cand_p_np_01"
    assert data["counterexample_found"] is True
    assert data["final_status"] == "COUNTEREXAMPLE_REFUTED"


def test_candidate_generator_all_domains() -> None:
    rh_cands = CandidateHypothesisGenerator.generate_candidates(MillenniumDomain.RIEMANN_HYPOTHESIS)
    assert len(rh_cands) == 3
    assert any(c.id == "rh_robin_criterion" for c in rh_cands)
    assert any(c.id == "rh_lagarias_criterion" for c in rh_cands)

    pnp_cands = CandidateHypothesisGenerator.generate_candidates(MillenniumDomain.P_VS_NP)
    assert len(pnp_cands) == 3
    assert any(c.id == "p_np_relativizing_diagonal" for c in pnp_cands)

    poincare_cands = CandidateHypothesisGenerator.generate_candidates(MillenniumDomain.POINCARE_BENCHMARK)
    assert len(poincare_cands) == 1
    assert poincare_cands[0].formal_proof_term is not None

    ns_cands = CandidateHypothesisGenerator.generate_candidates(MillenniumDomain.NAVIER_STOKES)
    assert len(ns_cands) == 1


def test_counterexample_hunter_sigma_function() -> None:
    assert CounterexampleHunter.sum_of_divisors_sigma(0) == 0
    assert CounterexampleHunter.sum_of_divisors_sigma(-10) == 0
    assert CounterexampleHunter.sum_of_divisors_sigma(1) == 1
    assert CounterexampleHunter.sum_of_divisors_sigma(2) == 3
    assert CounterexampleHunter.sum_of_divisors_sigma(6) == 12
    assert CounterexampleHunter.sum_of_divisors_sigma(12) == 28


def test_counterexample_hunter_robin_scan() -> None:
    rep = CounterexampleHunter.hunt_robin_counterexample(min_n=5041, max_n=5100)
    assert rep.counterexample_found is False
    assert rep.samples_checked == 60
    assert rep.counterexample_witness is None
    assert "Robin inequality satisfied" in rep.notes


def test_counterexample_hunter_lagarias_scan() -> None:
    rep = CounterexampleHunter.hunt_lagarias_counterexample(max_n=100)
    assert rep.counterexample_found is False
    assert rep.samples_checked == 100
    assert rep.counterexample_witness is None
    assert "Lagarias inequality holds" in rep.notes


def test_counterexample_hunter_smt_sat_and_unsat() -> None:
    x = z3.Int("x")
    # Satisfiable: 1 < x < 4
    sat_model = CounterexampleHunter.hunt_smt_counterexample(
        [("x", "Int")], [x > 1, x < 4]
    )
    assert sat_model is not None
    assert "x" in sat_model

    # Unsatisfiable: x > 5 and x < 2
    unsat_model = CounterexampleHunter.hunt_smt_counterexample(
        [("x", "Int")], [x > 5, x < 2]
    )
    assert unsat_model is None


def test_research_director_automated_campaign() -> None:
    director = MillenniumResearchDirector()
    # Riemann Hypothesis campaign
    rh_rep = director.run_automated_campaign(MillenniumDomain.RIEMANN_HYPOTHESIS, max_candidates=2)
    assert rh_rep["domain"] == "RIEMANN_HYPOTHESIS"
    assert rh_rep["candidates_evaluated"] == 2
    assert len(rh_rep["hunter_scans"]) >= 1
    assert rh_rep["computational_evidence_count"] >= 1

    # P vs NP campaign
    pnp_rep = director.run_automated_campaign(MillenniumDomain.P_VS_NP, max_candidates=1)
    assert pnp_rep["domain"] == "P_VS_NP"
    assert pnp_rep["candidates_evaluated"] == 1
    assert pnp_rep["refuted_count"] == 1


def test_cli_frontier_millennium_campaign_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "millennium", "--campaign", "RIEMANN_HYPOTHESIS", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["domain"] == "RIEMANN_HYPOTHESIS"
    assert "hunter_scans" in data
    assert "cycle_results" in data

