"""Ground-truth tests for the Master Architecture Register."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.architecture.register import (
    AIEPXIdea,
    ArchitectureComponent,
    ArchitectureEvidence,
    ArchitectureLayer,
    ArchitecturalDecision,
    DecisionStatus,
    MasterArchitectureRegister,
    SubHarness,
    build_default_architecture_register,
    render_markdown,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DOC_PATH = REPO_ROOT / "docs" / "MASTER_ARCHITECTURE_REGISTER_v1.0.md"

EXPECTED_LAYERS = {f"L{i}" for i in range(1, 9)}
EXPECTED_IDEAS = {f"AIEPX-{i:02d}" for i in range(1, 10)}
EXPECTED_HARNESSES = {f"HAR-{i:02d}" for i in range(1, 10)}
EXPECTED_WORKSTREAMS = {f"WS-{i:02d}" for i in range(1, 16)} | {"NAIF-v0.1", "CQ-v0.1"}


def test_default_register_covers_layers_ideas_harnesses_and_verifies() -> None:
    reg = build_default_architecture_register(REPO_ROOT)
    assert set(reg.layers) == EXPECTED_LAYERS
    assert set(reg.ideas) == EXPECTED_IDEAS
    assert set(reg.harnesses) == EXPECTED_HARNESSES
    assert len(reg.components) >= 40
    assert len(reg.decisions) >= 8

    for layer_id in EXPECTED_LAYERS:
        assert reg.components_for_layer(layer_id), f"{layer_id} has no components"

    for idea in reg.ideas.values():
        assert idea.falsifiable_hypothesis.strip()
        assert idea.validation_protocol.strip()
        assert idea.subsystem_paths
        assert idea.evidence != ArchitectureEvidence.UNRESOLVED

    for harness in reg.harnesses.values():
        assert harness.responsibilities
        assert harness.subsystem_paths
        assert harness.evidence == ArchitectureEvidence.IMPLEMENTED

    # Only a locally demonstrated benchmark may claim demonstrated evidence.
    demonstrated = [i.idea_id for i in reg.ideas.values() if i.evidence == ArchitectureEvidence.DEMONSTRATED]
    assert demonstrated == ["AIEPX-05"]

    verification = reg.verify()
    assert verification.ok is True, verification.issues
    assert verification.missing_paths == []
    assert verification.missing_required_paths == []
    assert len(verification.invariant_checks) == 5
    assert all(check.passed for check in verification.invariant_checks)
    assert verification.retained_legacy_names >= len(EXPECTED_WORKSTREAMS)


def test_register_retains_all_legacy_workstreams_and_supersession_links() -> None:
    reg = build_default_architecture_register(REPO_ROOT)
    legacy_names = {name for _, name in reg.retained_legacy_names()}
    assert EXPECTED_WORKSTREAMS.issubset(legacy_names)

    superseded = {c.component_id: c.superseded_by for c in reg.components.values() if c.superseded_by}
    assert superseded["CMP-RTRH-V09"] == "CMP-RTRH"
    assert superseded["CMP-HARNESSES-META"] == "CMP-HARNESS-CORE"
    for target in superseded.values():
        assert target in reg.components

    decisions = {d.decision_id: d for d in reg.decisions.values()}
    assert decisions["AD-01"].status == DecisionStatus.BINDING
    assert decisions["AD-02"].status == DecisionStatus.BINDING
    assert "not a normal orchestrator" in decisions["AD-02"].title.lower()
    assert any(d.status == DecisionStatus.BINDING for d in reg.decisions.values())
    assert [d.decision_id for d in reg.decisions.values() if d.status != DecisionStatus.BINDING] == []


def test_missing_file_claim_is_rejected_and_default_builder_downgrades_honestly(tmp_path: Path) -> None:
    empty_reg = build_default_architecture_register(tmp_path)
    real_reg = build_default_architecture_register(REPO_ROOT)

    # Nothing is dropped when files are absent: components are retained but downgraded.
    assert set(empty_reg.components) == set(real_reg.components)
    assert set(empty_reg.ideas) == set(real_reg.ideas)
    assert all(c.evidence == ArchitectureEvidence.UNRESOLVED for c in empty_reg.components.values())
    assert all(i.evidence == ArchitectureEvidence.UNRESOLVED for i in empty_reg.ideas.values())
    assert all(h.evidence == ArchitectureEvidence.UNRESOLVED for h in empty_reg.harnesses.values())
    assert all(d.status == DecisionStatus.UNRESOLVED for d in empty_reg.decisions.values())

    verification = empty_reg.verify()
    assert verification.missing_paths
    assert verification.missing_required_paths == []
    assert verification.ok is True

    with pytest.raises(FileNotFoundError):
        empty_reg.register_component(
            ArchitectureComponent(
                "CMP-BAD",
                "Phantom component",
                (),
                ("saleha/core/does_not_exist.py",),
                "L1",
                ArchitectureEvidence.IMPLEMENTED,
            )
        )

    with pytest.raises(FileNotFoundError):
        empty_reg.register_idea(
            AIEPXIdea(
                "AIEPX-BAD",
                "Phantom idea",
                "thesis",
                "falsifiable hypothesis",
                "protocol",
                ("saleha/core/does_not_exist.py",),
                ArchitectureEvidence.IMPLEMENTED,
            )
        )

    with pytest.raises(FileNotFoundError):
        empty_reg.register_harness(
            SubHarness(
                "HAR-BAD",
                "Phantom harness",
                ("responsibility",),
                ("saleha/core/does_not_exist.py",),
                ArchitectureEvidence.IMPLEMENTED,
            )
        )

    with pytest.raises(FileNotFoundError):
        empty_reg.register_decision(
            ArchitecturalDecision(
                "AD-BAD",
                "Phantom decision",
                "statement",
                DecisionStatus.BINDING,
                "context",
                ("saleha/core/does_not_exist.py",),
            )
        )


def test_structural_validation_rejects_duplicates_unknown_layers_and_empty_hypotheses(
    tmp_path: Path,
) -> None:
    reg = MasterArchitectureRegister(tmp_path)
    layer = ArchitectureLayer("L1", "Test layer", "purpose", "boundary")
    reg.register_layer(layer)
    with pytest.raises(ValueError):
        reg.register_layer(layer)

    with pytest.raises(ValueError):
        reg.register_component(
            ArchitectureComponent(
                "CMP-UNKNOWN-LAYER",
                "Bad layer",
                (),
                (".",),
                "L99",
                ArchitectureEvidence.UNRESOLVED,
            )
        )

    with pytest.raises(ValueError):
        reg.register_idea(
            AIEPXIdea(
                "AIEPX-EMPTY",
                "No hypothesis",
                "thesis",
                "   ",
                "protocol",
                (),
                ArchitectureEvidence.RESEARCH,
            )
        )


def test_invariant_probes_produce_measured_evidence() -> None:
    reg = build_default_architecture_register(REPO_ROOT)
    checks = {check.invariant_id: check for check in reg.run_invariant_checks()}
    assert set(checks) == {"INV-01", "INV-02", "INV-03", "INV-04", "INV-05"}
    assert "self-certification disabled" in checks["INV-01"].detail
    assert "one-use validation split rejected" in checks["INV-02"].detail
    assert "rolled back" in checks["INV-03"].detail
    assert "wait-for cycle rejected" in checks["INV-04"].detail
    assert "readonly profile removed" in checks["INV-05"].detail


def test_markdown_document_is_exactly_rendered_from_register() -> None:
    reg = build_default_architecture_register(REPO_ROOT)
    rendered = render_markdown(reg)
    assert DOC_PATH.exists()
    assert DOC_PATH.read_text(encoding="utf-8") == rendered
    for expected_id in sorted(EXPECTED_LAYERS | EXPECTED_IDEAS | EXPECTED_HARNESSES):
        assert expected_id in rendered


def test_gap_01_closed_with_aft_foundation_evidence() -> None:
    reg = build_default_architecture_register(REPO_ROOT)
    gap = reg.gaps["GAP-01"]
    assert gap.status.value == "closed"
    assert "foundation_model.py" in gap.resolution
    cmp_aft = reg.components["CMP-AFT"]
    assert "saleha/core/aft/foundation_model.py" in cmp_aft.paths
    assert (REPO_ROOT / "saleha/core/aft/foundation_model.py").is_file()
    assert reg.gaps["GAP-01"] not in reg.open_gaps()
    assert len(reg.open_gaps()) == len(reg.gaps) - 1


def test_cli_architecture_json_gaps_and_verify() -> None:
    runner = CliRunner()

    res = runner.invoke(cli, ["rsi", "architecture", "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["verification"]["ok"] is True
    assert {layer["layer_id"] for layer in data["layers"]} == EXPECTED_LAYERS
    assert {idea["idea_id"] for idea in data["aiepx_ideas"]} == EXPECTED_IDEAS
    assert {h["harness_id"] for h in data["sub_harnesses"]} == EXPECTED_HARNESSES
    assert len(data["components"]) >= 40
    assert any(d["decision_id"] == "AD-02" for d in data["decisions"])
    assert any(g["gap_id"] == "GAP-01" for g in data["gaps"])

    gaps_res = runner.invoke(cli, ["rsi", "architecture", "--gaps"])
    assert gaps_res.exit_code == 0, gaps_res.output
    assert "GAP-01" in gaps_res.output

    verify_res = runner.invoke(cli, ["rsi", "architecture", "--verify"])
    assert verify_res.exit_code == 0, verify_res.output
    assert "Verification: ok" in verify_res.output
