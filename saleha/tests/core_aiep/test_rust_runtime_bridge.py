"""Ground-truth tests for AIEPRustWorkspaceBridge."""

from __future__ import annotations

from pathlib import Path

from saleha.core.aiep import AIEPRustWorkspaceBridge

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
