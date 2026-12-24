"""CLI wiring for `saleha agent --shell`."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from click.testing import CliRunner

from saleha.cli.commands import cli


def _run(root: Path, *extra: str) -> object:
    return CliRunner().invoke(
        cli,
        ["agent", "list the files", "--dir", str(root), "--json", *extra],
    )


def test_agent_shell_flag_reaches_loop_and_defaults_off(tmp_path: Path) -> None:
    with patch("saleha.cli.commands.core_agentic._cmds.AgentLoop") as loop:
        loop.return_value.run.return_value = MagicMock(
            success=True, verification="", final_message="ok", error="", steps=[])
        with_shell = _run(tmp_path, "--shell")
    assert with_shell.exit_code == 0, with_shell.output
    assert loop.call_args.kwargs["enable_shell"] is True

    with patch("saleha.cli.commands.core_agentic._cmds.AgentLoop") as loop:
        loop.return_value.run.return_value = MagicMock(
            success=True, verification="", final_message="ok", error="", steps=[])
        without_shell = _run(tmp_path)
    assert without_shell.exit_code == 0, without_shell.output
    assert loop.call_args.kwargs["enable_shell"] is False
