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
from saleha.core.research.millennium_os.engines.navier_stokes_engine import NavierStokesEngine
from saleha.core.research.millennium_os.engines.bsd_engine import BsdEngine, EllipticCurve, ECPoint
from saleha.core.research.millennium_os.engines.hodge_engine import HodgeDiamond, HodgeEngine
from saleha.core.research.millennium_os.engines.yang_mills_engine import YangMillsEngine
from saleha.core.research.millennium_os.cross_domain_mapper import CrossDomainIsomorphismMapper
from saleha.core.research.millennium_os.hypothesis_evolution import HypothesisEvolutionEngine, MutationOperator
from saleha.core.research.millennium_os.formal_exporter import FormalKernelExporter
from saleha.core.research.millennium_os.research_director import MillenniumResearchDirector
from saleha.core.research.millennium_os.candidate_generator import CandidateHypothesisGenerator
from saleha.core.research.millennium_os.counterexample_hunter import CounterexampleHunter
import math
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
    assert len(ns_cands) == 3
    assert any(c.id == "ns_bkm_regularity" for c in ns_cands)

    bsd_cands = CandidateHypothesisGenerator.generate_candidates(MillenniumDomain.BIRCH_SWINNERTON_DYER)
    assert len(bsd_cands) == 3
    assert any(c.id == "bsd_rank_0_criterion" for c in bsd_cands)


def test_navier_stokes_engine_incompressibility_and_energy() -> None:
    from saleha.core.research.millennium_os.engines.navier_stokes_engine import NavierStokesEngine

    engine = NavierStokesEngine(default_viscosity=0.01)

    # 1. Solenoidal field: u = (y, -x, 0) -> du/dx = 0, dv/dy = 0, dw/dz = 0 -> div = 0
    solenoidal = lambda x, y, z: (y, -x, 0.0)
    grid = [(0.0, 0.0, 0.0), (1.0, 1.0, 1.0), (2.0, -1.0, 0.5)]
    incomp_res = engine.check_incompressibility(solenoidal, grid)
    assert incomp_res["is_solenoidal"] is True
    assert incomp_res["max_divergence"] < 1e-5

    # 2. Divergent field: u = (x, y, z) -> div = 3 != 0
    divergent = lambda x, y, z: (x, y, z)
    div_res = engine.check_incompressibility(divergent, grid)
    assert div_res["is_solenoidal"] is False
    assert div_res["max_divergence"] > 2.0

    # 3. Energy inequality satisfaction (dissipative flow)
    energy_ok = engine.verify_energy_inequality(initial_energy=10.0, current_energy=8.0, dissipation_integral=50.0)
    assert energy_ok["satisfied"] is True
    assert energy_ok["monotonically_decaying"] is True

    # 4. Energy inequality violation (energy creation: 10.0 initial, 15.0 current)
    energy_bad = engine.verify_energy_inequality(initial_energy=10.0, current_energy=15.0, dissipation_integral=10.0)
    assert energy_bad["satisfied"] is False
    assert energy_bad["monotonically_decaying"] is False


def test_navier_stokes_bkm_and_prodi_serrin() -> None:
    from saleha.core.research.millennium_os.engines.navier_stokes_engine import NavierStokesEngine

    engine = NavierStokesEngine(default_viscosity=1e-3)

    # BKM evaluation on bounded regular flow
    vorticity_history = [(0.0, 1.0), (1.0, 2.0), (2.0, 1.5)]
    bkm = engine.evaluate_bkm_criterion(vorticity_history)
    assert bkm["is_regular"] is True
    assert bkm["integrated_vorticity"] > 0.0
    assert "Beale-Kato-Majda" in bkm["bkm_guarantee"]

    # Prodi-Serrin scaling check
    subcrit = engine.ladyzhenskaya_prodi_serrin_check(p_time=4.0, q_space=4.0)  # 2/4 + 3/4 = 1.25 (supercritical)
    assert subcrit["is_regularity_class"] is False

    critical = engine.ladyzhenskaya_prodi_serrin_check(p_time=4.0, q_space=6.0)  # 2/4 + 3/6 = 0.5 + 0.5 = 1.0 (critical)
    assert critical["is_regularity_class"] is True
    assert "Critical" in critical["classification"]


