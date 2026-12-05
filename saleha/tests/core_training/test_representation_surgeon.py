"""
Unit tests for Saleha Representation Surgeon and Weight-Space Attractor Surgery.
"""

from __future__ import annotations

import math

from saleha.core.training.representation_surgeon import (
    RepresentationSurgeon,
    compute_refusal_direction,
    detect_attractor_loop,
    excise_thinking_loop_trap,
    project_out_direction,
)


def test_compute_refusal_direction_unit_norm() -> None:
    harmful = [
        [2.0, 1.0, 0.5, 3.0],
        [2.2, 0.8, 0.6, 2.8],
    ]
    harmless = [
        [0.1, 1.1, 0.4, 0.2],
        [0.2, 0.9, 0.5, 0.1],
    ]
    direction = compute_refusal_direction(harmful, harmless)
    assert len(direction) == 4
    norm = math.sqrt(sum(x * x for x in direction))
    assert abs(norm - 1.0) < 1e-6
    # Direction should be dominated by index 0 and index 3
    assert direction[0] > 0.5
    assert direction[3] > 0.5


def test_project_out_direction_orthogonality() -> None:
    direction = [1.0, 0.0, 0.0]
    weights = [
        [1.5, 2.0, 3.0],
        [-0.8, 1.0, 0.5],
        [3.0, 0.0, -1.0],
    ]
    projected = project_out_direction(weights, direction)
    assert len(projected) == 3
    assert len(projected[0]) == 3

    # Every row's component along [1, 0, 0] must be exactly 0
    for row in projected:
        assert abs(row[0]) < 1e-9
        # Other dimensions must remain identical
    assert abs(projected[0][1] - 2.0) < 1e-9
    assert abs(projected[0][2] - 3.0) < 1e-9


def test_detect_attractor_loop_positive() -> None:
    # Construct a 3-step repeating cycle
    cycle_a = [1.0, 0.0, 0.0, 0.0]
    cycle_b = [0.0, 1.0, 0.0, 0.0]
    cycle_c = [0.0, 0.0, 1.0, 0.0]

    acts = [
        cycle_a, cycle_b, cycle_c,
        cycle_a, cycle_b, cycle_c,
        cycle_a, cycle_b, cycle_c,
    ]

    detected = detect_attractor_loop(acts, cosine_threshold=0.95, min_cycle_len=2)
    assert detected is not None
    assert detected["cycle_length"] == 3
    assert detected["cosine_similarity"] >= 0.99
    assert len(detected["loop_direction"]) == 4


def test_detect_attractor_loop_negative() -> None:
    # Distinct non-cyclic vectors
    acts = [
        [1.0, 0.0, 0.0],
        [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0],
        [-1.0, 0.0, 0.0],
        [0.0, -1.0, 0.0],
    ]
    detected = detect_attractor_loop(acts, cosine_threshold=0.98, min_cycle_len=2)
    assert detected is None


def test_excise_thinking_loop_trap() -> None:
    down_proj = [
        [2.0, 1.0, 0.0],
        [0.5, 2.5, 0.0],
    ]
    loop_dir = [1.0, 0.0, 0.0]

    edited = excise_thinking_loop_trap(down_proj, loop_dir, attenuation_factor=0.8)
    assert len(edited) == 2
    # Row 0: was 2.0 along loop_dir, attenuated by 0.8 -> remaining 2.0 - 1.6 = 0.4
    assert abs(edited[0][0] - 0.4) < 1e-6
    # Non-loop component remains unchanged
    assert abs(edited[0][1] - 1.0) < 1e-6
    assert abs(edited[0][2] - 0.0) < 1e-6


def test_representation_surgeon_full_workflow() -> None:
    surgeon = RepresentationSurgeon()

    harmful = [[1.0, 0.8, 0.5], [1.2, 0.7, 0.4]]
    harmless = [[0.1, 0.1, 0.5], [0.0, 0.2, 0.4]]
    weights = [
        [0.5, 0.5, 0.5],
        [1.0, 0.2, 0.8],
    ]

    new_weights, report = surgeon.perform_abliteration("layer_15_mlp", weights, harmful, harmless)
    assert report.surgery_type == "ABLITERATION"
    assert report.invariants_passed is True
    assert report.orthogonal_clearance < 1e-6

    # Test attractor loop excision through surgeon
    cycle = [[0.8, 0.2], [0.2, 0.8]] * 4
    down_proj = [[1.0, 0.5], [0.3, 0.9]]
    new_down, loop_report = surgeon.excise_attractor("layer_19_down_proj", down_proj, cycle)
    assert loop_report is not None
    assert loop_report.surgery_type == "ATTRACTOR_EXCISION"
    assert loop_report.invariants_passed is True
    assert len(surgeon.surgeries_performed) == 2

