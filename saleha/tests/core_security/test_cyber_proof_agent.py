"""Tests for the proof-carrying cyber defense agent (real sandbox runs)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.security.cyber_proof_agent import (
    ANTIBODY_FORMAT,
    BYPASSED,
    GENESIS_HASH,
    INCONCLUSIVE,
    NOT_REPRODUCED,
    PROVEN,
    PROVEN_WITH_RESIDUAL,
    RECEIPT_FORMAT,
    REGRESSION,
    WEAK_PROOF,
    ProofConfig,
    append_receipt,
    load_antibodies,
    prove_vulnerability,
    sweep_antibodies,
    verify_receipt_chain,
)

VULNERABLE = (
    "def greet(name: str) -> str:\n"
    "    return eval(\"'hello ' + \" + name)\n"
)
PATCHED = (
    "def greet(name: str) -> str:\n"
    "    if not isinstance(name, str) or not name.isidentifier():\n"
    "        raise ValueError(\"invalid name\")\n"
    "    return \"hello \" + name\n"
)
EXPLOIT = (
    "import target\n"
    "assert target.greet(\"'world'\") == \"hello world\"\n"
)


def _write(root: Path, name: str, text: str) -> Path:
    path = root / name
    path.write_text(text, encoding="utf-8")
    return path


def _scenario(root: Path) -> tuple[Path, Path, Path]:
    target = _write(root, "vuln.py", VULNERABLE)
    patched = _write(root, "fixed.py", PATCHED)
    exploit = _write(root, "exploit.py", EXPLOIT)
    return target, patched, exploit


def test_prove_clean_patch_antibody_and_receipt_chain(tmp_path: Path) -> None:
    target, patched, exploit = _scenario(tmp_path)
    sibling = _write(
        tmp_path, "sibling.py",
        "def greet2(name):\n    return eval(\"'hello ' + \" + name)\n",
    )
    _write(tmp_path, "clean.py", "def add(a, b):\n    return a + b\n")
    store = tmp_path / "store"

    result = prove_vulnerability(
        target, patched, [exploit],
        sweep_root=tmp_path,
        store_dir=store,
        config=ProofConfig(timeout_sec=8.0, mutation_budget=4),
    )
    assert result.verdict == PROVEN, result.reason
    assert result.proven is True
    assert result.exit_code == 0
    assert result.vuln_class == "code_injection"
    assert "SEC002" in result.target_rules
    assert result.baseline[0]["status"] == "succeeded"
    assert result.baseline[0]["exit_code"] == 0
    assert result.patched_runs[0]["status"] == "failed"
    assert result.patched_runs[0]["exit_code"] != 0
    assert result.revert_hunks and result.revert_hunks[0]["status"] == "reopened"
    assert result.mutants
    assert result.mutation_status == "CHECKED"
    assert result.residual_findings == []
    assert result.antibody is not None
    assert result.antibody["vuln_class"] == "code_injection"
    assert result.antibody["rule_ids"] == ["SEC002"]
    assert result.antibody_created is True
    assert result.antibody["signatures"]
    assert result.ledger_ok is True
    assert len(result.receipt_hash) == 64
    assert any(hit["file"] == str(sibling) for hit in result.sibling_hits)
    assert all(hit["file"] != str(sibling.with_name("clean.py"))
               for hit in result.sibling_hits)
    assert result.elapsed_s >= 0.0

    payload = result.to_dict()
    assert payload["proven"] is True
    assert payload["verdict"] == PROVEN
    assert payload["antibody"]["antibody_id"] == result.antibody["antibody_id"]

    antibodies = load_antibodies(store / "antibodies.jsonl")
    assert len(antibodies) == 1
    assert antibodies[0]["antibody_id"] == result.antibody["antibody_id"]
    chain = verify_receipt_chain(store / "receipts.jsonl")
    assert chain["ok"] is True
    assert chain["count"] == 1

    again = prove_vulnerability(
        target, patched, [exploit],
        sweep_root=tmp_path,
        store_dir=store,
        config=ProofConfig(timeout_sec=8.0, mutation_budget=4),
    )
    assert again.verdict == PROVEN
    assert again.antibody_created is False
    assert len(load_antibodies(store / "antibodies.jsonl")) == 1
    assert verify_receipt_chain(store / "receipts.jsonl")["count"] == 2


def test_multiple_exploits_aux_files_and_regression_command(tmp_path: Path) -> None:
    target = _write(tmp_path, "vuln.py", VULNERABLE)
    patched = _write(tmp_path, "fixed.py", PATCHED)
    exploit_one = _write(tmp_path, "exploit_one.py", EXPLOIT)
    exploit_two = _write(
        tmp_path, "exploit_two.py",
        "import target\n"
        "assert target.greet(\"__import__('builtins').str(6 * 7)\") == 'hello 42'\n",
    )
    check = _write(
        tmp_path, "check.py",
        "import target\nassert target.greet('world') == 'hello world'\n",
    )
    store = tmp_path / "store"
    result = prove_vulnerability(
        target, patched, [exploit_one, exploit_two],
        regression_command=[sys.executable, "check.py"],
        aux_files=[check],
        store_dir=store,
        config=ProofConfig(timeout_sec=8.0, mutation_budget=4),
    )
    assert result.verdict == PROVEN, result.reason
    assert len(result.baseline) == 2
    assert all(item["status"] == "succeeded" for item in result.baseline)
    assert len(result.patched_runs) == 2
    assert all(item["status"] == "failed" for item in result.patched_runs)
    assert result.regression is not None
    assert result.regression["status"] == "succeeded"
    assert result.regression["command"] == [sys.executable, "check.py"]


def test_bypass_and_not_reproduced_are_honest(tmp_path: Path) -> None:
    target, _patched, exploit = _scenario(tmp_path)
    store = tmp_path / "store"

    bypass = prove_vulnerability(
        target, target, [exploit],
        store_dir=store,
        config=ProofConfig(timeout_sec=8.0, mutation_budget=4),
    )
    assert bypass.verdict == BYPASSED
    assert bypass.proven is False
    assert bypass.exit_code == 1
    assert bypass.antibody is None
    assert bypass.ledger_ok is True

    wrong_exploit = _write(
        tmp_path, "wrong_exploit.py",
        "import target\nassert target.greet(\"'world'\") == 'not hello'\n",
    )
    not_reproduced = prove_vulnerability(
        target, _patched, [wrong_exploit],
        store_dir=store,
        config=ProofConfig(timeout_sec=8.0, mutation_budget=4),
    )
    assert not_reproduced.verdict == NOT_REPRODUCED
    assert not_reproduced.proven is False
    assert not_reproduced.exit_code == 1
    assert not_reproduced.baseline[0]["status"] == "failed"
    assert verify_receipt_chain(store / "receipts.jsonl")["count"] == 2


def test_exploit_timeout_is_inconclusive_not_proven(tmp_path: Path) -> None:
    target, patched, _exploit = _scenario(tmp_path)
    hanging = _write(
        tmp_path, "hanging_exploit.py",
        "import time\ntime.sleep(5)\nraise SystemExit(1)\n",
    )
    result = prove_vulnerability(
        target, patched, [hanging],
        store_dir=tmp_path / "store",
        config=ProofConfig(timeout_sec=0.3, memory_limit_mb=128, mutation_budget=2),
    )
    assert result.verdict == INCONCLUSIVE
    assert result.proven is False
    assert result.exit_code == 1
    assert result.baseline[0]["status"] == "error"
    assert result.baseline[0]["timed_out"] is True
    assert result.antibody is None


def test_regression_failure_blocks_proof(tmp_path: Path) -> None:
    target, patched, exploit = _scenario(tmp_path)
    result = prove_vulnerability(
        target, patched, [exploit],
        regression_command=[sys.executable, "-c", "raise SystemExit(3)"],
        store_dir=tmp_path / "store",
        config=ProofConfig(timeout_sec=8.0, mutation_budget=4),
    )
    assert result.verdict == REGRESSION
    assert result.proven is False
    assert result.regression is not None
    assert result.regression["status"] == "failed"
    assert result.antibody is None


def test_residual_static_finding_yields_proven_with_residual(tmp_path: Path) -> None:
    vulnerable = (
        "def greet(name: str) -> str:\n"
        "    return eval(\"'hello ' + \" + name)\n"
        "\n"
        "def other(value):\n"
        "    return eval(value)\n"
    )
    patched = (
        "def greet(name: str) -> str:\n"
        "    if not isinstance(name, str) or not name.isidentifier():\n"
        "        raise ValueError(\"invalid name\")\n"
        "    return \"hello \" + name\n"
        "\n"
        "def other(value):\n"
        "    return eval(value)\n"
    )
    target = _write(tmp_path, "vuln.py", vulnerable)
    fixed = _write(tmp_path, "fixed.py", patched)
    exploit = _write(tmp_path, "exploit.py", EXPLOIT)
    result = prove_vulnerability(
        target, fixed, [exploit],
        store_dir=tmp_path / "store",
        config=ProofConfig(timeout_sec=8.0, mutation_budget=4),
    )
    assert result.verdict == PROVEN_WITH_RESIDUAL
    assert result.proven is True
    assert result.exit_code == 0
    assert result.residual_findings
    assert all(item["rule_id"] == "SEC002" for item in result.residual_findings)
    assert result.antibody is not None
    assert result.antibody["residual_rules"] == ["SEC002"]


def test_weak_proof_when_no_single_hunk_reopens(tmp_path: Path) -> None:
    vulnerable = (
        "def greet(name: str) -> str:\n"
        "    mode = \"eval\"\n"
        "    # separator one\n"
        "    # separator two\n"
        "    # separator three\n"
        "    if mode == \"eval\":\n"
        "        return eval(\"'hello ' + \" + name)\n"
        "    return \"blocked\"\n"
    )
    patched = (
        "def greet(name: str) -> str:\n"
        "    mode = \"literal\"\n"
        "    # separator one\n"
        "    # separator two\n"
        "    # separator three\n"
        "    if mode == \"blocked\":\n"
        "        return eval(\"'hello ' + \" + name)\n"
        "    return \"blocked\"\n"
    )
    target = _write(tmp_path, "vuln.py", vulnerable)
    fixed = _write(tmp_path, "fixed.py", patched)
    exploit = _write(tmp_path, "exploit.py", EXPLOIT)
    result = prove_vulnerability(
        target, fixed, [exploit],
        store_dir=tmp_path / "store",
        config=ProofConfig(timeout_sec=8.0, mutation_budget=4),
    )
    assert result.verdict == WEAK_PROOF
    assert result.proven is False
    assert len(result.revert_hunks) >= 2
    assert all(item["status"] == "blocked" for item in result.revert_hunks)
    assert result.antibody is None


def test_invalid_python_and_config_errors(tmp_path: Path) -> None:
    target, patched, exploit = _scenario(tmp_path)
    bad = _write(tmp_path, "bad.py", "def broken(:\n")
    with pytest.raises(ValueError, match="not valid Python"):
        prove_vulnerability(bad, patched, [exploit], store_dir=tmp_path / "store")
    with pytest.raises(ValueError, match="not valid Python"):
        prove_vulnerability(target, bad, [exploit], store_dir=tmp_path / "store")
    with pytest.raises(ValueError, match="exploit"):
        prove_vulnerability(target, patched, [], store_dir=tmp_path / "store")
    with pytest.raises(ValueError, match="vuln_class"):
        prove_vulnerability(
            target, patched, [exploit], vuln_class="made_up",
            store_dir=tmp_path / "store",
        )
    not_python = _write(tmp_path, "notes.txt", "hello")
    with pytest.raises(ValueError, match="must be a .py file"):
        prove_vulnerability(not_python, patched, [exploit], store_dir=tmp_path / "store")
    with pytest.raises(ValueError, match="timeout_sec"):
        ProofConfig(timeout_sec=0)
    with pytest.raises(ValueError, match="memory_limit_mb"):
        ProofConfig(memory_limit_mb=8)
    with pytest.raises(ValueError, match="mutation_budget"):
        ProofConfig(mutation_budget=0)


def test_store_validation_receipt_tamper_and_honest_errors(tmp_path: Path) -> None:
    missing = tmp_path / "missing.jsonl"
    assert load_antibodies(missing) == []
    empty_chain = verify_receipt_chain(missing)
    assert empty_chain["ok"] is True
    assert empty_chain["count"] == 0
    assert empty_chain["last_hash"] == GENESIS_HASH

    bad_json = tmp_path / "bad_antibodies.jsonl"
    bad_json.write_text("{not json\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        load_antibodies(bad_json)

    wrong_format = tmp_path / "wrong_antibodies.jsonl"
    wrong_format.write_text(
        json.dumps({"format": "other", "antibody_id": "a", "vuln_class": "x",
                    "rule_ids": [], "signatures": []}) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="format must be"):
        load_antibodies(wrong_format)

    target, patched, exploit = _scenario(tmp_path)
    store = tmp_path / "store"
    prove_vulnerability(
        target, patched, [exploit],
        store_dir=store,
        config=ProofConfig(timeout_sec=8.0, mutation_budget=2),
    )
    receipt_path = store / "receipts.jsonl"
    original = receipt_path.read_text(encoding="utf-8")
    tampered = original.replace('"verdict":"PROVEN"', '"verdict":"BYPASSED"')
    assert tampered != original
    receipt_path.write_text(tampered, encoding="utf-8")
    verification = verify_receipt_chain(receipt_path)
    assert verification["ok"] is False
    assert "modified" in verification["message"]
    with pytest.raises(ValueError, match="corrupt"):
        append_receipt(receipt_path, {"verdict": "PROVEN"})


def test_sweep_matches_exact_and_class_and_skips_excluded(tmp_path: Path) -> None:
    exact = _write(tmp_path, "exact.py", "def f(x):\n    return eval(secret)\n")
    class_only = _write(tmp_path, "class.py", "def f(x):\n    return eval(other)\n")
    excluded = _write(tmp_path, "excluded.py", "def f(x):\n    return eval(secret)\n")
    _write(tmp_path, "clean.py", "def f(x):\n    return x + 1\n")
    antibody = {
        "format": ANTIBODY_FORMAT,
        "antibody_id": "ab1",
        "vuln_class": "code_injection",
        "rule_ids": ["SEC002"],
        "signatures": ["return eval(secret)"],
    }
    assert sweep_antibodies(tmp_path, []) == []
    hits = sweep_antibodies(tmp_path, [antibody], exclude=[excluded])
    by_file = {hit["file"]: hit for hit in hits}
    assert str(exact) in by_file and by_file[str(exact)]["match"] == "exact"
    assert str(class_only) in by_file and by_file[str(class_only)]["match"] == "class"
    assert str(excluded) not in by_file
    assert str(tmp_path / "clean.py") not in by_file
    with pytest.raises(ValueError, match="not a directory"):
        sweep_antibodies(tmp_path / "nope", [antibody])


def test_cli_cyber_prove_scan_antibodies_receipts(tmp_path: Path) -> None:
    target = _write(tmp_path, "vuln.py", VULNERABLE)
    patched = _write(tmp_path, "fixed.py", PATCHED)
    exploit = _write(tmp_path, "exploit.py", EXPLOIT)
    _write(
        tmp_path, "sibling.py",
        "def greet2(name):\n    return eval(\"'hello ' + \" + name)\n",
    )
    check = _write(
        tmp_path, "check.py",
        "import target\nassert target.greet('world') == 'hello world'\n",
    )
    store = tmp_path / "store"
    runner = CliRunner()

    proven = runner.invoke(cli, [
        "cyber", "prove",
        "--target", str(target),
        "--patched", str(patched),
        "--exploit", str(exploit),
        "--aux", str(check),
        "--test-cmd", "python check.py",
        "--sweep-root", str(tmp_path),
        "--store", str(store),
        "--timeout", "8",
        "--mutation-budget", "4",
        "--json",
    ])
    assert proven.exit_code == 0, proven.output
    payload = json.loads(proven.output)
    assert payload["verdict"] == PROVEN
    assert payload["proven"] is True
    assert payload["antibody"]["vuln_class"] == "code_injection"
    assert len(payload["receipt_hash"]) == 64
    assert any(hit["file"] == str(tmp_path / "sibling.py")
               for hit in payload["sibling_hits"])

    scan = runner.invoke(cli, [
        "cyber", "scan", "--workspace", str(tmp_path),
        "--store", str(store), "--json",
    ])
    assert scan.exit_code == 0, scan.output
    scan_payload = json.loads(scan.output)
    assert scan_payload["antibodies"] == 1
    assert any(hit["file"] == str(tmp_path / "sibling.py")
               for hit in scan_payload["hits"])

    antibodies = runner.invoke(cli, [
        "cyber", "antibodies", "--store", str(store), "--json",
    ])
    assert antibodies.exit_code == 0, antibodies.output
    assert json.loads(antibodies.output)["count"] == 1

    receipts = runner.invoke(cli, [
        "cyber", "receipts", "--store", str(store), "--json",
    ])
    assert receipts.exit_code == 0, receipts.output
    receipt_payload = json.loads(receipts.output)
    assert receipt_payload["ok"] is True
    assert receipt_payload["count"] == 1

    plain_scan = runner.invoke(cli, [
        "cyber", "scan", "--workspace", str(tmp_path), "--store", str(store),
    ])
    assert plain_scan.exit_code == 0, plain_scan.output
    assert "hits=" in plain_scan.output

    plain_antibodies = runner.invoke(cli, [
        "cyber", "antibodies", "--store", str(store),
    ])
    assert plain_antibodies.exit_code == 0, plain_antibodies.output
    assert "class=code_injection" in plain_antibodies.output

    plain_receipts = runner.invoke(cli, [
        "cyber", "receipts", "--store", str(store),
    ])
    assert plain_receipts.exit_code == 0, plain_receipts.output
    assert "ok=True" in plain_receipts.output


def test_cli_cyber_failure_exit_codes_and_bad_store(tmp_path: Path) -> None:
    target = _write(tmp_path, "vuln.py", VULNERABLE)
    exploit = _write(tmp_path, "exploit.py", EXPLOIT)
    store = tmp_path / "store"
    runner = CliRunner()

    bypass = runner.invoke(cli, [
        "cyber", "prove",
        "--target", str(target),
        "--patched", str(target),
        "--exploit", str(exploit),
        "--store", str(store),
        "--timeout", "8",
        "--json",
    ])
    assert bypass.exit_code == 1, bypass.output
    assert json.loads(bypass.output)["verdict"] == BYPASSED

    bad_class = runner.invoke(cli, [
        "cyber", "prove",
        "--target", str(target),
        "--patched", str(target),
        "--exploit", str(exploit),
        "--class", "not-a-class",
        "--json",
    ])
    assert bad_class.exit_code == 2

    missing = runner.invoke(cli, [
        "cyber", "prove",
        "--target", str(tmp_path / "missing.py"),
        "--patched", str(target),
        "--exploit", str(exploit),
    ])
    assert missing.exit_code == 2

    bad_python = _write(tmp_path, "broken.py", "def broken(:\n")
    invalid = runner.invoke(cli, [
        "cyber", "prove",
        "--target", str(bad_python),
        "--patched", str(target),
        "--exploit", str(exploit),
    ])
    assert invalid.exit_code == 2
    assert "not valid Python" in invalid.output

    bad_timeout = runner.invoke(cli, [
        "cyber", "prove",
        "--target", str(target),
        "--patched", str(target),
        "--exploit", str(exploit),
        "--timeout", "0",
    ])
    assert bad_timeout.exit_code == 2

    bad_store = tmp_path / "bad_store"
    bad_store.mkdir()
    (bad_store / "antibodies.jsonl").write_text("{bad\n", encoding="utf-8")
    scan = runner.invoke(cli, [
        "cyber", "scan", "--workspace", str(tmp_path),
        "--store", str(bad_store), "--json",
    ])
    assert scan.exit_code == 2

    tampered = tmp_path / "tampered"
    tampered.mkdir()
    receipts_file = tampered / "receipts.jsonl"
    record = append_receipt(receipts_file, {
        "format": RECEIPT_FORMAT, "verdict": PROVEN,
    })
    assert record["receipt_hash"]
    receipts_file.write_text(
        receipts_file.read_text(encoding="utf-8").replace("PROVEN", "BYPASSED"),
        encoding="utf-8",
    )
    receipts = runner.invoke(cli, [
        "cyber", "receipts", "--store", str(tampered), "--json",
    ])
    assert receipts.exit_code == 1
    assert json.loads(receipts.output)["ok"] is False