def test_bsd_elliptic_curve_group_law() -> None:
    from saleha.core.research.millennium_os.engines.bsd_engine import EllipticCurve, ECPoint

    # Curve y^2 = x^3 - x (A = -1, B = 0), discriminant Δ = -16(-4) = 64 != 0
    curve = EllipticCurve(a=-1, b=0)
    p_inf = ECPoint(is_infinity=True)

    # Known rational 2-torsion points on y^2 = x^3 - x: (0, 0), (1, 0), (-1, 0)
    p0 = ECPoint(x=0.0, y=0.0, is_infinity=False)
    p1 = ECPoint(x=1.0, y=0.0, is_infinity=False)
    p_minus1 = ECPoint(x=-1.0, y=0.0, is_infinity=False)

    assert curve.contains_point(p0) is True
    assert curve.contains_point(p1) is True
    assert curve.contains_point(p_minus1) is True

    # Identity law: P + O = P
    assert curve.add_points(p0, p_inf) == p0
    assert curve.add_points(p_inf, p0) == p0

    # 2-torsion doubling: 2 * (0, 0) = O
    double_p0 = curve.scalar_multiply(2, p0)
    assert double_p0.is_infinity is True

    # Addition of two 2-torsion points: (0, 0) + (1, 0) = (-1, 0)
    sum_pts = curve.add_points(p0, p1)
    assert sum_pts.x is not None and sum_pts.y is not None
    assert abs(sum_pts.x - (-1.0)) < 1e-6
    assert abs(sum_pts.y - 0.0) < 1e-6


def test_bsd_point_counting_hasse_and_partial_l() -> None:
    from saleha.core.research.millennium_os.engines.bsd_engine import BsdEngine

    # Curve y^2 = x^3 - x over F_3:
    # x=0 -> y^2=0 (1 pt: (0,0))
    # x=1 -> y^2=0 (1 pt: (1,0))
    # x=2 -> y^2=8=2 mod 3 (no residues since y^2 mod 3 in {0, 1})
    # plus point at infinity O -> total 4 points
    pts_3 = BsdEngine.count_points_fp(a=-1, b=0, p=3)
    assert pts_3 == 4
    ap_3 = BsdEngine.compute_ap(a=-1, b=0, p=3)
    assert ap_3 == 3 + 1 - 4  # 0

    # Hasse bound holds across primes
    for p in [2, 3, 5, 7, 11, 13, 17, 19]:
        holds, ap, bound = BsdEngine.verify_hasse_bound(a=-1, b=0, p=p)
        assert holds is True
        assert abs(ap) <= bound

    # Partial L-value at s=1 for y^2 = x^3 - x (rank 0, L(E, 1) != 0)
    l_res = BsdEngine.compute_partial_l_value(a=-1, b=0, prime_cutoff=40)
    assert l_res["is_non_zero"] is True
    assert l_res["partial_L_value_at_1"] > 0.1

    # Mazur torsion audit
    assert BsdEngine.audit_mazur_torsion(4)["is_admissible_by_mazur"] is True
    assert BsdEngine.audit_mazur_torsion(11)["is_admissible_by_mazur"] is False
    assert BsdEngine.audit_mazur_torsion(17)["is_admissible_by_mazur"] is False


def test_counterexample_hunter_ns_and_bsd() -> None:
    ns_rep = CounterexampleHunter.hunt_navier_stokes_energy_violation(num_trials=25)
    assert ns_rep.counterexample_found is False
    assert ns_rep.samples_checked == 25

    hasse_rep = CounterexampleHunter.hunt_hasse_violation(max_prime=30)
    assert hasse_rep.counterexample_found is False
    assert hasse_rep.samples_checked > 0


