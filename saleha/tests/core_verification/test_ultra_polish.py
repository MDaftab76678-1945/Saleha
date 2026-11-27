"""Tests for the Ultra-Polish upgrades across SelfHealing, ParallelSolver, CodeMender, and Live."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.cli.unified_agent import SalehaUnifiedSession
from saleha.core.loop.parallel_solver import ParallelSolver
from saleha.core.loop.self_healing import SelfHealingEngine
from saleha.core.platform.fast_inference import InferenceResult
from saleha.core.verification.local_codemender import (
    LocalCodeMender,
    deep_scan_python_cwes,
    scan_python_cwes,
    suggest_safe_remediation,
)


def test_self_healing_recap_retains_early_assertion_through_noisy_log() -> None:
    noise = "\n".join(f"DEBUG fixture line {i}: ok setup complete" for i in range(120))
    long_log = (
        "FAILED tests/test_math.py::test_ratio\n"
        "E   AssertionError: expected 42 got 0\n"
        f"{noise}\n"
        "ZeroDivisionError: division by zero\n"
    )
    res = SelfHealingEngine().analyze_and_heal(
        long_log,
        "Must guard zero denominator and return 42",
    )
    assert "AssertionError: expected 42 got 0" in res.reflexion_prompt
    assert "Must guard zero denominator" in res.reflexion_prompt

    patched = SelfHealingEngine().auto_patch_code("def run(x):\n    return shlex.quote(x)\n")
    assert "import shlex" in patched


def test_parallel_solver_rtv_tournament_prefers_cwe_clean_candidate() -> None:
    unsafe_cand = "```python\ndef parse_val(s: str) -> object:\n    return eval(s)\n```"
    clean_cand = (
        "```python\nimport ast\n\n"
        "def parse_val(s: str) -> object:\n"
        '    """Parse literal safely."""\n'
        "    return ast.literal_eval(s)\n```"
    )
    fi = MagicMock()
    fi.run_batch.return_value = [
        InferenceResult(success=True, content=unsafe_cand, tag="cand0"),
        InferenceResult(success=True, content=clean_cand, tag="cand1"),
    ]
    solver = ParallelSolver(inference=fi, candidates=2)
    res = solver.solve(
        "parse literal safely",
        verifier=lambda _code: (True, ""),
        tournament_rank=True,
    )
    assert res.success is True
    assert res.verified is True
    assert res.chosen_index == 1
    assert "ast.literal_eval" in res.code


def test_codemender_deep_scan_and_auto_remediation(tmp_path: Path) -> None:
    (tmp_path / "vuln.py").write_text(
        "def parse_payload(user_text: str) -> object:\n    return eval(user_text)\n",
        encoding="utf-8",
    )
    poc = (
        "import vuln\n"
        "try:\n"
        "    vuln.parse_payload(\"__import__('sys').exit(1)\")\n"
        "    raise SystemExit(1)\n"
        "except ValueError:\n"
        "    assert vuln.parse_payload('[1, 2]') == [1, 2]\n"
    )

    src = (tmp_path / "vuln.py").read_text(encoding="utf-8")
    deep = deep_scan_python_cwes(src)
    assert any(f.cwe_id == "CWE-94" for f in deep)

    hardened_src, notes = suggest_safe_remediation(src)
    assert notes
    assert scan_python_cwes(hardened_src) == []

    receipt = LocalCodeMender(workspace_root=tmp_path).mend_and_prove(
        target_relpath="vuln.py",
        patched_source=hardened_src,
        poc_script=poc,
        apply_to_workspace=True,
    )
    assert receipt.success is True
    assert receipt.applied is True
    assert receipt.before_cwe_count >= 1
    assert receipt.after_cwe_count == 0


def test_unified_agent_routes_new_frontiers_and_codemender_deep(tmp_path: Path) -> None:
    session = SalehaUnifiedSession(workspace_root=tmp_path)
    r_id = session.route_and_execute("verify identity invariants across timescale")
    assert r_id.ok is True
    assert r_id.engine == "enri_identity_timescale"

    r_mccl = session.route_and_execute("run mccl sleep replay")
    assert r_mccl.ok is True
    assert r_mccl.engine == "mccl_sleep_replay"

    sample = tmp_path / "sample.py"
    sample.write_text("import yaml\nx = yaml.load('{}')\n", encoding="utf-8")
    runner = CliRunner()
    res = runner.invoke(
        cli,
        ["frontier", "codemender", str(sample), "--deep", "--suggest-fix", "--json"],
    )
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["deep_scan"] is True
    assert data["cwe_count"] >= 1
    assert "yaml.safe_load" in data["suggested_source"]
