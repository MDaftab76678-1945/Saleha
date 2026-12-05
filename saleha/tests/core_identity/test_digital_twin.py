"""Digital Twin: isolated execution, honest refusals and the regression gate."""

from __future__ import annotations

import json
import shutil
import sys
import textwrap
from pathlib import Path
from typing import Any

import pytest
from _pytest.monkeypatch import MonkeyPatch

from saleha.core.identity.digital_dna import (
    DigitalDNA,
    DNAStore,
    default_saleha_dna,
    default_sections,
)
from saleha.core.identity.digital_twin import DigitalTwinRunner, TwinCheck, compare_dna

CHECK_SCRIPT = textwrap.dedent(
    """
    import json
    import os
    import pathlib
    import sys

    dna = json.loads(pathlib.Path(".saleha/dna.json").read_text(encoding="utf-8"))
    pathlib.Path("sandbox_marker.txt").write_text("twin ran here", encoding="utf-8")
    print(json.dumps({
        "rules": len(dna["sections"]["constitution"]),
        "local_only": os.environ.get("SALEHA_LOCAL_ONLY"),
        "openai_key": os.environ.get("OPENAI_API_KEY"),
        "anthropic_token": os.environ.get("ANTHROPIC_AUTH_TOKEN"),
        "twin": os.environ.get("SALEHA_TWIN"),
        "dna_id": os.environ.get("SALEHA_DNA_ID"),
    }))
    sys.exit(0 if len(dna["sections"]["constitution"]) >= 6 else 1)
    """
)


def _workspace(tmp_path: Path) -> Path:
    workspace = tmp_path / "project"
    workspace.mkdir()
    (workspace / "check.py").write_text(CHECK_SCRIPT, encoding="utf-8")
    return workspace


def _check(workspace: Path, timeout_s: float = 60.0, **kwargs: Any) -> TwinCheck:
    return TwinCheck(
        workspace=workspace,
        command=(sys.executable, "check.py"),
        timeout_s=timeout_s,
        **kwargs,
    )


def _candidate(rule_count: int) -> DigitalDNA:
    sections = default_sections()
    sections["constitution"] = [
        f"Honesty rule {number}: never fabricate a measured result."
        for number in range(rule_count)
    ]
    return default_saleha_dna().evolve({"constitution": sections["constitution"]}, version=2)