def test_research_director_ns_and_bsd_campaigns() -> None:
    director = MillenniumResearchDirector()

    # Navier-Stokes campaign
    ns_rep = director.run_automated_campaign(MillenniumDomain.NAVIER_STOKES, max_candidates=1)
    assert ns_rep["domain"] == "NAVIER_STOKES"
    assert ns_rep["candidates_evaluated"] == 1
    assert ns_rep["computational_evidence_count"] == 1

    # BSD campaign
    bsd_rep = director.run_automated_campaign(MillenniumDomain.BIRCH_SWINNERTON_DYER, max_candidates=1)
    assert bsd_rep["domain"] == "BIRCH_SWINNERTON_DYER"
    assert bsd_rep["candidates_evaluated"] == 1
    assert bsd_rep["computational_evidence_count"] == 1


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


def test_hodge_diamond_symmetry_and_serre_duality() -> None:
    # Test projective space P^2 (dim 2)
    p2 = HodgeEngine.projective_space_diamond(2)
    audit_p2 = HodgeEngine.audit_hodge_diamond(p2)
    assert audit_p2["valid_kaehler_diamond"] is True
    assert audit_p2["hodge_symmetry_passed"] is True
    assert audit_p2["serre_duality_passed"] is True
    assert audit_p2["euler_characteristic"] == 3
    assert audit_p2["betti_numbers"] == [1, 0, 1, 0, 1]

    # Test K3 surface (dim 2)
    k3 = HodgeEngine.k3_surface_diamond()
    audit_k3 = HodgeEngine.audit_hodge_diamond(k3)
    assert audit_k3["valid_kaehler_diamond"] is True
    assert audit_k3["euler_characteristic"] == 24
    assert audit_k3["betti_numbers"] == [1, 0, 22, 0, 1]

    # Test Calabi-Yau 3-fold (Quintic: h11=1, h21=101)
    quintic = HodgeEngine.calabi_yau_3fold_diamond(1, 101)
    audit_cy = HodgeEngine.audit_hodge_diamond(quintic)
    assert audit_cy["valid_kaehler_diamond"] is True
    assert audit_cy["euler_characteristic"] == -200

    # Test broken diamond (symmetry violation)
    broken = HodgeDiamond(complex_dim=1)
    broken.set_h(0, 0, 1)
    broken.set_h(1, 0, 3)
    broken.set_h(0, 1, 2)  # h10 != h01
    broken.set_h(1, 1, 1)
    audit_broken = HodgeEngine.audit_hodge_diamond(broken)
    assert audit_broken["valid_kaehler_diamond"] is False
    assert audit_broken["hodge_symmetry_passed"] is False
    assert len(audit_broken["hodge_symmetry_violations"]) > 0


def test_hodge_lefschetz_and_hard_lefschetz() -> None:
    k3 = HodgeEngine.k3_surface_diamond()
    # Lefschetz (1,1) theorem on K3: picard number rho <= h11 (20)
    res_ok = HodgeEngine.lefschetz_1_1_check(k3, picard_number=20)
    assert res_ok["picard_bound_satisfied"] is True
    assert res_ok["all_classes_algebraic"] is True
    assert res_ok["hodge_conjecture_status_for_p1"] == "PROVED_BY_LEFSCHETZ_1_1"

    # Out of bounds picard number
    res_bad = HodgeEngine.lefschetz_1_1_check(k3, picard_number=25)
    assert res_bad["picard_bound_satisfied"] is False
    assert res_bad["hodge_conjecture_status_for_p1"] == "INVALID_PICARD_RANK"

    # Hard Lefschetz decomposition on P^2
    p2 = HodgeEngine.projective_space_diamond(2)
    hl = HodgeEngine.hard_lefschetz_primitive_decomposition(p2)
    assert hl["hard_lefschetz_valid"] is True
    assert hl["primitive_betti_numbers"] == [1, 0, 0]

    # Atiyah-Hirzebruch barrier
    at_barrier = HodgeEngine.audit_atiyah_hirzebruch_barrier(degree=4, is_torsion=True)
    assert at_barrier["barrier_triggered"] is True
    assert "Atiyah-Hirzebruch" in at_barrier["consequence"]


