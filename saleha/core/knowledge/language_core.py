"""Per-language core knowledge that reaches the model's prompt.

The point is not a tutorial. Every field here answers a question an engineer
asks *before* touching unfamiliar code:

* what does the type system actually check, and what does it only annotate?
* who owns memory, and what breaks when you get it wrong?
* how does concurrency work, and where does it silently serialise?
* which idioms does the ecosystem consider correct?
* which mistakes pass the tests and fail in production?

Stored as data (`data/languages.json`) rather than prose in a prompt, so it can
be validated, dated, surfaced by a CLI, and exported as fine-tuning pairs. The
`release` block is only present where an official release page was actually
fetched at `checked`; a missing block means "not verified", and nothing in this
module will invent a version for it.
"""

from __future__ import annotations

import json
import os
import re
from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Deque, Dict, Iterable, List, Optional, Tuple

DATA_PATH = Path(__file__).resolve().parent / "data" / "languages.json"

REQUIRED_FIELDS = (
    "id", "display", "extensions", "paradigm", "typing", "memory",
    "concurrency", "errors", "package_manager", "test_runner", "formatter",
    "idioms", "pitfalls",
)


class KnowledgeError(RuntimeError):
    """The language data is missing, malformed, or internally inconsistent."""


@dataclass(frozen=True)
class Release:
    version: str
    released: str
    source: str


@dataclass(frozen=True)
class LanguageCore:
    id: str
    display: str
    extensions: Tuple[str, ...]
    paradigm: str
    typing: str
    memory: str
    concurrency: str
    errors: str
    package_manager: str
    test_runner: str
    formatter: str
    idioms: Tuple[str, ...]
    pitfalls: Tuple[str, ...]
    comment: str = ""
    build: str = ""
    release: Optional[Release] = None
    recent_changes: Tuple[str, ...] = field(default_factory=tuple)

    def brief(self) -> str:
        """Compact prompt block. Short on purpose: prompt budget is real."""
        lines = [
            f"### {self.display} ({', '.join(self.extensions)})",
            f"- paradigm: {self.paradigm}",
            f"- typing: {self.typing}",
            f"- memory: {self.memory}",
            f"- concurrency: {self.concurrency}",
            f"- errors: {self.errors}",
            f"- toolchain: {self.package_manager}; test {self.test_runner}; format {self.formatter}",
        ]
        if self.idioms:
            lines.append("- idioms: " + "; ".join(self.idioms))
        if self.pitfalls:
            lines.append("- known traps: " + "; ".join(self.pitfalls))
        if self.release is not None:
            lines.append(
                f"- current release {self.release.version} "
                f"({self.release.released}) per {self.release.source}")
        if self.recent_changes:
            lines.append("- recent changes: " + "; ".join(self.recent_changes))
        return "\n".join(lines)


def _make_language(raw: Dict[str, Any], index: int) -> LanguageCore:
    missing = [key for key in REQUIRED_FIELDS if key not in raw]
    if missing:
        raise KnowledgeError(
            f"language #{index} ({raw.get('id', '?')}) is missing {', '.join(missing)}")
    release_raw = raw.get("release")
    release: Optional[Release] = None
    if isinstance(release_raw, dict):
        for key in ("version", "released", "source"):
            if not release_raw.get(key):
                raise KnowledgeError(
                    f"{raw['id']}: release block without '{key}' -- an unsourced "
                    f"version must be removed rather than guessed")
        release = Release(
            version=str(release_raw["version"]),
            released=str(release_raw["released"]),
            source=str(release_raw["source"]),
        )
    return LanguageCore(
        id=str(raw["id"]).lower(),
        display=str(raw["display"]),
        extensions=tuple(str(ext).lower() for ext in raw["extensions"]),
        paradigm=str(raw["paradigm"]),
        typing=str(raw["typing"]),
        memory=str(raw["memory"]),
        concurrency=str(raw["concurrency"]),
        errors=str(raw["errors"]),
        package_manager=str(raw["package_manager"]),
        test_runner=str(raw["test_runner"]),
        formatter=str(raw["formatter"]),
        idioms=tuple(str(x) for x in raw["idioms"]),
        pitfalls=tuple(str(x) for x in raw["pitfalls"]),
        comment=str(raw.get("comment", "")),
        build=str(raw.get("build", "")),
        release=release,
        recent_changes=tuple(str(x) for x in raw.get("recent_changes", ())),
    )


