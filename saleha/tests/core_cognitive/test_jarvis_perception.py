"""
Unit tests for Saleha Jarvis Perception & Relational Engine (saleha/core/cognitive/jarvis_perception.py).
"""

from __future__ import annotations

from saleha.core.cognitive.jarvis_perception import (
    BeliefAnalysisReport,
    JarvisPerceptionEngine,
    JarvisPerceptionReport,
    PhysicsSimulationReport,
    StructuralAnalogyReport,
)


def test_jarvis_physics_simulation_stability_and_falling() -> None:
    """Verify naive physics support, gravity, and containment mental simulation."""
    engine = JarvisPerceptionEngine()

    objects = [
        {"name": "table", "supported_by": "floor"},
        {"name": "cup", "supported_by": "table", "contains": ["coffee"]},
        {"name": "apple", "supported_by": None},  # unsupported, should fall
    ]

    report: PhysicsSimulationReport = engine.simulate_physics(
        objects_spec=objects,
        actions=[("remove_support", "cup")],
    )

    assert report.object_count == 3
    assert "apple" in report.unsupported_objects
    assert "cup" in report.unsupported_objects  # support was removed
    assert "cup" in report.spilling_containers  # unsupported container with liquid spills
    assert report.is_stable is False
    assert len(report.simulation_log) == 1
    assert "cup falls" in report.simulation_log[0]


def test_jarvis_theory_of_mind_sally_anne() -> None:
    """Verify Sally-Anne false belief detection for divergent agent knowledge."""
    engine = JarvisPerceptionEngine()

    # Agent believes item is in box_a, but objective reality moved it to box_b
    false_report: BeliefAnalysisReport = engine.evaluate_beliefs(
        agent_name="sally",
        knowledge=["door_closed", "box_a"],
        beliefs=["box_a"],
        reality="box_b",
    )
    assert false_report.has_false_belief is True
    assert "incompatible with reality" in false_report.diagnostic

    # Agent beliefs aligned with reality
    true_report: BeliefAnalysisReport = engine.evaluate_beliefs(
        agent_name="anne",
        knowledge=["door_closed", "box_b"],
        beliefs=["box_b"],
        reality="box_b",
    )
    assert true_report.has_false_belief is False
    assert "align with reality" in true_report.diagnostic


def test_jarvis_gentner_relational_analogy() -> None:
    """Verify structural alignment between schemas sharing relational vocabulary."""
    engine = JarvisPerceptionEngine()

    solar_rels = [
        ("sun", "orbits", "earth"),
        ("sun", "attracts", "earth"),
    ]
    atom_rels = [
        ("nucleus", "orbits", "electron"),
        ("nucleus", "attracts", "electron"),
    ]
    kitchen_rels = [
        ("chef", "bakes", "bread"),
        ("bread", "contains", "yeast"),
    ]

    # Perfect analogy: identical relation names
    match_report: StructuralAnalogyReport = engine.align_analogy(
        source_domain="solar_system",
        source_relations=solar_rels,
        target_domain="atom",
        target_relations=atom_rels,
    )
    assert match_report.alignment_score == 1.0
    assert match_report.is_analogous is True
    assert "orbits" in match_report.common_relations
    assert "attracts" in match_report.common_relations

    # Disjoint vocabulary: zero analogy
    kitchen_report: StructuralAnalogyReport = engine.align_analogy(
        source_domain="solar_system",
        source_relations=solar_rels,
        target_domain="kitchen",
        target_relations=kitchen_rels,
    )
    assert kitchen_report.alignment_score == 0.0
    assert kitchen_report.is_analogous is False


def test_jarvis_full_scene_perception() -> None:
    """Verify unified multimodal perception across all three subdomains."""
    engine = JarvisPerceptionEngine()

    scene = {
        "physics": {
            "objects": [{"name": "pedestal", "supported_by": "ground"}],
        },
        "theory_of_mind": {
            "agent": "observer_agent",
            "knowledge": ["safe_zone"],
            "beliefs": ["safe_zone"],
            "reality": "safe_zone",
        },
        "analogy": {
            "source_domain": "hydraulics",
            "source_relations": [("pipe", "flows_to", "valve")],
            "target_domain": "electronics",
            "target_relations": [("wire", "flows_to", "resistor")],
        },
    }

    report: JarvisPerceptionReport = engine.perceive_scene(scene)

    assert report.physics is not None
    assert report.physics.is_stable is True
    assert report.theory_of_mind is not None
    assert report.theory_of_mind.has_false_belief is False
    assert report.analogy is not None
    assert report.analogy.alignment_score == 1.0
    assert "Physics:" in report.summary
    assert "ToM:" in report.summary
    assert "Analogy:" in report.summary

