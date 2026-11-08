"""Unit tests for Autonomous Self-Building Web Application Engine."""

from __future__ import annotations

import ast
import json
from pathlib import Path

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.project.autonomous_app_engine import AutonomousAppEngine, GeneratedApp


def test_slugify_name(tmp_path: Path) -> None:
    engine = AutonomousAppEngine(workspace_root=str(tmp_path))
    slug = engine.slugify_name("Retro Synth Audio Player 2026!")
    assert slug == "retro_synth_audio_player_2026"
    assert engine.slugify_name("") == "interactive_app"


def test_synthesize_synth_app(tmp_path: Path) -> None:
    engine = AutonomousAppEngine(workspace_root=str(tmp_path))
    files = engine.synthesize_app_files("Create a retro synthesizer with piano keyboard", "my_synth")

    assert "index.html" in files
    assert "style.css" in files
    assert "app.js" in files
    assert "server.py" in files

    # Python server must be syntactically valid AST
    tree = ast.parse(files["server.py"])
    assert isinstance(tree, ast.Module)

    # HTML must reference local assets, not cloud CDNs
    assert "style.css" in files["index.html"]
    assert "app.js" in files["index.html"]
    assert "https://" not in files["index.html"]  # 100% offline


def test_synthesize_kanban_app(tmp_path: Path) -> None:
    engine = AutonomousAppEngine(workspace_root=str(tmp_path))
    files = engine.synthesize_app_files("Build an offline kanban task planner", "task_board")

    assert "index.html" in files
    assert "col-todo" in files["index.html"]
    assert "localStorage" in files["app.js"]

    # Verify python server syntax
    tree = ast.parse(files["server.py"])
    assert isinstance(tree, ast.Module)


def test_create_app_end_to_end(tmp_path: Path) -> None:
    engine = AutonomousAppEngine(workspace_root=str(tmp_path))
    app: GeneratedApp = engine.create_app(
        prompt="Build a live markdown notes editor",
        app_name="notes_app",
        auto_launch=False,  # Headless test run
    )

    assert app.name == "notes_app"
    assert app.verified is True
    assert app.verification_error == ""
    assert len(app.files_created) == 4

    app_dir = Path(app.directory)
    assert (app_dir / "index.html").is_file()
    assert (app_dir / "style.css").is_file()
    assert (app_dir / "app.js").is_file()
    assert (app_dir / "server.py").is_file()

    # List apps should find it
    app_list = engine.list_apps()
    assert len(app_list) == 1
    assert app_list[0]["name"] == "notes_app"


def test_cli_app_create_and_list(tmp_path: Path) -> None:
    runner = CliRunner()

    with runner.isolated_filesystem(temp_dir=tmp_path) as fs:
        # 1. Create app via CLI
        res_create = runner.invoke(
            cli,
            [
                "app",
                "create",
                "Offline Kanban board",
                "--name",
                "test_board",
                "--no-browser",
                "--json",
            ],
        )
        assert res_create.exit_code == 0, res_create.output
        out_create = json.loads(res_create.output)
        assert out_create["name"] == "test_board"
        assert out_create["verified"] is True

        # 2. List apps via CLI
        res_list = runner.invoke(cli, ["app", "list", "--json"])
        assert res_list.exit_code == 0, res_list.output
        out_list = json.loads(res_list.output)
        assert len(out_list) == 1
        assert out_list[0]["name"] == "test_board"