def test_yang_mills_bps_bound() -> None:
    # Saturated BPS bound: S = 4*pi^2/g^2 * |Q|
    g = 1.0
    q = 1
    action_saturated = 4.0 * (math.pi**2)
    res_sat = YangMillsEngine.verify_bps_bound(action_saturated, g, q)
    assert res_sat["bps_bound_satisfied"] is True
    assert res_sat["is_self_dual_instanton"] is True
    assert res_sat["verdict"] == "BPS_SATURATED_INSTANTON"

    # Action above bound
    res_above = YangMillsEngine.verify_bps_bound(50.0, g, q)
    assert res_above["bps_bound_satisfied"] is True
    assert res_above["is_self_dual_instanton"] is False
    assert res_above["verdict"] == "PHYSICAL_BOUND_SATISFIED"

    # Action below bound (violation)
    res_below = YangMillsEngine.verify_bps_bound(20.0, g, q)
    assert res_below["bps_bound_satisfied"] is False
    assert res_below["verdict"] == "UNPHYSICAL_BPS_VIOLATION"


def test_yang_mills_bpst_instantons_and_mass_gap() -> None:
    # BPST instanton charge integral on R^4 must equal Q = 1.0
    instanton = YangMillsEngine.integrate_bpst_charge(scale_rho=1.0, r_max=25.0, steps=1000)
    assert abs(instanton.integrated_charge - 1.0) < 0.05

    # Mass gap correlation test: exponential decay C(r) = exp(-3.0 * r)
    rs = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    corrs = [math.exp(-3.0 * r) for r in rs]
    gap_res = YangMillsEngine.audit_mass_gap_correlation(rs, corrs)
    assert gap_res["mass_gap_detected"] is True
    assert abs(gap_res["estimated_mass_gap_Delta"] - 3.0) < 0.01
    assert gap_res["asymptotic_behavior"] == "EXPONENTIAL_DECAY_GAPPED"

    # Discrete Bianchi identity verification
    derivs = {(0, 1, 2): 1.5, (1, 2, 0): -0.5, (2, 0, 1): -1.0}
    bianchi = YangMillsEngine.verify_discrete_bianchi_identity(derivs)
    assert bianchi["satisfied"] is True
    assert bianchi["status"] == "BIANCHI_IDENTITY_SATISFIED"


def test_counterexample_hunter_hodge_and_yang_mills() -> None:
    hodge_rep = CounterexampleHunter.hunt_hodge_diamond_violations()
    assert hodge_rep.counterexample_found is False
    assert hodge_rep.samples_checked == 9
    assert "satisfied Hodge symmetry" in hodge_rep.notes

    ym_rep = CounterexampleHunter.hunt_yang_mills_bps_violation()
    assert ym_rep.counterexample_found is False
    assert ym_rep.samples_checked == 5
    assert "BPS action bound satisfied" in ym_rep.notes


def test_research_director_hodge_and_yang_mills_campaigns() -> None:
    director = MillenniumResearchDirector()

    # Hodge Conjecture campaign
    hodge_camp = director.run_automated_campaign(MillenniumDomain.HODGE_CONJECTURE)
    assert hodge_camp["domain"] == "HODGE_CONJECTURE"
    assert hodge_camp["candidates_evaluated"] == 3
    assert hodge_camp["refuted_count"] == 0
    assert hodge_camp["computational_evidence_count"] == 3

    # Yang-Mills campaign
    ym_camp = director.run_automated_campaign(MillenniumDomain.YANG_MILLS)
    assert ym_camp["domain"] == "YANG_MILLS"
    assert ym_camp["candidates_evaluated"] == 3
    assert ym_camp["refuted_count"] == 0
    assert ym_camp["computational_evidence_count"] == 3


def test_cross_domain_isomorphism_mapper() -> None:
    # Test L-function duality (RH <-> BSD)
    rh_bridges = CrossDomainIsomorphismMapper.get_bridges_for_domain(MillenniumDomain.RIEMANN_HYPOTHESIS)
    assert len(rh_bridges) >= 1
    strongest = CrossDomainIsomorphismMapper.find_strongest_bridge(MillenniumDomain.RIEMANN_HYPOTHESIS)
    assert strongest is not None
    assert strongest.target_domain == MillenniumDomain.BIRCH_SWINNERTON_DYER
    assert strongest.transferability_score >= 0.90

    # Test cross-pollination strategy recommendation
    rec = CrossDomainIsomorphismMapper.suggest_cross_pollinated_strategy(MillenniumDomain.NAVIER_STOKES)
    assert rec["has_isomorphism"] is True
    assert rec["partner_domain"] == "POINCARE_BENCHMARK"
    assert "Perelman" in rec["mathematical_rationale"]
    assert len(rec["recommended_techniques"]) >= 1


