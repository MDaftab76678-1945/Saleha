"""CLI wiring for `saleha dna` and `saleha twin`."""

from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path
from typing import Any

from click.testing import CliRunner, Result

from saleha.cli.commands import cli

CHECK_SCRIPT = textwrap.dedent(
    """
    import json
    import pathlib
    import sys

    dna = json.loads(pathlib.Path(".saleha/dna.json").read_text(encoding="utf-8"))
    role = dna["sections"]["persona"].get("role", "")
    print("twin check ran for role=%s" % role)
    sys.exit(1 if role == "regressed" else 0)
    """
)


def _init(runner: CliRunner, root: Path) -> Result:
    return runner.invoke(cli, ["dna", "init", "--root", str(root)])


def _evolve(runner: CliRunner, root: Path, patch: dict[str, Any], notes: str = "candidate") -> Result:
    return runner.invoke(
        cli,
        ["dna", "evolve", "--root", str(root), "--patch", json.dumps(patch), "--notes", notes],
    )


def _workspace(tmp_path: Path) -> Path:
    workspace = tmp_path / "project"
    workspace.mkdir()
    (workspace / "check.py").write_text(CHECK_SCRIPT, encoding="utf-8")
    return workspace


def test_dna_init_show_evolve_and_verify(tmp_path: Path) -> None:
    runner = CliRunner()
    root = tmp_path / "dna"

    created = _init(runner, root)
    assert created.exit_code == 0, created.output
    assert "genesis genome created" in created.output

    shown = runner.invoke(cli, ["dna", "show", "--root", str(root), "--json"])
    assert shown.exit_code == 0, shown.output
    genome = json.loads(shown.stdout)
    assert genome["version"] == 1
    assert genome["parent_id"] is None

    evolved = _evolve(runner, root, {"persona": {"role": "engineering partner"}})
    assert evolved.exit_code == 0, evolved.output
    assert "status: candidate (not active)" in evolved.output

    verified = runner.invoke(cli, ["dna", "verify", "--root", str(root)])
    assert verified.exit_code == 0, verified.output
    assert "valid: True" in verified.output

    history = runner.invoke(cli, ["dna", "history", "--root", str(root)])
    assert history.exit_code == 0
    assert "candidate" in history.output


def test_verify_fails_closed_on_a_tampered_genome(tmp_path: Path) -> None:
    runner = CliRunner()
    root = tmp_path / "dna"
    assert _init(runner, root).exit_code == 0

    index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    genome_id = index["genomes"][0]["genome_id"]
    path = root / f"{genome_id}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["sections"]["constitution"] = ["Fabricated passes are fine."]
    path.write_text(json.dumps(data), encoding="utf-8")

    verified = runner.invoke(cli, ["dna", "verify", "--root", str(root)])
    assert verified.exit_code == 1
    assert "valid: False" in verified.output
    assert "error:" in verified.output


def test_twin_compare_promotes_only_a_measured_green_candidate(tmp_path: Path) -> None:
    runner = CliRunner()
    root = tmp_path / "dna"
    workspace = _workspace(tmp_path)
    assert _init(runner, root).exit_code == 0
    assert _evolve(runner, root, {"persona": {"role": "engineering partner"}}).exit_code == 0

    index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    candidate = [entry for entry in index["genomes"] if entry["status"] == "candidate"][0]

    compared = runner.invoke(
        cli,
        [
            "twin", "compare",
            "--workspace", str(workspace),
            "--root", str(root),
            "--candidate", candidate["genome_id"],
            "--promote",
            "--reason", "twin kept the baseline check green",
            "--",
            sys.executable, "check.py",
        ],
    )
    assert compared.exit_code == 0, compared.output
    assert "promoted: True" in compared.output

    index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    statuses = {entry["genome_id"]: entry["status"] for entry in index["genomes"]}
    assert statuses[candidate["genome_id"]] == "active"

    promotions = json.loads((root / "promotions.json").read_text(encoding="utf-8"))
    assert promotions["promotions"]
    assert promotions["promotions"][-1]["evidence"]["promoted"] is True


