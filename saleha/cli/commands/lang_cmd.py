"""`saleha lang`: what Saleha actually knows about each programming language.

`show` prints the same block that reaches the model's prompt, `brief` prints it
for a real file or goal so the injected knowledge can be inspected, and
`stale` lists the languages whose verified version is out of date. A language
with no verified release prints "not verified" rather than a guessed number.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import click
from rich.table import Table

from saleha.cli.commands import cli, console


@cli.group(name="lang")
def lang_group() -> None:
    """Language expertise: core semantics per language, verified versions."""


@lang_group.command(name="list")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def lang_list(as_json: bool) -> None:
    """Every language with core semantics, and whether its version is verified."""
    from saleha.core.knowledge import checked_on, load_languages

    languages = load_languages()
    if as_json:
        payload = []
        for language in sorted(languages.values(), key=lambda item: item.id):
            payload.append({
                "id": language.id,
                "display": language.display,
                "extensions": list(language.extensions),
                "version": language.release.version if language.release else None,
                "released": language.release.released if language.release else None,
                "source": language.release.source if language.release else None,
                "pitfalls": len(language.pitfalls),
            })
        console.print_json(json.dumps(payload))
        return

    table = Table(title=f"Language knowledge (data checked {checked_on() or 'unknown'})")
    table.add_column("Language")
    table.add_column("Extensions")
    table.add_column("Verified version")
    table.add_column("Source")
    for language in sorted(languages.values(), key=lambda item: item.id):
        if language.release is None:
            table.add_row(language.display, ", ".join(language.extensions),
                          "not verified", "-")
        else:
            table.add_row(language.display, ", ".join(language.extensions),
                          f"{language.release.version} ({language.release.released})",
                          language.release.source)
    console.print(table)


@lang_group.command(name="show")
@click.argument("language")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def lang_show(language: str, as_json: bool) -> None:
    """Print the core briefing for LANGUAGE (name, id, or extension)."""
    from saleha.core.knowledge import get_language

    found = get_language(language)
    if found is None:
        raise click.ClickException(
            f"unknown language '{language}'. Run `saleha lang list` for the set "
            f"with verified core semantics.")
    if as_json:
        console.print_json(json.dumps({
            "id": found.id,
            "display": found.display,
            "extensions": list(found.extensions),
            "paradigm": found.paradigm,
            "typing": found.typing,
            "memory": found.memory,
            "concurrency": found.concurrency,
            "errors": found.errors,
            "package_manager": found.package_manager,
            "test_runner": found.test_runner,
            "formatter": found.formatter,
            "build": found.build,
            "idioms": list(found.idioms),
            "pitfalls": list(found.pitfalls),
            "release": None if found.release is None else {
                "version": found.release.version,
                "released": found.release.released,
                "source": found.release.source,
            },
            "recent_changes": list(found.recent_changes),
        }))
        return
    console.print(found.brief())


@lang_group.command(name="brief")
@click.argument("path", required=False, default=".")
@click.option("--goal", default="", help="The task text, so a language named in it wins.")
def lang_brief(path: str, goal: str) -> None:
    """The exact prompt section a task on PATH (or GOAL) would receive."""
    from saleha.core.knowledge import brief_for_goal, language_for_path

    target = Path(path or ".")
    # The goal hint is the file name only: a full Windows path starts with a
    # drive-letter token ('c') that must not be read as a language name.
    goal_text = goal or target.name
    root = str(target.parent) if target.suffix else str(target)
    section = brief_for_goal(root, goal_text)
    if not section:
        console.print("No language knowledge matched. Pass a file path or a goal "
                      "that names a language.")
        return
    single = language_for_path(path)
    header = f"matched file: {single.display}\n\n" if single is not None else ""
    console.print(header + section)


@lang_group.command(name="stale")
@click.option("--days", default=365, show_default=True,
              help="Flag a verified release older than this many days.")
def lang_stale(days: int) -> None:
    """Languages whose version is unverified or older than --days."""
    from saleha.core.knowledge import stale_languages

    stale = stale_languages(days=days)
    if not stale:
        console.print(f"Every language release was verified within {days} days.")
        return
    console.print("Needs a fresh check: " + ", ".join(stale))


@lang_group.command(name="corpus")
@click.option("--out", "out_path", required=True,
              help="Write JSONL chat rows for a later fine-tune to this file.")
def lang_corpus(out_path: str) -> None:
    """Export the knowledge as JSONL training rows (no model is trained here)."""
    from saleha.core.knowledge import training_pairs

    rows = training_pairs()
    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with open(destination, "w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    console.print(f"Wrote {len(rows)} rows to {destination}. "
                  f"Training is a separate, measured step -- no weights changed here.")


@lang_group.command(name="detect")
@click.argument("path", required=False, default=".")
def lang_detect(path: str) -> None:
    """Languages actually present in a repository, most files first."""
    from saleha.core.knowledge import detect_repo_languages, get_language

    found: Optional[list] = detect_repo_languages(path or ".")
    if not found:
        console.print("No known source files found under this path.")
        return
    for lang_id in found:
        language = get_language(lang_id)
        label = language.display if language is not None else lang_id
        console.print(f"- {label}")