def test_hypothesis_evolution_engine() -> None:
    engine = HypothesisEvolutionEngine(max_archive_size=10)
    # Test mutation of a seed candidate
    seeds = CandidateHypothesisGenerator.generate_candidates(MillenniumDomain.RIEMANN_HYPOTHESIS)
    child, op, notes = engine.mutate_candidate(seeds[0], generation=1, mutation_idx=0)
    assert child.id.startswith(seeds[0].id)
    assert op == MutationOperator.PARAMETER_TIGHTENING
    assert len(notes) > 0

    # Run multi-generation evolution cycle
    res = engine.run_evolution_cycle(MillenniumDomain.RIEMANN_HYPOTHESIS, generations=2, mutations_per_gen=2)
    assert res["domain"] == "RIEMANN_HYPOTHESIS"
    assert res["generations_simulated"] == 2
    assert res["total_candidates_mutated"] >= 4
    assert res["surviving_hypotheses_count"] >= 1
    assert res["highest_fitness"] >= 90.0
    assert len(res["top_hypotheses"]) >= 1


def test_formal_kernel_exporter_lean4() -> None:
    seeds = CandidateHypothesisGenerator.generate_candidates(MillenniumDomain.RIEMANN_HYPOTHESIS)
    res = FormalKernelExporter.export_candidate_to_lean4(seeds[0])
    assert res.candidate_id == seeds[0].id
    assert res.domain == MillenniumDomain.RIEMANN_HYPOTHESIS
    assert "import Mathlib" in res.lean_code
    assert "theorem" in res.lean_code
    assert res.has_sorry is True  # Open conjecture marked with sorry

    # Soundness check on open conjecture
    audit_open = FormalKernelExporter.audit_lean_soundness(res.lean_code)
    assert audit_open["has_sorry_stub"] is True
    assert audit_open["is_formally_closed_proof"] is False
    assert audit_open["epistemic_level"] == "OPEN_CONJECTURE_SPECIFICATION"

    # Soundness check on closed proof
    closed_code = "theorem simple_id (p : Prop) (h : p) : p := by\n  exact h"
    audit_closed = FormalKernelExporter.audit_lean_soundness(closed_code)
    assert audit_closed["has_sorry_stub"] is False
    assert audit_closed["is_formally_closed_proof"] is True
    assert audit_closed["epistemic_level"] == "MACHINE_CHECKED_CLOSED_PROOF"


def test_cli_frontier_millennium_discover_and_export_json() -> None:
    runner = CliRunner()

    # Test --discover
    res_disc = runner.invoke(cli, ["frontier", "millennium", "--discover", "RIEMANN_HYPOTHESIS", "--json"])
    assert res_disc.exit_code == 0
    data_disc = json.loads(res_disc.output)
    assert data_disc["domain"] == "RIEMANN_HYPOTHESIS"
    assert "generations_simulated" in data_disc
    assert "highest_fitness" in data_disc

    # Test --export-lean
    res_exp = runner.invoke(cli, ["frontier", "millennium", "--export-lean", "YANG_MILLS", "--json"])
    assert res_exp.exit_code == 0
    data_exp = json.loads(res_exp.output)
    assert data_exp["export"]["domain"] == "YANG_MILLS"
    assert "theorem" in data_exp["export"]["lean_code"]
    assert "soundness_audit" in data_exp


def test_cegis_engine_yang_mills_bps_synthesis() -> None:
    from saleha.core.research.millennium_os.cegis_engine import MillenniumCegisEngine

    engine = MillenniumCegisEngine()
    res = engine.synthesize("YANG_MILLS_BPS_BOUND", max_iterations=5, initial_guess=50.0)

    assert res.spec_name == "YANG_MILLS_BPS_BOUND"
    assert res.domain.value == "YANG_MILLS"
    assert res.verified is True
    assert res.certified_parameter is not None
    assert abs(res.certified_parameter - (4.0 * (math.pi**2))) < 0.05
    assert len(res.accumulated_counterexamples) >= 1
    assert res.lean4_export is not None
    assert "theorem yang_mills_bps_cegis_certified" in res.lean4_export
    assert res.proof_receipt_hash is not None