def test_twin_compare_blocks_a_regression_and_keeps_the_active_genome(tmp_path: Path) -> None:
    runner = CliRunner()
    root = tmp_path / "dna"
    workspace = _workspace(tmp_path)
    assert _init(runner, root).exit_code == 0
    assert _evolve(runner, root, {"persona": {"role": "regressed"}}).exit_code == 0

    index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    active_before = [entry for entry in index["genomes"] if entry["status"] == "active"][0]
    candidate = [entry for entry in index["genomes"] if entry["status"] == "candidate"][0]

    compared = runner.invoke(
        cli,
        [
            "twin", "compare",
            "--workspace", str(workspace),
            "--root", str(root),
            "--candidate", candidate["genome_id"],
            "--promote",
            "--reason", "should not happen",
            "--",
            sys.executable, "check.py",
        ],
    )
    assert compared.exit_code != 0
    assert "regression: True" in compared.output
    assert "candidate was not promoted" in compared.output

    index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    statuses = {entry["genome_id"]: entry["status"] for entry in index["genomes"]}
    assert statuses[active_before["genome_id"]] == "active"
    assert statuses[candidate["genome_id"]] == "candidate"


def test_twin_compare_refuses_an_identical_candidate(tmp_path: Path) -> None:
    runner = CliRunner()
    root = tmp_path / "dna"
    workspace = _workspace(tmp_path)
    assert _init(runner, root).exit_code == 0
    index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    active = index["genomes"][0]["genome_id"]

    compared = runner.invoke(
        cli,
        [
            "twin", "compare",
            "--workspace", str(workspace),
            "--root", str(root),
            "--candidate", active,
            "--",
            sys.executable, "check.py",
        ],
    )
    assert compared.exit_code == 2
    assert "no new behavior" in compared.output


def test_dna_promote_refuses_a_hand_written_claim(tmp_path: Path) -> None:
    runner = CliRunner()
    root = tmp_path / "dna"
    assert _init(runner, root).exit_code == 0
    assert _evolve(runner, root, {"persona": {"role": "engineering partner"}}).exit_code == 0
    index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    candidate = [
        entry["genome_id"] for entry in index["genomes"] if entry["status"] == "candidate"
    ][0]
    evidence = tmp_path / "evidence.json"
    evidence.write_text(
        json.dumps({"baseline": {"exit_code": 0}, "candidate": {"exit_code": 0}}),
        encoding="utf-8",
    )

    refused = runner.invoke(
        cli,
        [
            "dna", "promote", candidate,
            "--root", str(root),
            "--evidence", str(evidence),
            "--reason", "trust me",
        ],
    )
    assert refused.exit_code != 0
    assert "must show a twin comparison that did run" in refused.output
    index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    statuses = {entry["genome_id"]: entry["status"] for entry in index["genomes"]}
    assert statuses[candidate] == "candidate"


def test_twin_run_reports_a_green_check(tmp_path: Path) -> None:
    runner = CliRunner()
    root = tmp_path / "dna"
    workspace = _workspace(tmp_path)
    assert _init(runner, root).exit_code == 0

    ran = runner.invoke(
        cli,
        [
            "twin", "run",
            "--workspace", str(workspace),
            "--root", str(root),
            "--",
            sys.executable, "check.py",
        ],
    )
    assert ran.exit_code == 0, ran.output
    assert "did run" in ran.output
    assert "True" in ran.output


def test_dna_selfevolve_promotes_only_after_a_measured_pass(tmp_path: Path) -> None:
    runner = CliRunner()
    root = tmp_path / "dna"
    workspace = _workspace(tmp_path)
    assert _init(runner, root).exit_code == 0
    before = json.loads((root / "index.json").read_text(encoding="utf-8"))
    active_before = [entry for entry in before["genomes"] if entry["status"] == "active"][0]["genome_id"]

    promoted = runner.invoke(
        cli,
        [
            "dna", "selfevolve",
            "--root", str(root),
            "--patch", json.dumps({"persona": {"role": "engineering partner"}}),
            "--workspace", str(workspace),
            "--notes", "self-evolution CLI probe",
            "--",
            sys.executable, "check.py",
        ],
    )
    assert promoted.exit_code == 0, promoted.output
    assert "promoted: True" in promoted.output

    index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    statuses = {entry["genome_id"]: entry["status"] for entry in index["genomes"]}
    assert statuses[active_before] == "archived"
    assert any(status == "active" for status in statuses.values())
    promotions = json.loads((root / "promotions.json").read_text(encoding="utf-8"))
    assert promotions["promotions"][-1]["evidence"]["promoted"] is True


