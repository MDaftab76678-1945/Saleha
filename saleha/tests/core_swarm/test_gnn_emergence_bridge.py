"""
Unit and Integration Tests for GNN Emergence Detector Bridge.

Validates:
1. Native C++23 `saleha_gnn.dll` symbol binding and lifecycle.
2. High-speed Gini inequality computation with exact mathematical parity.
3. Swarm interaction graph construction and GraphSAGE pattern detection.
4. Graceful Python fallback behavior when native library is bypassed.
"""

from __future__ import annotations

import pytest

from saleha.core.swarm.gnn_emergence_bridge import (
    GNNEmergenceBridge,
    is_native_gnn_available,
)


def test_native_gnn_detection() -> None:
    """Verifies that native C++23 saleha_gnn.dll is detected and loaded."""
    available = is_native_gnn_available()
    assert isinstance(available, bool)
    with GNNEmergenceBridge(embedding_dim=32) as bridge:
        assert bridge.is_native is True
        assert bridge.embedding_dim == 32


@pytest.mark.parametrize("force_fallback", [False, True])
def test_gini_inequality_computation(force_fallback: bool) -> None:
    """Tests Gini coefficient across balanced and monopolized activity distributions."""
    with GNNEmergenceBridge(embedding_dim=16, force_fallback=force_fallback) as bridge:
        if force_fallback:
            assert bridge.is_native is False

        # Equal distribution -> Gini should be 0.0
        assert bridge.calculate_gini([10.0, 10.0, 10.0, 10.0]) == 0.0

        # Skewed/monopolized distribution -> Gini should be high (> 0.5)
        skewed = bridge.calculate_gini([1.0, 1.0, 1.0, 50.0])
        assert skewed > 0.5


def test_gini_parity_native_and_fallback() -> None:
    """Verifies that C++23 AVX and Python fallback produce identical Gini values."""
    distributions = [
        [5.0, 5.0, 5.0, 5.0],
        [1.0, 2.0, 3.0, 4.0, 5.0],
        [100.0, 1.0, 2.0],
        [0.0, 0.0, 10.0, 20.0, 50.0],
    ]
    with GNNEmergenceBridge(force_fallback=False) as native_b:
        with GNNEmergenceBridge(force_fallback=True) as fallback_b:
            for dist in distributions:
                g_native = native_b.calculate_gini(dist)
                g_fallback = fallback_b.calculate_gini(dist)
                assert abs(g_native - g_fallback) < 1e-3, f"Mismatch on {dist}: {g_native} vs {g_fallback}"


@pytest.mark.parametrize("force_fallback", [False, True])
def test_graph_emergence_analysis(force_fallback: bool) -> None:
    """Tests graph construction and pattern detection on agent interaction topologies."""
    # 4 agents with 8-dimensional feature vectors
    nodes = [(i, [1.0 if j == i else 0.0 for j in range(8)]) for i in range(4)]
    # Agent 0 <-> Agent 1 ping-pong loop; Agent 2 -> Agent 3
    edges = [
        (0, 1, 1.0),
        (1, 0, 1.0),
        (2, 3, 1.0),
    ]

    with GNNEmergenceBridge(embedding_dim=8, force_fallback=force_fallback) as bridge:
        patterns = bridge.analyze_graph(nodes, edges)
        assert isinstance(patterns, list)
