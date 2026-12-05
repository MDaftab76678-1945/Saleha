"""End-to-end zero-handholding autonomous multi-file mission test for SalehaAutopilot."""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.loop.autopilot import SalehaAutopilot


def _load_mod(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _create_broken_vulnerable_repo(root: Path) -> None:
    """Create a realistic 3-file broken & exploitable Python project."""
    (root / "auth_db.py").write_text(
        'API_KEY = "sk-live-hardcoded-123456"\n\n'
        "def find_user(conn, username: str):\n"
        '    cur = conn.execute(f"SELECT name, role FROM users WHERE name = \'{username}\'")\n'
        "    return cur.fetchall()\n",
        encoding="utf-8",
    )
    (root / "expr_eval.py").write_text(
        "def eval_safe_value(raw: str):\n"
        "    return eval(raw)\n\n"
        "def is_adult(age: int) -> bool:\n"
        "    return age > 18\n",
        encoding="utf-8",
    )
    (root / "billing.py").write_text(
        "def average_share(total: float, count: int) -> float:\n"
        "    return total / count\n",
        encoding="utf-8",
    )
    # Note: test_app.py ONLY tests normal functionality (misses CWE-89, CWE-94, CWE-798!).
    (root / "test_app.py").write_text(
        "import sqlite3\n"
        "from auth_db import find_user\n"
        "from billing import average_share\n"
        "from expr_eval import eval_safe_value, is_adult\n\n"
        "def test_auth_normal():\n"
        "    conn = sqlite3.connect(':memory:')\n"
        "    conn.execute('CREATE TABLE users (name TEXT, role TEXT)')\n"
        "    conn.execute(\"INSERT INTO users VALUES ('alice', 'user')\")\n"
        "    assert find_user(conn, 'alice') == [('alice', 'user')]\n\n"
        "def test_age_boundary():\n"
        "    assert is_adult(18) is True\n"
        "    assert is_adult(17) is False\n\n"
        "def test_eval_literal():\n"
        "    assert eval_safe_value('[1, 2, 3]') == [1, 2, 3]\n\n"
        "def test_average_zero_count():\n"
        "    assert average_share(100.0, 4) == 25.0\n"
        "    assert average_share(100.0, 0) == 0.0\n",
        encoding="utf-8",
    )


def test_autopilot_solves_multifile_bugs_and_security_exploits_with_zero_hints() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "broken_service"
        ws.mkdir()
        _create_broken_vulnerable_repo(ws)

        autopilot = SalehaAutopilot(
            workspace_root=ws,
            sim_db_path=Path(tmp) / "sim.db",
        )
        receipt = autopilot.run_mission(
            goal="Audit security flaws, prove exploits, and fix all failing tests.",
            apply_to_workspace=True,
        )

        assert receipt.success is True, receipt.summary
        assert receipt.rust_used is True
        assert receipt.rust_scan_us >= 0
        assert len(receipt.rust_anchor_hash) >= 16
        assert receipt.tests_before_exit != 0
        assert receipt.tests_after_exit == 0
        assert receipt.cwes_before >= 3
        assert receipt.cwes_after == 0
        assert receipt.pocs_synthesized >= 3
        assert receipt.pocs_pre_failed >= 2
        assert receipt.pocs_post_passed == receipt.pocs_pre_failed
        assert len(receipt.receipt_sha256) == 64

        patched_files = {p.file_relpath for p in receipt.patches_applied}
        assert {"auth_db.py", "expr_eval.py", "billing.py"} <= patched_files

        # Physically verify SQL injection & eval RCE are blocked on disk now!
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE users (name TEXT, role TEXT)")
        conn.execute("INSERT INTO users VALUES ('alice', 'user'), ('admin', 'root')")
        auth_mod = _load_mod(ws / "auth_db.py", "patched_auth_db")
        assert auth_mod.find_user(conn, "alice' OR '1'='1") == []
        assert auth_mod.API_KEY == ""

        eval_mod = _load_mod(ws / "expr_eval.py", "patched_expr_eval")
        try:
            eval_mod.eval_safe_value("__import__('os').getpid()")
            raise AssertionError("eval RCE should have failed")
        except (ValueError, SyntaxError):
            pass


def test_autopilot_leaves_unfixable_workspace_untouched_and_cli_runs() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "impossible_repo"
        ws.mkdir()
        (ws / "vuln.py").write_text("def f(x):\n    return eval(x)\n", encoding="utf-8")
        (ws / "test_vuln.py").write_text("def test_fail():\n    assert 1 == 2\n", encoding="utf-8")

        runner = CliRunner()
        res = runner.invoke(
            cli,
            ["autopilot", str(ws), "--dry-run", "--json"],
        )
        assert res.exit_code != 0
        data = json.loads(res.output)
        assert data["success"] is False
        # Failed mission MUST NOT write partial changes to disk!
        assert "eval(x)" in (ws / "vuln.py").read_text(encoding="utf-8")
