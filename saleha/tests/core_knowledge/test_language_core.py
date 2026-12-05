"""Language knowledge: validated data, real lookups, and no invented versions.

The data file is the ground truth the prompt and the training export both read.
These tests check that it stays complete, unambiguous (one owner per file
extension), and honest (no version without a source).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from saleha.core.knowledge import (
    DATA_PATH,
    KnowledgeError,
    brief_for_goal,
    checked_on,
    detect_repo_languages,
    get_language,
    language_for_path,
    load_languages,
    stale_languages,
    training_pairs,
)

CORE_LANGUAGES = ("python", "javascript", "typescript", "go", "rust", "java", "sql",
                  "bash", "powershell", "lua", "haskell", "ocaml", "perl")


def test_core_languages_are_all_present() -> None:
    languages = load_languages()
    missing = [lang for lang in CORE_LANGUAGES if lang not in languages]
    assert not missing, f"missing core languages: {missing}"


def test_every_language_states_its_core_semantics() -> None:
    for language in load_languages().values():
        assert len(language.pitfalls) >= 3, f"{language.id}: too few pitfalls"
        assert len(language.idioms) >= 3, f"{language.id}: too few idioms"
        for field_name in ("paradigm", "typing", "memory", "concurrency",
                           "errors", "package_manager", "test_runner", "formatter"):
            assert getattr(language, field_name).strip(), f"{language.id}.{field_name} is empty"


def test_a_version_fact_always_carries_a_source() -> None:
    for language in load_languages().values():
        if language.release is None:
            continue
        assert language.release.source.startswith("https://"), language.id
        assert language.release.version.strip(), language.id


def test_data_checked_date_is_a_real_date() -> None:
    stamp = checked_on()
    assert stamp, "data file has no 'checked' date"
    date.fromisoformat(stamp)


def test_lookup_by_id_display_name_and_extension() -> None:
    assert get_language("go") is not None
    assert get_language(".go") is not None
    assert get_language("Go") is not None
    assert language_for_path("src/server.go").id == "go"
    assert language_for_path("src/server.go").id == get_language("go").id


def test_unknown_language_is_not_guessed() -> None:
    assert get_language("cobol-88") is None
    assert get_language("") is None
    assert language_for_path("Makefile") is None


def test_brief_is_compact_enough_for_a_prompt() -> None:
    for language in load_languages().values():
        brief = language.brief()
        assert len(brief) < 2400, f"{language.id} brief is {len(brief)} chars"
        assert language.typing in brief


def test_every_extension_has_exactly_one_owner() -> None:
    owners: dict[str, str] = {}
    for language in load_languages().values():
        for ext in language.extensions:
            assert ext not in owners, f"{ext} claimed by {owners.get(ext)} and {language.id}"
            owners[ext] = language.id


def test_repo_detection_orders_by_file_count(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "util.py").write_text("y = 2\n", encoding="utf-8")
    (tmp_path / "main.go").write_text("package main\n", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "noise.js").write_text("var a = 1\n", encoding="utf-8")

    found = detect_repo_languages(str(tmp_path))
    assert found[0] == "python"
    assert "go" in found
    assert "javascript" not in found, "node_modules must not be counted"


def test_repo_detection_is_not_hidden_by_a_large_unrelated_tree(tmp_path: Path) -> None:
    """A language in a later directory must still be found.

    Measured bug: the walk used to stop after 600 files of *any* kind, so a
    repo with a big docs/ tree ahead of rust/ reported one language only.
    """
    noisy = tmp_path / "aaa_docs"
    noisy.mkdir()
    for index in range(700):
        (noisy / f"note{index}.txt").write_text("x\n", encoding="utf-8")
    (tmp_path / "zzz_rust").mkdir()
    (tmp_path / "zzz_rust" / "lib.rs").write_text("fn main() {}\n", encoding="utf-8")

    found = detect_repo_languages(str(tmp_path))
    assert "rust" in found, f"rust was hidden by the docs tree: {found}"


def test_goal_evidence_beats_repo_census(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text("x = 1\n", encoding="utf-8")
    section = brief_for_goal(str(tmp_path), "fix the nil map panic in server.go")
    assert "### Go" in section
    assert section.index("### Go") < section.index("### Python")


def test_goal_that_names_no_language_falls_back_to_the_census(tmp_path: Path) -> None:
    (tmp_path / "main.rb").write_text("puts 1\n", encoding="utf-8")
    section = brief_for_goal(str(tmp_path), "make the docs nicer")
    assert "### Ruby" in section
    assert "### C " not in section


def test_no_match_produces_no_prompt_section(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("nothing here\n", encoding="utf-8")
    assert brief_for_goal(str(tmp_path), "make the docs nicer") == ""


def test_unverified_languages_are_reported_stale() -> None:
    stale = stale_languages(days=365, today=date(2026, 11, 14))
    languages = load_languages()
    for language in languages.values():
        if language.release is None:
            assert language.id in stale, f"{language.id} has no release but is not stale"


def test_a_future_date_flags_verified_releases_too() -> None:
    stale = stale_languages(days=365, today=date(2099, 1, 1))
    assert set(load_languages()) == set(stale)


def test_training_rows_are_well_formed_and_sourced() -> None:
    rows = training_pairs()
    assert rows
    for row in rows:
        messages = row["messages"]
        assert [m["role"] for m in messages] == ["system", "user", "assistant"]
        assert all(m["content"].strip() for m in messages)
    version_rows = [r for r in rows if "current" in r["messages"][1]["content"]]
    assert version_rows, "no version QA rows were generated"
    for row in version_rows:
        assert "https://" in row["messages"][2]["content"]


def test_malformed_data_fails_loudly(tmp_path: Path) -> None:
    bad = tmp_path / "languages.json"
    bad.write_text(json.dumps({"schema": 1, "checked": "2026-11-14",
                               "languages": [{"id": "x", "display": "X"}]}),
                   encoding="utf-8")
    with pytest.raises(KnowledgeError):
        load_languages(bad)


def test_missing_data_file_fails_loudly(tmp_path: Path) -> None:
    with pytest.raises(KnowledgeError):
        load_languages(tmp_path / "does-not-exist.json")


def test_data_file_is_valid_json_at_the_documented_path() -> None:
    payload: Any = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    assert payload["schema"] == 1
