"""Tests for SalehaUnifiedSession ("Main Dimag") auto-routing across all engines."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.cli.unified_agent import SalehaUnifiedSession


def test_unified_agent_routes_future_domains_without_commands() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        (ws / "sample.py").write_text(
            "def add(a: int, b: int) -> int:\n    return a + b\n",
            encoding="utf-8",
        )
        session = SalehaUnifiedSession(workspace_root=ws)

        health = session.probe_workspace()
        assert health["rust_available"] is True
        assert health["files_indexed"] >= 1

        # 1. Silicon RTL routing
        rtl = session.route_and_execute("Design an 8-bit counter circuit in Verilog RTL")
        assert rtl.ok is True
        assert rtl.engine == "silicon"

        # 2. Bioinformatics protein folding/analysis routing
        bio = session.route_and_execute("Analyze protein sequence MVLSPADKTNVKAAWG")
        assert bio.ok is True
        assert bio.engine == "omni_bio"
        assert "Protein len=" in bio.summary

        # 3. Orbital physics routing
        orb = session.route_and_execute("Compute Mars satellite orbit stability")
        assert orb.ok is True
        assert orb.engine == "omni_physics"

        # 4. ENRI cognitive consensus/research routing
        enri = session.route_and_execute("Research distributed octopus swarm consensus")
        assert enri.ok is True
        assert enri.engine == "enri_dispatcher"

        # 5. Slash ergonomics: /scan, /slice, path escape guard, /exit
        scan = session.route_and_execute("/scan")
        assert scan.ok is True
        assert scan.engine == "rust_scan"

        slc = session.route_and_execute("/slice sample.py add")
        assert slc.ok is True
        assert "def add" in slc.payload["code"]

        esc = session.route_and_execute("/slice ../secret.py")
        assert esc.ok is False

        ex = session.route_and_execute("/exit")
        assert ex.should_exit is True


def test_unified_agent_live_cli_routes_to_autopilot() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        (ws / "calc.py").write_text(
            "def calc(expr: str):\n    return eval(expr)\n",
            encoding="utf-8",
        )
        (ws / "test_calc.py").write_text(
            "from calc import calc\n\ndef test_ok():\n    assert calc('7') == 7\n",
            encoding="utf-8",
        )
        runner = CliRunner()
        res = runner.invoke(
            cli,
            [
                "live",
                "--workspace",
                str(ws),
                "--once",
                "Audit and fix security bugs in this repo",
                "--json",
            ],
        )
        assert res.exit_code == 0, res.output
        data = json.loads(res.output)
        assert data["ok"] is True
        assert data["engine"] == "autopilot"
        assert data["payload"]["cwes_before"] >= 1
        assert data["payload"]["cwes_after"] == 0
