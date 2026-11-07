"""
Tests for Saleha Sovereign Platform Engine (SPE).

Physically verifies that Saleha can autonomously synthesize, physically verify,
hot-mount, and execute its own platform services.
"""

from __future__ import annotations

import pytest
from saleha.core.platform.sovereign_platform_engine import (
    PlatformServiceArtifact,
    SovereignCategory,
    SovereignObjective,
    SovereignPlatformEngine,
)


@pytest.fixture
def engine() -> SovereignPlatformEngine:
    return SovereignPlatformEngine()


def test_canonical_blueprints_registered(engine: SovereignPlatformEngine) -> None:
    blueprints = engine.list_blueprints()
    assert len(blueprints) >= 4
    categories = {b["category"] for b in blueprints}
    assert SovereignCategory.CRYPTO_ARBITRAGE.value in categories
    assert SovereignCategory.HIGH_SCALE_MESSAGING.value in categories
    assert SovereignCategory.DECENTRALIZED_P2P.value in categories
    assert SovereignCategory.AUTONOMOUS_FULLSTACK.value in categories


def test_crypto_arbitrage_synthesis_and_execution(engine: SovereignPlatformEngine) -> None:
    artifact = engine.synthesize_platform_service("OBJ_CRYPTO_ARBITRAGE_L1")
    assert artifact.service_id.startswith("srv_crypto_arbitrage_")
    assert artifact.status == "synthesized"

    # Verify sandbox execution
    receipt = engine.verify_platform_service(artifact.service_id)
    assert receipt.is_fully_valid
    assert receipt.ast_clean is True
    assert receipt.sandbox_executed is True
    assert receipt.invariants_verified is True
    assert artifact.status == "verified"

    # Mount live
    mounted = engine.mount_service(artifact.service_id)
    assert mounted is True
    assert artifact.status == "active"

    # Execute request
    payload = {"rate_ab": 150.0, "rate_bc": 0.00035, "rate_ca": 20.0, "capital": 10.0}
    res = engine.execute_service(artifact.service_id, payload)
    assert res["success"] is True
    result_data = res["result"]
    assert "profitable" in result_data
    assert "gross_spread_bps" in result_data
    assert res["metrics"]["invocations"] == 1


def test_high_scale_bus_synthesis_and_execution(engine: SovereignPlatformEngine) -> None:
    artifact = engine.synthesize_platform_service("OBJ_HIGH_SCALE_BUS_10M")
    receipt = engine.verify_platform_service(artifact.service_id)
    assert receipt.is_fully_valid

    mounted = engine.mount_service(artifact.service_id)
    assert mounted is True

    # Dispatch multiple events
    for i in range(5):
        res = engine.execute_service(
            artifact.service_id,
            {"key": f"tenant_{i % 3}", "message": {"order_id": 1000 + i}},
        )
        assert res["success"] is True
        assert res["result"]["status"] == "routed"

    assert artifact.metrics["invocations"] == 5
    assert artifact.metrics["throughput_ops_sec"] > 0


def test_decentralized_p2p_mesh(engine: SovereignPlatformEngine) -> None:
    artifact = engine.synthesize_platform_service("OBJ_DECENTRALIZED_P2P_MESH")
    receipt = engine.verify_platform_service(artifact.service_id)
    assert receipt.is_fully_valid

    # Execute with valid peer
    res = engine.execute_service(
        artifact.service_id,
        {"peer_id": "node_alpha", "payload": "epoch_consensus", "nonce": "42"},
    )
    assert res["success"] is True
    assert res["result"]["authenticated"] is True
    assert res["result"]["consensus_quorum"] is True


def test_autonomous_fullstack_runtime(engine: SovereignPlatformEngine) -> None:
    artifact = engine.synthesize_platform_service("OBJ_AUTONOMOUS_FULLSTACK_RUNTIME")
    receipt = engine.verify_platform_service(artifact.service_id)
    assert receipt.is_fully_valid

    # Set value
    res_set = engine.execute_service(
        artifact.service_id,
        {"action": "set", "key": "app_theme", "value": "cyber_dark"},
    )
    assert res_set["success"] is True

    # Get value
    res_get = engine.execute_service(
        artifact.service_id,
        {"action": "query", "key": "app_theme"},
    )
    assert res_get["success"] is True
    assert res_get["result"]["value"] == "cyber_dark"


def test_telemetry_reporting(engine: SovereignPlatformEngine) -> None:
    # Build and execute two services
    srv1 = engine.synthesize_platform_service("OBJ_CRYPTO_ARBITRAGE_L1")
    engine.execute_service(srv1.service_id, {"rate_ab": 150.0, "rate_bc": 0.00035, "rate_ca": 20.0})

    srv2 = engine.synthesize_platform_service("OBJ_HIGH_SCALE_BUS_10M")
    engine.execute_service(srv2.service_id, {"key": "stream", "message": "ping"})

    telemetry = engine.get_system_telemetry()
    assert telemetry["total_artifacts"] >= 2
    assert telemetry["active_services_count"] >= 2
    assert telemetry["total_invocations"] >= 2
    assert telemetry["cumulative_sovereign_utility"] > 0.0