def test_cegis_engine_bsd_hasse_and_ns_energy() -> None:
    from saleha.core.research.millennium_os.cegis_engine import MillenniumCegisEngine

    engine = MillenniumCegisEngine()

    # BSD Hasse bound
    bsd_res = engine.synthesize("BSD_HASSE_BOUND", max_iterations=5, initial_guess=1.0)
    assert bsd_res.verified is True
    assert bsd_res.certified_parameter == 2.0
    assert len(bsd_res.accumulated_counterexamples) >= 1
    assert bsd_res.lean4_export is not None
    assert "theorem bsd_hasse_cegis_certified" in bsd_res.lean4_export

    # Navier-Stokes Energy Decay
    ns_res = engine.synthesize("NAVIER_STOKES_ENERGY_DECAY", max_iterations=5, initial_guess=0.7)
    assert ns_res.verified is True
    assert ns_res.certified_parameter == 1.0
    assert len(ns_res.accumulated_counterexamples) >= 1
    assert ns_res.lean4_export is not None
    assert "theorem navier_stokes_energy_cegis_certified" in ns_res.lean4_export


def test_cegis_engine_hodge_and_robin() -> None:
    from saleha.core.research.millennium_os.cegis_engine import MillenniumCegisEngine

    engine = MillenniumCegisEngine()

    # Hodge Lefschetz bound
    hodge_res = engine.synthesize("HODGE_LEFSCHETZ_BOUND", max_iterations=5, initial_guess=0.5)
    assert hodge_res.verified is True
    assert hodge_res.certified_parameter == 1.0
    assert len(hodge_res.accumulated_counterexamples) >= 1

    # Riemann Robin bound
    robin_res = engine.synthesize("RIEMANN_ROBIN_BOUND", max_iterations=5, initial_guess=1.2)
    assert robin_res.verified is True
    assert robin_res.certified_parameter is not None
    assert abs(robin_res.certified_parameter - math.exp(0.5772156649)) < 0.05


def test_cli_frontier_millennium_cegis_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "millennium", "--cegis", "YANG_MILLS_BPS_BOUND", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["spec_name"] == "YANG_MILLS_BPS_BOUND"
    assert data["verified"] is True
    assert data["certified_parameter"] is not None
    assert data["proof_receipt_hash"] is not None


def test_autonomous_conjecture_prover_campaign() -> None:
    from saleha.core.research.millennium_os.autonomous_prover import AutonomousConjectureProver
    from saleha.core.research.millennium_os.contracts import MillenniumDomain

    prover = AutonomousConjectureProver()
    rep = prover.run_conjecture_proving_campaign(
        target_domains=[MillenniumDomain.YANG_MILLS, MillenniumDomain.NAVIER_STOKES],
        generations=1,
    )

    assert rep.campaign_id.startswith("campaign_auto_prover_")
    assert len(rep.target_domains) == 2
    assert rep.theorems_proved == 2
    assert len(rep.verified_receipts) == 2
    assert rep.hypotheses_generated >= 2
    assert len(rep.step_records) >= 6

    # Verify receipt authenticity
    for receipt in rep.verified_receipts:
        assert receipt.is_machine_checked is True
        assert "theorem" in receipt.lean4_theorem_code
        assert len(receipt.proof_receipt_hash) == 64  # SHA256 length


def test_cli_frontier_millennium_prove_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "millennium", "--prove", "YANG_MILLS", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["theorems_proved"] >= 1
    assert data["target_domains"] == ["YANG_MILLS"]
    assert len(data["verified_receipts"]) >= 1
    receipt = data["verified_receipts"][0]
    assert receipt["domain"] == "YANG_MILLS"
    assert receipt["is_machine_checked"] is True
    assert len(receipt["proof_receipt_hash"]) == 64




