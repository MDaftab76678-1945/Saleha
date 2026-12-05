"""Tests for ENRIResearchRegistry covering all saleha/core/research engines."""

from __future__ import annotations

import json

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.enri import (
    RESEARCH_ENGINE_CATALOG,
    ENRICognitiveDispatcher,
    ENRIResearchRegistry,
)


def test_all_registered_research_engines_probe_cleanly() -> None:
    registry = ENRIResearchRegistry()
    results = registry.probe_all()
    assert len(results) == len(RESEARCH_ENGINE_CATALOG)
    assert len(results) >= 25
    failed = [(r.key, r.error) for r in results if not r.loaded]
    assert failed == [], f"Some research engines failed to load: {failed}"


def test_dispatcher_and_cli_expose_research_engines() -> None:
    dispatcher = ENRICognitiveDispatcher()
    outcome = dispatcher.dispatch("design quantum gate and verilog rtl hardware")
    matched = [r for r in outcome.recommendations if r.startswith("research_engines=")]
    assert matched
    assert "quantum_compiler" in matched[0]
    assert "silicon_rtl" in matched[0]

    runner = CliRunner()
    res = runner.invoke(cli, ["enri", "research", "--json"])
    assert res.exit_code == 0
    rows = json.loads(res.output)
    assert len(rows) == len(RESEARCH_ENGINE_CATALOG)
    assert all(row["loaded"] is True for row in rows)
