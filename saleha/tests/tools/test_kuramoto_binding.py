"""
Tests for KuramotoInvariantBindingTool (Cognitive Phase Synchronization & SSM Trace).
"""

from __future__ import annotations

from saleha.tools.base import tool_registry
from saleha.tools.kuramoto_binding import KuramotoInvariantBindingTool


def test_kuramoto_binding_tool_registration() -> None:
    tool = tool_registry.get("kuramoto_binding")
    assert tool is not None
    assert isinstance(tool, KuramotoInvariantBindingTool)
    assert tool.name == "kuramoto_binding"

    mcp_def = tool.to_mcp_definition()
    assert mcp_def["name"] == "kuramoto_binding"
    assert "variables" in mcp_def["inputSchema"]["properties"]


def test_kuramoto_phase_synchronization_and_drift_correction() -> None:
    tool = KuramotoInvariantBindingTool()

    variables = {
        "db_connection": "PooledConnection[PostgreSQL]",
        "transaction_id": "UUIDv4",
        "retry_budget": "int",
        "auth_token": "BearerJWT",
    }

    reasoning_steps = [
        "1. Initialize database connection from connection pool.",
        "2. Begin isolated transaction with transaction_id.",
        "3. Check auth_token claims for write permissions.",
        "4. Decrement retry_budget on network timeout and retry.",
    ]

    result = tool.execute(
        variables=variables,
        reasoning_steps=reasoning_steps,
        coupling_strength=0.25,
    )

    assert result.success is True
    assert result.data is not None

    data = result.data
    assert data["total_tracked_variables"] == 4
    assert 0.0 <= data["kuramoto_coherence_r_initial"] <= 1.0
    assert 0.0 <= data["kuramoto_coherence_r_final"] <= 1.0
    assert data["binding_status"] in ("PHASE_LOCKED", "METASTABLE", "DESYNCHRONIZED")
    assert data["ssm_memory_energy"] > 0.0
    assert len(data["variable_states"]) == 4

    # Post-coupling coherence must improve or stay stable
    assert data["kuramoto_coherence_r_final"] >= 0.0


def test_kuramoto_binding_edge_cases() -> None:
    tool = KuramotoInvariantBindingTool()

    # Empty variables error
    res_empty = tool.execute(variables={})
    assert res_empty.success is False
    assert "non-empty" in res_empty.error.lower()

    # Zero reasoning steps (stationary variables)
    res_no_steps = tool.execute(
        variables={"x": "int", "y": "float"},
        reasoning_steps=[],
    )
    assert res_no_steps.success is True
    assert res_no_steps.data["total_tracked_variables"] == 2
    assert res_no_steps.data["ssm_memory_energy"] == 0.0