def test_twin_runs_in_a_copy_and_leaves_the_workspace_untouched(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    dna = default_saleha_dna()
    observation = DigitalTwinRunner().run(dna, _check(workspace))

    assert observation.did_run is True
    assert observation.passed is True
    assert observation.exit_code == 0
    assert observation.refusal_reason == ""
    payload = json.loads(observation.stdout_tail.strip())
    assert payload["rules"] == len(dna.sections["constitution"])
    assert payload["dna_id"] == dna.genome_id
    assert payload["twin"] == "1"
    assert payload["local_only"] == "1"
    # The check wrote this inside the sandbox; the original workspace is clean.
    assert (workspace / "sandbox_marker.txt").exists() is False
    assert observation.sandbox_path == ""


def test_cloud_secrets_and_keys_are_stripped_from_the_twin_environment(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-leak")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "token-should-not-leak")
    observation = DigitalTwinRunner().run(
        default_saleha_dna(), _check(_workspace(tmp_path))
    )

    assert observation.passed is True
    payload = json.loads(observation.stdout_tail.strip())
    assert payload["openai_key"] is None
    assert payload["anthropic_token"] is None
    assert payload["local_only"] == "1"


def test_green_candidate_keeps_the_check_green(tmp_path: Path) -> None:
    baseline = default_saleha_dna()
    candidate = _candidate(8)
    comparison = compare_dna(baseline, candidate, _check(_workspace(tmp_path)))

    assert comparison.did_run is True
    assert comparison.promoted is True
    assert comparison.regression is False
    assert comparison.baseline is not None
    assert comparison.baseline.passed is True
    assert comparison.candidate is not None
    assert comparison.candidate.passed is True


def test_red_candidate_is_measured_as_a_regression(tmp_path: Path) -> None:
    baseline = default_saleha_dna()
    candidate = _candidate(3)
    comparison = compare_dna(baseline, candidate, _check(_workspace(tmp_path)))

    assert comparison.did_run is True
    assert comparison.promoted is False
    assert comparison.regression is True
    assert comparison.candidate is not None
    assert comparison.candidate.passed is False
    assert comparison.candidate.exit_code == 1
    assert "regressed" in comparison.reason


def test_identical_genomes_are_refused_as_no_new_behaviour(tmp_path: Path) -> None:
    dna = default_saleha_dna()
    comparison = compare_dna(dna, dna, _check(_workspace(tmp_path)))

    assert comparison.did_run is False
    assert comparison.promoted is False
    assert comparison.baseline is None
    assert comparison.candidate is None
    assert "no new behavior" in comparison.reason


def test_missing_command_is_a_refusal_not_a_pass(tmp_path: Path) -> None:
    check = TwinCheck(workspace=_workspace(tmp_path), command=(), timeout_s=30)
    observation = DigitalTwinRunner().run(default_saleha_dna(), check)

    assert observation.did_run is False
    assert observation.passed is False
    assert observation.exit_code is None
    assert "refuses to invent a check" in observation.refusal_reason


def test_missing_executable_is_a_refusal(tmp_path: Path) -> None:
    check = TwinCheck(
        workspace=_workspace(tmp_path),
        command=("saleha-definitely-not-on-path-xyz",),
        timeout_s=30,
    )
    observation = DigitalTwinRunner().run(default_saleha_dna(), check)

    assert observation.did_run is False
    assert observation.passed is False
    assert "not on PATH" in observation.refusal_reason


def test_missing_workspace_is_a_refusal(tmp_path: Path) -> None:
    check = TwinCheck(
        workspace=tmp_path / "does-not-exist",
        command=(sys.executable, "-c", "print('never runs')"),
        timeout_s=30,
    )
    observation = DigitalTwinRunner().run(default_saleha_dna(), check)

    assert observation.did_run is False
    assert "workspace is not a directory" in observation.refusal_reason


def test_timeout_is_reported_as_ran_but_failed(tmp_path: Path) -> None:
    check = TwinCheck(
        workspace=_workspace(tmp_path),
        command=(sys.executable, "-c", "import time; time.sleep(60)"),
        timeout_s=1.0,
    )
    observation = DigitalTwinRunner().run(default_saleha_dna(), check)

    assert observation.did_run is True
    assert observation.passed is False
    assert observation.exit_code is None
    assert observation.timed_out is True
    assert "timed out" in observation.refusal_reason


def test_baseline_red_means_nothing_is_promoted(tmp_path: Path) -> None:
    baseline = _candidate(3)
    candidate = _candidate(9)
    comparison = compare_dna(baseline, candidate, _check(_workspace(tmp_path)))

    assert comparison.did_run is True
    assert comparison.promoted is False
    assert comparison.regression is False
    assert comparison.baseline is not None
    assert comparison.baseline.passed is False
    assert "no green baseline" in comparison.reason


def test_invalid_dna_is_refused_before_anything_runs(tmp_path: Path) -> None:
    dna = default_saleha_dna()
    dna.sections["constitution"] = []
    observation = DigitalTwinRunner().run(dna, _check(_workspace(tmp_path)))

    assert observation.did_run is False
    assert observation.passed is False
    assert "invalid DNA" in observation.refusal_reason
    assert (tmp_path / "project" / "sandbox_marker.txt").exists() is False


def test_keep_sandbox_exposes_the_disposable_copy(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    observation = DigitalTwinRunner().run(
        default_saleha_dna(), _check(workspace, keep_sandbox=True)
    )
    sandbox = Path(observation.sandbox_path)
    try:
        assert sandbox.is_dir()
        assert (sandbox / "sandbox_marker.txt").exists()
        assert (sandbox / ".saleha" / "dna.json").exists()
        assert (workspace / "sandbox_marker.txt").exists() is False
    finally:
        shutil.rmtree(sandbox.parent, ignore_errors=True)


def test_the_comparison_record_is_accepted_as_promotion_evidence(tmp_path: Path) -> None:
    store = DNAStore(tmp_path / "dna")
    genesis = store.genesis()
    saved = store.save(_candidate(8))
    comparison = compare_dna(genesis, saved, _check(_workspace(tmp_path)))

    assert comparison.promoted is True
    store.promote(saved.genome_id, comparison.as_dict(), reason="measured in the twin")
    assert store.active().genome_id == saved.genome_id


@pytest.mark.parametrize("timeout_s", [0, -1])
def test_non_positive_timeout_is_refused(tmp_path: Path, timeout_s: int) -> None:
    check = TwinCheck(
        workspace=_workspace(tmp_path),
        command=(sys.executable, "-c", "pass"),
        timeout_s=timeout_s,
    )
    assert "timeout_s" in check.validate()