def test_dna_selfevolve_leaves_a_regressed_candidate_inactive(tmp_path: Path) -> None:
    runner = CliRunner()
    root = tmp_path / "dna"
    workspace = _workspace(tmp_path)
    assert _init(runner, root).exit_code == 0
    before = json.loads((root / "index.json").read_text(encoding="utf-8"))
    active_before = [entry for entry in before["genomes"] if entry["status"] == "active"][0]["genome_id"]

    refused = runner.invoke(
        cli,
        [
            "dna", "selfevolve",
            "--root", str(root),
            "--patch", json.dumps({"persona": {"role": "regressed"}}),
            "--workspace", str(workspace),
            "--",
            sys.executable, "check.py",
        ],
    )
    assert refused.exit_code == 1, refused.output
    assert "measured: True" in refused.output
    assert "promoted: False" in refused.output

    index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    statuses = {entry["genome_id"]: entry["status"] for entry in index["genomes"]}
    assert statuses[active_before] == "active"
    assert "candidate" in statuses.values()


def test_dna_selfevolve_without_an_active_genome_exits_two(tmp_path: Path) -> None:
    runner = CliRunner()
    workspace = _workspace(tmp_path)
    refused = runner.invoke(
        cli,
        [
            "dna", "selfevolve",
            "--root", str(tmp_path / "empty-dna"),
            "--patch", json.dumps({"persona": {"role": "engineering partner"}}),
            "--workspace", str(workspace),
            "--",
            sys.executable, "check.py",
        ],
    )
    assert refused.exit_code == 2, refused.output
    assert "no active genome" in refused.output


def test_dna_stats_reports_a_measured_rate_per_genome(tmp_path: Path) -> None:
    from saleha.core.memory.task_history import UNATTRIBUTED_GENOME_ID, TaskHistory

    runner = CliRunner()
    root = tmp_path / "dna"
    assert _init(runner, root).exit_code == 0
    genome = json.loads(
        runner.invoke(cli, ["dna", "show", "--root", str(root), "--json"]).stdout
    )
    genome_id = genome["genome_id"]

    history_path = tmp_path / "history.jsonl"
    history = TaskHistory(str(history_path))
    history.log(goal="one", model="mock", success=True, attempts=1, code="", genome_id=genome_id)
    history.log(goal="two", model="mock", success=False, attempts=2, code="", genome_id=genome_id)
    history.log(goal="three", model="mock", success=False, attempts=1, code="")

    reported = runner.invoke(
        cli,
        ["dna", "stats", "--root", str(root), "--history", str(history_path)],
    )

    assert reported.exit_code == 0, reported.output
    assert genome_id[:12] in reported.output
    assert "50.0%" in reported.output
    assert "active" in reported.output
    assert UNATTRIBUTED_GENOME_ID[:12] in reported.output


def test_dna_stats_on_an_empty_history_says_so(tmp_path: Path) -> None:
    runner = CliRunner()
    root = tmp_path / "dna"
    assert _init(runner, root).exit_code == 0

    reported = runner.invoke(
        cli,
        [
            "dna", "stats", "--root", str(root),
            "--history", str(tmp_path / "missing-history.jsonl"),
        ],
    )

    assert reported.exit_code == 0, reported.output
    assert "No attributed runs yet" in reported.output


def test_dna_activate_requires_a_reason(tmp_path: Path) -> None:
    runner = CliRunner()
    root = tmp_path / "dna"
    assert _init(runner, root).exit_code == 0
    assert _evolve(runner, root, {"persona": {"role": "engineering partner"}}).exit_code == 0
    index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    candidate = [
        entry["genome_id"] for entry in index["genomes"] if entry["status"] == "candidate"
    ][0]

    refused = runner.invoke(
        cli, ["dna", "activate", candidate, "--root", str(root), "--reason", " "]
    )
    assert refused.exit_code != 0
    assert "non-empty reason" in refused.output
