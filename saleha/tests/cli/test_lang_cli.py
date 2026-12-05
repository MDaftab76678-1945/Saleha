"""`saleha lang`: prints only what the data file actually contains."""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.knowledge import training_pairs


def test_lang_list_marks_unverified_languages() -> None:
    invoked = CliRunner().invoke(cli, ["lang", "list"])
    assert invoked.exit_code == 0, invoked.output
    assert "Python" in invoked.output
    assert "not verified" in invoked.output


def test_lang_list_json_has_no_invented_version() -> None:
    invoked = CliRunner().invoke(cli, ["lang", "list", "--json"])
    assert invoked.exit_code == 0, invoked.output
    rows = json.loads(invoked.output)
    unverified = [row for row in rows if row["version"] is None]
    assert unverified, "every row claims a version -- the data must have some unverified"
    for row in rows:
        if row["version"] is None:
            assert row["source"] is None


def test_lang_show_prints_core_semantics() -> None:
    invoked = CliRunner().invoke(cli, ["lang", "show", "go"])
    assert invoked.exit_code == 0, invoked.output
    assert "nil interface" in invoked.output
    assert "goroutines" in invoked.output


def test_lang_show_rejects_an_unknown_language() -> None:
    invoked = CliRunner().invoke(cli, ["lang", "show", "cobol-88"])
    assert invoked.exit_code != 0
    assert "unknown language" in invoked.output


def test_lang_brief_matches_a_file_path(tmp_path: Path) -> None:
    source = tmp_path / "server.go"
    source.write_text("package main\n", encoding="utf-8")
    invoked = CliRunner().invoke(cli, ["lang", "brief", str(source)])
    assert invoked.exit_code == 0, invoked.output
    assert "### Go" in invoked.output


def test_lang_brief_says_so_when_nothing_matches(tmp_path: Path) -> None:
    notes = tmp_path / "notes.txt"
    notes.write_text("plain text\n", encoding="utf-8")
    invoked = CliRunner().invoke(cli, ["lang", "brief", str(notes)])
    assert invoked.exit_code == 0
    assert "No language knowledge matched" in invoked.output


def test_lang_detect_lists_the_languages_present(tmp_path: Path) -> None:
    (tmp_path / "a.rs").write_text("fn main() {}\n", encoding="utf-8")
    (tmp_path / "b.rb").write_text("puts 1\n", encoding="utf-8")
    invoked = CliRunner().invoke(cli, ["lang", "detect", str(tmp_path)])
    assert invoked.exit_code == 0, invoked.output
    assert "Rust" in invoked.output
    assert "Ruby" in invoked.output


def test_lang_corpus_writes_one_json_line_per_row(tmp_path: Path) -> None:
    out = tmp_path / "corpus" / "languages.jsonl"
    invoked = CliRunner().invoke(cli, ["lang", "corpus", "--out", str(out)])
    assert invoked.exit_code == 0, invoked.output
    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(training_pairs())
    first = json.loads(lines[0])
    assert first["messages"][1]["role"] == "user"


def test_lang_stale_lists_languages_without_a_verified_version() -> None:
    invoked = CliRunner().invoke(cli, ["lang", "stale", "--days", "1"])
    assert invoked.exit_code == 0, invoked.output
    assert "Needs a fresh check" in invoked.output