def _read_data(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise KnowledgeError(f"language data not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise KnowledgeError(f"language data is unreadable: {exc}") from exc
    if not isinstance(payload, dict) or "languages" not in payload:
        raise KnowledgeError("language data has no 'languages' list")
    return payload


@lru_cache(maxsize=4)
def _load_cached(path_str: str) -> Tuple[Dict[str, LanguageCore], str]:
    payload = _read_data(Path(path_str))
    languages: Dict[str, LanguageCore] = {}
    seen_ext: Dict[str, str] = {}
    for index, raw in enumerate(payload["languages"]):
        if not isinstance(raw, dict):
            raise KnowledgeError(f"language #{index} is not an object")
        language = _make_language(raw, index)
        if language.id in languages:
            raise KnowledgeError(f"duplicate language id: {language.id}")
        for ext in language.extensions:
            owner = seen_ext.get(ext)
            if owner is not None and owner != language.id:
                raise KnowledgeError(
                    f"extension {ext} claimed by both {owner} and {language.id}")
            seen_ext[ext] = language.id
        languages[language.id] = language
    return languages, str(payload.get("checked", ""))


def load_languages(path: Optional[Path] = None) -> Dict[str, LanguageCore]:
    """Every known language, keyed by id. Raises KnowledgeError when malformed."""
    languages, _checked = _load_cached(str(path or DATA_PATH))
    return dict(languages)


def checked_on(path: Optional[Path] = None) -> str:
    """The `checked` date of the data file ('' when absent)."""
    _languages, checked = _load_cached(str(path or DATA_PATH))
    return checked


def get_language(key: str, path: Optional[Path] = None) -> Optional[LanguageCore]:
    """Look a language up by id, display name, or file extension."""
    if not key:
        return None
    needle = key.strip().lower()
    if not needle.startswith(".") and "/" in needle:
        needle = os.path.splitext(needle)[1].lower()
    languages = load_languages(path)
    if needle in languages:
        return languages[needle]
    for language in languages.values():
        if needle == language.display.lower():
            return language
        if needle in language.extensions:
            return language
    if not needle.startswith("."):
        dotted = "." + needle
        for language in languages.values():
            if dotted in language.extensions:
                return language
    return None


def language_for_path(file_path: str, path: Optional[Path] = None) -> Optional[LanguageCore]:
    """The language that owns this file extension, or None."""
    ext = os.path.splitext(file_path or "")[1].lower()
    if not ext:
        return None
    return get_language(ext, path)


def detect_repo_languages(root_dir: str, max_files: int = 600,
                          path: Optional[Path] = None) -> List[str]:
    """Languages actually present in a repo, most files first.

    Breadth-first, not depth-first. Measured on this repo with `os.walk`:
    the walk descended into a 30k-file virtualenv (`.venv_laya`) and a 62k
    file `apps/` tree before it ever reached `rust/`, so a genuinely polyglot
    repository was reported as "Python" alone. Breadth-first order means every
    top-level directory contributes before any one subtree can consume the
    budget, which is what "which languages does this repo use" needs.

    `max_files` bounds *matched source files*; a separate, larger budget on
    visited files keeps the walk bounded without hiding a whole language.
    Hidden directories are skipped: they are VCS, caches and virtualenvs.
    """
    counts: Dict[str, int] = {}
    visited = 0
    matched = 0
    max_visited = max(5000, max_files * 20)
    skip_dirs = {"node_modules", "venv", "__pycache__", "target", "dist",
                 "build", "vendor", "site-packages", "bower_components"}
    queue: Deque[str] = deque([root_dir or "."])
    while queue and matched < max_files:
        current = queue.popleft()
        try:
            with os.scandir(current) as scandir_entries:
                entries = sorted(scandir_entries, key=lambda item: item.name)
        except OSError:
            continue
        for entry in entries:
            try:
                is_dir = entry.is_dir(follow_symlinks=False)
            except OSError:
                continue
            if is_dir:
                if entry.name in skip_dirs or entry.name.startswith("."):
                    continue
                queue.append(entry.path)
                continue
            visited += 1
            if visited > max_visited:
                queue.clear()
                break
            language = language_for_path(entry.name, path)
            if language is None:
                continue
            counts[language.id] = counts.get(language.id, 0) + 1
            matched += 1
            if matched >= max_files:
                break
    return [lang_id for lang_id, _count in
            sorted(counts.items(), key=lambda item: (-item[1], item[0]))]


def _goal_language_hints(goal: str, path: Optional[Path] = None) -> List[str]:
    """Languages named in a goal: a file extension or a whole-word language name.

    Word boundaries are required, and absolute paths are stripped first.
    Substring matching looked harmless and was not: the goal "make the docs
    nicer" contains a 'c' and an 'r' and selected C and R; and a bare Windows
    path like C:\\Users\\x\\notes.txt starts with a token 'c' that named the C
    language in an unrelated task.
    """
    text = re.sub(r"[a-z]:\\[^\s\"']*", " ", (goal or "").lower())
    found: List[str] = []
    for language in load_languages(path).values():
        # A one-letter display name ("C", "R") is too ambiguous to match by
        # word; those languages are detected through their file extensions.
        names = [name for name in (language.id, language.display.lower()) if len(name) > 1]
        if any(re.search(rf"\b{re.escape(name)}\b", text) for name in names):
            found.append(language.id)
            continue
        if any(re.search(rf"[\w/\-]{re.escape(ext)}\b", text) for ext in language.extensions):
            found.append(language.id)
    return found


def brief_for_goal(root_dir: str, goal: str, max_languages: int = 2,
                   path: Optional[Path] = None) -> str:
    """Prompt section for the languages this task touches, '' when unknown.

    Goal evidence wins over repo census: a Go file named in the goal matters
    more than the 900 Python files the census would otherwise pick.
    """
    chosen: List[str] = []
    for lang_id in _goal_language_hints(goal, path):
        if lang_id not in chosen:
            chosen.append(lang_id)
    if len(chosen) < max_languages:
        for lang_id in detect_repo_languages(root_dir, path=path):
            if len(chosen) >= max_languages:
                break
            if lang_id not in chosen:
                chosen.append(lang_id)
    languages = load_languages(path)
    blocks = [languages[lang_id].brief() for lang_id in chosen if lang_id in languages]
    if not blocks:
        return ""
    return "## Language knowledge (verified core semantics)\n" + "\n\n".join(blocks) + "\n\n"


def stale_languages(days: int = 365, today: Optional[date] = None,
                    path: Optional[Path] = None) -> List[str]:
    """Language ids whose verified release is older than `days` (or unverified)."""
    today = today or date.today()
    stale: List[str] = []
    for language in load_languages(path).values():
        if language.release is None:
            stale.append(language.id)
            continue
        stamp = language.release.released
        try:
            parsed = datetime.strptime(stamp[:10], "%Y-%m-%d").date()
        except ValueError:
            # "2026-11" style stamps: compare on the month.
            try:
                parsed = datetime.strptime(stamp[:7], "%Y-%m").date()
            except ValueError:
                stale.append(language.id)
                continue
        if (today - parsed).days > days:
            stale.append(language.id)
    return sorted(stale)


def training_pairs(path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Chat-format rows for a later LoRA run: one Q/A pair per knowledge field.

    Deliberately generated from the same validated data the prompt uses, so a
    fine-tune cannot learn a version number that no source page states.
    """
    rows: List[Dict[str, Any]] = []
    for language in sorted(load_languages(path).values(), key=lambda lang: lang.id):
        facts: Iterable[Tuple[str, str]] = (
            ("What type system does", language.typing),
            ("How does memory management work in", language.memory),
            ("How does concurrency work in", language.concurrency),
            ("How are errors handled in", language.errors),
            ("What toolchain do idiomatic projects use in",
             f"{language.package_manager}; tests {language.test_runner}; "
             f"format {language.formatter}"),
            ("Which traps pass tests but fail in production in", "\n".join(language.pitfalls)),
        )
        for question, answer in facts:
            rows.append({
                "messages": [
                    {"role": "system",
                     "content": "You are a language expert. Answer from verified "
                                "language semantics only."},
                    {"role": "user", "content": f"{question} {language.display}?"},
                    {"role": "assistant", "content": answer},
                ],
            })
        if language.release is not None:
            rows.append({
                "messages": [
                    {"role": "system", "content": "Quote only sourced version facts."},
                    {"role": "user",
                     "content": f"What is the current {language.display} version?"},
                    {"role": "assistant",
                     "content": f"{language.release.version} (released "
                                f"{language.release.released}); source "
                                f"{language.release.source}"},
                ],
            })
    return rows
