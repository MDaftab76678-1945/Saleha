"""Export Saleha skills as standard Agent Skills directories.

Agent Skills is an open standard now (agentskills.io, open-sourced by Anthropic
in December 2025, adopted by the Microsoft Agent Framework and others). The
format is a directory with a `SKILL.md` (YAML frontmatter + instructions) and
optional `scripts/`, `references/`, `assets/`.

Saleha's catalog has always been able to *describe* a skill; `to_markdown()`
produces a Saleha-internal format no other runtime reads. This module writes the
standard one, so a tested Saleha handler can leave this repository: the
`SKILL.md` carries the what-and-when, and `scripts/handler.py` carries the code
that the self-test already proved.

Names are validated against the spec first. The spec wants kebab-case names
that match the directory (`[a-z0-9-]`, at most one hyphen run, max 64 chars),
so `agent_sde` does not export as-is -- it reports why rather than writing a
directory another runtime would refuse to load.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

_NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_MAX_NAME_LENGTH = 64
_MAX_DESCRIPTION_LENGTH = 1024

_HANDLER_PREAMBLE = '''"""Standalone handler exported from Saleha.

Proven by the handler's own tests before it was attached to the skill; running
those tests again is what promotes it, not this file's presence. Takes the
request dict on stdin as JSON and prints the result dict as JSON.
"""

import json
import sys


def main() -> None:
    request = json.loads(sys.stdin.read() or "{}")
    from handler_body import HANDLER

    result = HANDLER(request)
    json.dump(result, sys.stdout, indent=2, default=str)


if __name__ == "__main__":
    main()
'''


def validate_for_export(skill: Any) -> List[str]:
    """Spec violations that would stop another runtime loading this skill."""
    issues: List[str] = []
    name = skill.name or ""
    if len(name) > _MAX_NAME_LENGTH:
        issues.append(f"name is {len(name)} characters; the spec allows 64")
    if not _NAME_PATTERN.match(name):
        issues.append(
            "name must be lowercase letters, numbers and single hyphens only, "
            "matching the skill directory")
    description = (skill.description or "").strip()
    if not description:
        issues.append("description is empty; the spec requires a non-empty one")
    if len(description) > _MAX_DESCRIPTION_LENGTH:
        issues.append(
            f"description is {len(description)} characters; the spec allows 1024")
    return issues


def skill_frontmatter(skill: Any, execution_mode: str) -> str:
    """The YAML block a standard SKILL.md starts with."""
    lines = [
        "---",
        f"name: {skill.name}",
        f"description: {_one_line(skill.description)}",
        "compatibility: Saleha AgentSkill; Python 3.12+, standard library only",
        "metadata:",
        f"  saleha_domain: {skill.domain}",
        f"  execution_mode: {execution_mode}",
        f"  version: {getattr(skill, 'version', '1.0.0')}",
    ]
    tags = list(getattr(skill, "tags", []) or [])
    if tags:
        lines.append(f"  tags: {', '.join(str(tag) for tag in tags[:8])}")
    lines.append("---")
    return "\n".join(lines) + "\n"


def _one_line(text: str) -> str:
    """A description folded to one YAML-safe line."""
    collapsed = " ".join((text or "").split())
    return collapsed.replace('"', "'")


def skill_body(skill: Any, execution_mode: str) -> str:
    """The instruction half of SKILL.md: when to use it, what it takes, what it gives."""
    parts = [f"# {skill.name}", ""]
    parts.append(skill.description.strip())
    parts.append("")
    parts.append("## When to use")
    keywords = list(getattr(skill, "trigger_keywords", []) or [])
    if keywords:
        parts.append("Use when the task mentions: " + ", ".join(f"`{k}`" for k in keywords[:10]))
        parts.append("")
    if execution_mode == "handler":
        parts.append("## Execution")
        parts.append("Run `scripts/handler.py`, passing the request as JSON on stdin. "
                     "It prints the result as JSON on stdout. The handler was proven "
                     "by its own tests; a non-zero exit means the request was invalid "
                     "and the error on stderr names the missing or bad field.")
        parts.append("")
    else:
        prompt = getattr(skill, "prompt_template", "") or ""
        if prompt:
            parts.append("## Instructions")
            parts.append(prompt.strip())
            parts.append("")
    schema = getattr(skill, "input_schema", None)
    if schema:
        import json

        parts.append("## Input schema")
        parts.append("```json")
        parts.append(json.dumps(schema, indent=2))
        parts.append("```")
        parts.append("")
    parts.append("## Honesty rule")
    parts.append("If the task cannot be completed as written, say exactly what is "
                 "missing instead of returning a placeholder. A skill that reports "
                 "success without doing the work is the failure this format exists "
                 "to prevent.")
    parts.append("")
    return "\n".join(parts)


def export_skill(skill: Any, execution_mode: str, directory: Path,
                 handler_source: Optional[str] = None) -> Dict[str, Any]:
    """Write a standard skill directory. Returns what was written and what was not.

    A skill that fails `validate_for_export` is not written at all; the issues
    are returned so the caller can report them instead of producing a directory
    that looks portable and is not.
    """
    issues = validate_for_export(skill)
    if issues:
        return {"written": False, "skill": skill.name, "issues": issues}

    target = Path(directory) / skill.name
    target.mkdir(parents=True, exist_ok=True)

    files = {"SKILL.md": skill_frontmatter(skill, execution_mode) + "\n" + skill_body(skill, execution_mode)}
    if execution_mode == "handler" and handler_source:
        scripts = target / "scripts"
        scripts.mkdir(exist_ok=True)
        files["scripts/handler.py"] = _HANDLER_PREAMBLE
        files["scripts/handler_body.py"] = handler_source

    for relative, content in files.items():
        (target / relative).write_text(content, encoding="utf-8")

    return {
        "written": True,
        "skill": skill.name,
        "directory": str(target),
        "files": sorted(files),
        "execution_mode": execution_mode,
    }
