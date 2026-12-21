"""Ground-truth tests for UCIS substrate (RTRH, Representation Engine, Computational DNA, Organism, Orchestrator)."""

from __future__ import annotations

import pytest

from saleha.core.rsi.ucis_substrate import (
    CapabilityGene,
    CapabilityGenome,
    DynamicFieldSpace,
    DynamicModelPopulation,
    EpigeneticLayer,
    ImmuneLayer,
    MetabolismController,
    NoveltyMeasurer,
    RepresentationType,
    RTRHCausalTimeline,
    SpecialistMember,
    UCISOrchestrator,
    UniversalRepresentationEngine,
)


def test_rtrh_causal_timeline_detects_physical_vs_causal_inversion() -> None:
    tl = RTRHCausalTimeline()
    tl.register_observer("obs_a")
    tl.emit("e1", t_physical=10.0, observer_id="obs_a", payload={"msg": "cause"})
    # Effect has an earlier wall-clock timestamp (clock skew), yet causal order stays e1 -> e2.
    tl.emit("e2", t_physical=5.0, observer_id="obs_a", payload={"msg": "effect"}, causes=["e1"])

    assert tl.precedes_causally("e1", "e2") is True
    assert tl.precedes_causally("e2", "e1") is False

    view = tl.observer_view("obs_a")
    assert [e.event_id for e in view.ordered_events] == ["e1", "e2"]
    assert view.physical_vs_causal_inversions == 1


def test_universal_representation_engine_transforms_and_selects() -> None:
    engine = UniversalRepresentationEngine()
    vecs = {"p1": [0.1, 0.2], "p2": [0.2, 0.1], "p3": [-2.0, -2.0]}
    g = engine.vector_to_graph(vecs, distance_threshold=1.0)
    t = engine.vector_to_topological(vecs)
    s = engine.vector_to_symbolic(vecs, threshold=0.0)

    assert "p2" in g.data["p1"]
    assert "p3" not in g.data["p1"]
    assert t.data["betti_0"] >= 1
    assert s.data["p3"] == ["dim0<0.0", "dim1<0.0"]

    chosen = engine.select_best_representation(
        [g, t, s],
        task_scores={RepresentationType.GRAPH: 0.9, RepresentationType.TOPOLOGICAL: 0.5, RepresentationType.SYMBOLIC: 0.6},
    )
    assert chosen.rep_type == RepresentationType.GRAPH


def test_capability_genome_executes_mutates_recombines_and_novelty() -> None:
    g1 = CapabilityGenome(
        "dna_v0",
        0,
        [
            CapabilityGene("pos", "filter_positive", "list", "list", epigenetic_tags=("clean",)),
            CapabilityGene("dbl", "double", "list", "list"),
        ],
    )
    assert g1.execute([-1.0, 2.0, 3.0], active_gene_ids={"pos", "dbl"}) == [4.0, 6.0]
    # Epigenetic silencing skips 'pos' without mutating DNA.
    active_raw = EpigeneticLayer.active_gene_ids(g1, active_context_tags=set())
    assert active_raw == {"dbl"}
    assert g1.execute([-1.0, 2.0], active_gene_ids=active_raw) == [-2.0, 4.0]

    g_mut = g1.mutate_swap_op(1, "square", "dna_v1")
    assert g_mut.execute([2.0, 3.0]) == [4.0, 9.0]

    child = CapabilityGenome.recombine(g1, g_mut, "dna_child")
    assert child.parent_ids == ("dna_v0", "dna_v1")
    assert child.execute([-2.0, 3.0]) == [9.0]

    nm = NoveltyMeasurer(n_gram=2)
    assert nm.score(g1.signature(), register=True) == 1.0
    assert nm.score(g1.signature(), register=False) == 0.0
    assert nm.score(g_mut.signature(), register=False) == 1.0


def test_dynamic_field_immune_metabolism_and_population() -> None:
    field = DynamicFieldSpace(5, 5, diffusion=0.1, decay=0.05)
    field.inject(2, 2, 10.0)
    e0 = field.total_energy()
    field.step()
    assert field.grid[2][3] > 0.0
    assert field.total_energy() < e0
    assert field.peak()[:2] == (2, 2)

    immune = ImmuneLayer(fault_threshold=2)
    assert immune.record_fault("cap_x") is False
    assert immune.is_allowed("cap_x") is True
    assert immune.record_fault("cap_x") is True
    assert immune.is_allowed("cap_x") is False

    met = MetabolismController(budget_units=10.0)
    assert met.authorize_spend(7.0, essential=False) is True
    # Would drop below 20% essential reserve.
    assert met.authorize_spend(2.0, essential=False) is False
    assert met.authorize_spend(2.0, essential=True) is True

    pop = DynamicModelPopulation()
    pop.register(SpecialistMember("m_fast", "code", accuracy=0.80, cost_units=1.0))
    pop.register(SpecialistMember("m_heavy", "code", accuracy=0.85, cost_units=10.0))
    pop.register(SpecialistMember("m_weak", "code", accuracy=0.20, cost_units=1.0))
    assert pop.route("code").member_id == "m_fast"
    assert pop.prune_underperformers("code", min_accuracy=0.5) == ["m_weak"]


def test_ucis_orchestrator_evolves_only_on_independent_gain() -> None:
    base = CapabilityGenome("base", 0, [CapabilityGene("id", "identity", "list", "list")])
    worse = CapabilityGenome("worse", 1, [CapabilityGene("sq", "square", "list", "list")])
    better = CapabilityGenome("better", 1, [CapabilityGene("fp", "filter_positive", "list", "list")])

    orch = UCISOrchestrator(base, budget_units=50.0)

    def scorer(xs: list[float]) -> float:
        return sum(xs)

    data = [-5.0, 2.0, 3.0]

    v_worse = orch.evaluate_and_evolve(worse, data, set(), independent_score_fn=lambda xs: -abs(sum(xs) - 5.0))
    assert v_worse.accepted is False
    assert orch.active_genome.genome_id == "base"

    v_better = orch.evaluate_and_evolve(better, data, set(), independent_score_fn=scorer)
    assert v_better.accepted is True
    assert orch.active_genome.genome_id == "better"
    assert orch.non_weight_learning.verified_gains_by_category()["algorithm"] == pytest.approx(5.0)
    assert len(orch.timeline.events) == 2
