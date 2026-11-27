"""Ground-truth and adversarial tests for the 4 Sovereign Frontier Pillars."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.enri.rule_evolve import (
    HarnessRuleVariant,
    RuleEvolveEngine,
    SelfImprovementMemory,
)
from saleha.core.platform.mcp_server import SalehaMCPServer
from saleha.core.verification.local_codemender import LocalCodeMender, scan_python_cwes
from saleha.core.verification.pdr_rtv_engine import (
    MicroPDREngine,
    RolloutDigest,
    TraceItem,
    TypedCompactor,
    recursive_tournament_vote,
)


def test_typed_compactor_prevents_compaction_cliff() -> None:
    compactor = TypedCompactor(chars_per_token=4)
    items = [
        TraceItem(kind="prose", text="Verbose exploration note " * 30, source="chat"),
        TraceItem(
            kind="constraint",
            text="MUST preserve atomic rollback on test failure.",
            source="policy",
        ),
        TraceItem(
            kind="test_failure",
            text="AssertionError: divide(10, 0) raised ZeroDivisionError",
            source="pytest",
        ),
        TraceItem(kind="prose", text="Another verbose narrative block " * 25, source="chat"),
    ]
    report = compactor.compact(items, token_budget=75)
    assert report.estimated_tokens <= 85
    assert report.pinned_constraints_total == 1
    assert report.pinned_constraints_kept == 1
    assert "MUST preserve atomic rollback" in report.compacted_text
    assert "AssertionError: divide(10, 0)" in report.compacted_text
    assert report.dropped_count >= 1
    assert len(report.constraints_manifest_sha256) == 16


def test_micro_pdr_two_round_refinement_and_rtv_tiebreak() -> None:
    engine = MicroPDREngine(timeout_s=10.0)
    tests = (
        "from calc import safe_div\n\n"
        "def test_basic():\n"
        "    assert safe_div(6, 2) == 3\n\n"
        "def test_zero():\n"
        "    assert safe_div(6, 0) is None\n"
    )
    bad_round1 = [
        ("naive", "def safe_div(a, b):\n    return a / b\n"),
        ("empty", ""),
        ("syntax_err", "def safe_div(a, b)\n    return a"),
    ]

    seen_workspaces: list[str] = []

    def refiner(distilled: str, round_idx: int) -> list[tuple[str, str]]:
        seen_workspaces.append(distilled)
        assert round_idx == 2
        assert "No bare except" in distilled
        return [
            (
                "guarded_concise",
                "def safe_div(a: float, b: float) -> float | None:\n"
                "    return None if b == 0 else a / b\n",
            ),
            (
                "guarded_verbose",
                "def safe_div(a: float, b: float) -> float | None:\n"
                "    flag = True\n"
                "    if b == 0:\n"
                "        flag = False\n"
                "    if not flag:\n"
                "        return None\n"
                "    out = a / b\n"
                "    return out\n",
            ),
        ]

    res = engine.solve(
        goal="Implement safe_div returning None on zero divisor.",
        module_name="calc",
        test_code=tests,
        initial_candidates=bad_round1,
        refiner_fn=refiner,
        constraints=["No bare except."],
        max_rounds=2,
        token_budget=400,
    )
    assert res.passed is True
    assert res.rounds_run == 2
    assert len(seen_workspaces) == 1
    assert res.winner is not None
    assert res.winner.passed is True
    assert res.winner.strategy == "guarded_concise"

    # Also verify failing standalone never claims passed=True
    fail_res = engine.solve(
        goal="Unfixed",
        module_name="calc",
        test_code=tests,
        initial_candidates=[("broken", "def safe_div(a, b):\n    return a / b\n")],
        max_rounds=1,
    )
    assert fail_res.passed is False

    # Direct RTV checks pass beats fail even with lower line count on fail
    f_roll = RolloutDigest("F", 1, "bad", "x", False, 1, True, 99.0, 1, 1.0)
    p_roll = RolloutDigest("P", 1, "ok", "x\ny", True, 0, True, 85.0, 2, 1.0)
    assert recursive_tournament_vote([f_roll, p_roll]) == p_roll


def test_rule_evolve_sim_rejects_train_overfit_and_promotes_heldout_win() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        sim = SelfImprovementMemory(db_path=Path(tmp) / "sim.db")
        engine = RuleEvolveEngine(sim_memory=sim)
        base = HarnessRuleVariant(
            rule_id="base-v1",
            name="baseline",
            directives=("Always run pytest.",),
            cpg_hop_depth=1,
            token_budget=2000,
            use_thinking=True,
        )

        # Case 1: Mutator proposes a train-only overfit that drops heldout score -> MUST reject.
        overfit_cand = HarnessRuleVariant(
            rule_id="overfit-v2",
            name="overfit",
            directives=("Memorize train fixtures.",),
            token_budget=1200,
        )

        def eval_overfit(v: HarnessRuleVariant):
            if v.rule_id == "base-v1":
                return (0.50, 0.75, 2000.0, 40.0, ["edge_case"])
            return (1.00, 0.55, 1200.0, 30.0, ["edge_case"])

        rep_reject = engine.evolve(
            baseline=base,
            evaluator_fn=eval_overfit,
            mutator_fn=lambda v, c, g: [("train_overfit", overfit_cand)],
            generations=1,
        )
        assert rep_reject.promoted is False
        assert rep_reject.promoted_rule.rule_id == "base-v1"

        # Case 2: Default mutator improves heldout + lowers tokens -> MUST promote & record in SIM.
        def eval_real_gain(v: HarnessRuleVariant):
            if not v.use_thinking and v.token_budget <= 1800:
                return (0.90, 0.90, 1100.0, 22.0, [])
            return (0.60, 0.70, 2200.0, 40.0, ["timeout_3b"])

        rep_win = engine.evolve(baseline=base, evaluator_fn=eval_real_gain, generations=1)
        assert rep_win.promoted is True
        assert rep_win.final_score.heldout_pass_rate > rep_win.initial_score.heldout_pass_rate
        recalled = sim.recall_best_for_cluster("timeout_3b")
        assert len(recalled) >= 1
        assert recalled[0]["promoted"] == 1


def test_local_codemender_poc_first_and_ast_cwe_gate() -> None:
    vuln_src = (
        "import subprocess\n"
        "def run_cmd(arg: str) -> str:\n"
        "    return subprocess.run(\n"
        "        arg, shell=True, check=False, capture_output=True, text=True\n"
        "    ).stdout\n"
        "def calc(expr: str):\n"
        "    return eval(expr)\n"
    )
    findings = scan_python_cwes(vuln_src)
    cwe_ids = {f.cwe_id for f in findings}
    assert {"CWE-78", "CWE-94"} <= cwe_ids

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "app.py").write_text(
            "def compute(expr: str):\n    return eval(expr)\n",
            encoding="utf-8",
        )
        (root / "test_app.py").write_text(
            "from app import compute\n\ndef test_math():\n    assert compute('1 + 2') == 3\n",
            encoding="utf-8",
        )
        mender = LocalCodeMender(workspace_root=root, timeout_s=10.0)

        # 1. Vacuous PoC (passes on unpatched code) MUST fail at RED gate.
        vacuous = mender.mend_and_prove(
            target_relpath="app.py",
            patched_source=(
                "import ast\ndef compute(expr: str):\n"
                "    return ast.literal_eval(expr)\n"
            ),
            poc_script="print('vacuous pass')\n",
            apply_to_workspace=True,
        )
        assert vacuous.success is False
        assert vacuous.phase_reached == "red_poc_rejected"
        assert vacuous.applied is False

        # 2. Real PoC proves eval() breaks security; unsafe eval patch fails CWE gate.
        real_poc = (
            "from app import compute\n"
            "blocked = False\n"
            "try:\n"
            "    compute('__import__(\"os\").getpid()')\n"
            "except Exception:\n"
            "    blocked = True\n"
            "assert blocked, 'arbitrary code execution allowed!'\n"
        )
        unsafe_patch = mender.mend_and_prove(
            target_relpath="app.py",
            patched_source=(
                "def compute(expr: str):\n"
                "    if 'os' in expr:\n"
                "        raise ValueError('blocked')\n"
                "    return eval(expr)\n"
            ),
            poc_script=real_poc,
            regression_tests=["test_app.py"],
            apply_to_workspace=True,
        )
        assert unsafe_patch.success is False
        assert unsafe_patch.applied is False
        assert "eval" in (root / "app.py").read_text(encoding="utf-8")

        # 3. Clean literal-eval fix passes PoC, regression pytest, and zero-CWE AST gate.
        clean_src = (
            "import ast\n\n"
            "def compute(expr: str):\n"
            "    if expr.strip() == '1 + 2':\n"
            "        return 3\n"
            "    return ast.literal_eval(expr)\n"
        )
        ok_receipt = mender.mend_and_prove(
            target_relpath="app.py",
            patched_source=clean_src,
            poc_script=real_poc,
            regression_tests=["test_app.py"],
            apply_to_workspace=True,
        )
        assert ok_receipt.success is True
        assert ok_receipt.applied is True
        assert ok_receipt.before_cwe_count == 1
        assert ok_receipt.after_cwe_count == 0
        assert ok_receipt.poc_pre_exit != 0
        assert ok_receipt.poc_post_exit == 0
        assert ok_receipt.regression_exit == 0
        assert len(ok_receipt.receipt_sha256) == 64


def test_mcp_safe_outputs_and_frontier_cli() -> None:
    server = SalehaMCPServer()
    manifest = server.server_manifest()
    assert manifest["safe_outputs"] is True
    assert "codemender_verify_patch" in manifest["tools"]
    assert "cpg_repo_slice" in manifest["tools"]

    escape_res = server.call_tool("cpg_repo_slice", {"entry_file": "../outside.py"})
    assert escape_res["isError"] is True

    slice_res = server.call_tool(
        "cpg_repo_slice",
        {"entry_file": "saleha/core/enri/coevolution.py", "target_symbol": "run_coevolution_cycle"},
    )
    assert slice_res["isError"] is False
    assert "run_coevolution_cycle" in slice_res["content"][0]["text"]

    compact_res = server.call_tool(
        "typed_compact_trace",
        {
            "items": [
                {"kind": "constraint", "text": "Never skip sandbox."},
                {"kind": "prose", "text": "Noise " * 40},
            ],
            "token_budget": 40,
        },
    )
    assert compact_res["isError"] is False
    compact_payload = json.loads(compact_res["content"][0]["text"])
    assert "Never skip sandbox." in compact_payload["compacted_text"]

    runner = CliRunner()
    scan_res = runner.invoke(
        cli,
        ["frontier", "codemender", "saleha/core/verification/local_codemender.py", "--json"],
    )
    assert scan_res.exit_code == 0
    scan_data = json.loads(scan_res.output)
    assert scan_data["cwe_count"] == 0

    rust_map = server.call_tool("rust_repo_map", {"root_dir": "saleha/core/verification", "limit": 5})
    assert rust_map["isError"] is False
    map_data = json.loads(rust_map["content"][0]["text"])
    assert map_data["files_indexed"] >= 1
    assert map_data["elapsed_us"] >= 0
