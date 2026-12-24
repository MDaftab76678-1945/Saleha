"""Ground-truth tests for AIEPRustWorkspaceBridge and the native aiep/ bridge."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from saleha.core.aiep import (
    AIEP_NATIVE_CRATES,
    AIEPNativeWorkspaceBridge,
    AIEPRustWorkspaceBridge,
    ToolchainProbe,
)

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_rust_bridge_inspects_real_crates_and_aor_ck_parity() -> None:
    bridge = AIEPRustWorkspaceBridge(REPO_ROOT)
    statuses = bridge.inspect_crates()
    assert statuses["aor-ck"].exists is True
    assert statuses["aor-ck"].cargo_toml_present is True
    assert len(statuses["aor-ck"].source_files) >= 5
    assert statuses["agent-memory-dag"].exists is True

    parity = bridge.verify_aor_ck_parity()
    assert all(parity.values()) is True


def test_rust_bridge_reports_honestly_when_linker_absent() -> None:
    bridge = AIEPRustWorkspaceBridge(REPO_ROOT)
    probe = bridge.probe_toolchain()
    res = bridge.run_crate_tests("aor-ck")
    if not probe.can_link:
        assert res.executed is False
        assert res.passed is False
        assert "Cannot run cargo test" in res.reason
    else:
        assert res.executed is True


def test_native_workspace_bridge_inspects_real_aiep_crates() -> None:
    bridge = AIEPNativeWorkspaceBridge(REPO_ROOT)
    crates = bridge.inspect_crates()
    assert set(crates) == set(AIEP_NATIVE_CRATES)
    for name in AIEP_NATIVE_CRATES:
        status = crates[name]
        assert status.exists is True, name
        assert status.cargo_toml_present is True, name
        assert status.source_files, name
    runtime_files = crates["aiep-runtime"].source_files
    assert any(path.endswith("aiep-runtime/tests/runtime.rs") for path in runtime_files)
    surfaces = bridge.verify_native_surfaces()
    assert all(surfaces.values()) is True, surfaces


def test_native_workspace_bridge_reports_missing_manifest_honestly(tmp_path: Path) -> None:
    bridge = AIEPNativeWorkspaceBridge(tmp_path)
    assert bridge.declared_members() == []
    assert bridge.inspect_crates() == {}
    result = bridge.run_workspace_tests()
    assert result.executed is False
    assert result.passed is False
    assert "aiep/Cargo.toml not found" in result.reason


def test_native_workspace_bridge_reports_missing_linker_honestly(monkeypatch: pytest.MonkeyPatch) -> None:
    bridge = AIEPNativeWorkspaceBridge(REPO_ROOT)
    fake_probe = ToolchainProbe(
        cargo_path=None,
        rustc_path=None,
        linker_path=None,
        can_link=False,
        detail="cargo or rustc missing from PATH",
    )
    monkeypatch.setattr(bridge, "probe_toolchain", lambda: fake_probe)
    result = bridge.run_workspace_tests()
    assert result.executed is False
    assert result.passed is False
    assert "Cannot run cargo test" in result.reason


@pytest.mark.skipif(
    os.environ.get("AIEP_RUN_RUST_TESTS") != "1",
    reason="set AIEP_RUN_RUST_TESTS=1 to execute cargo test for aiep/ (also run in CI rust-native job)",
)
def test_native_workspace_bridge_runs_real_workspace_tests() -> None:
    bridge = AIEPNativeWorkspaceBridge(REPO_ROOT)
    result = bridge.run_workspace_tests(timeout_s=600.0)
    assert result.executed is True, result.reason
    assert result.passed is True, f"{result.reason}\n{result.stdout_tail}\n{result.stderr_tail}"
