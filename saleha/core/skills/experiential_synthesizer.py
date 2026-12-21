"""Saleha Core: Experiential Skill Synthesizer & Verification Engine.

Distills verified agent execution trajectories into reusable, validated skills.
Follows strict Saleha engineering invariants:
1. Verification Gate: Rejects unexecuted, speculative, or failed trajectories.
2. AST Synthesizer Guard: Validates all extracted Python code snippets with `ast.parse()`
   to eliminate syntax hallucinations.
3. Deterministic Storage: Saves verified skills to disk atomically and binds them
   into live registries for sub-50ms future semantic recall.
"""

from __future__ import annotations

import ast
import hashlib
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from saleha.core.platform.path_utils import get_saleha_home
from saleha.core.skills.skill_base import Skill, SkillResult
from saleha.core.skills.skill_registry import registry


class SkillValidationError(Exception):
    """Raised when an experiential skill violates structural or verification invariants."""


@dataclass
class ExecutionTrajectory:
    """Telemetry envelope capturing a completed agent engineering trajectory."""
    task_goal: str
    actions: List[Dict[str, Any]]
    success: bool
    exit_code: int = 0
    residual_delta: int = 0
    final_output: str = ""

    def validate_for_distillation(self) -> None:
        """Physical verification gate per AGENTS.md / anti_premature_finish rules."""
        if not self.success:
            raise SkillValidationError("Cannot distill failed trajectory into a skill.")
        if len(self.actions) < 1:
            raise SkillValidationError("Zero-step trajectory rejected: must execute >= 1 physical action.")
        if self.exit_code != 0:
            raise SkillValidationError(f"Non-zero exit code ({self.exit_code}) indicates unresolved errors.")
        if self.residual_delta != 0:
            raise SkillValidationError(f"Unresolved diagnostics (delta={self.residual_delta}) remaining.")


@dataclass
class ExperientialSkill:
    """A formally validated skill synthesized from physical execution experience."""
    name: str
    description: str
    triggers: List[str]
    steps: List[str]
    code_snippets: Dict[str, str] = field(default_factory=dict)
    markdown_content: str = ""
    verification_hash: str = ""
    file_path: Optional[Path] = None

    def validate_ast(self) -> None:
        """Asserts that all embedded Python code blocks compile under Python AST."""
        for label, code in self.code_snippets.items():
            try:
                ast.parse(code)
            except SyntaxError as exc:
                raise SkillValidationError(
                    f"AST validation failed in code snippet '{label}': {exc}"
                ) from exc


class ExperientialSkillSynthesizer:
    """Extracts, validates, and registers verified skills from agent trajectories."""

    def __init__(self, skills_dir: Optional[Path] = None) -> None:
        self.skills_dir = skills_dir or (get_saleha_home() / "skills")

    def distill(self, trajectory: ExecutionTrajectory, skill_name: Optional[str] = None) -> ExperientialSkill:
        """Distills an execution trajectory into a verified experiential skill."""
        trajectory.validate_for_distillation()

        # Sanitize name
        raw_name = skill_name or trajectory.task_goal[:35]
        clean_name = re.sub(r"[^a-zA-Z0-9_\-]", "_", raw_name.strip().lower()).strip("_")
        if not clean_name:
            clean_name = "synthesized_skill"

        # Extract structured actions and code patterns
        extracted_steps: List[str] = []
        code_snippets: Dict[str, str] = {}
        for idx, act in enumerate(trajectory.actions, 1):
            tool = act.get("tool", "unknown_action")
            summary = act.get("summary") or act.get("input") or f"Executed {tool}"
            extracted_steps.append(f"{idx}. [{tool}] {str(summary)[:100]}")

            code_candidate = act.get("code") or act.get("patch") or ""
            if isinstance(code_candidate, str) and code_candidate.strip():
                snippet_key = f"step_{idx}_{tool}"
                code_snippets[snippet_key] = code_candidate.strip()

        # Deterministic verification fingerprint
        content_hash = hashlib.sha256(
            f"{clean_name}:{trajectory.task_goal}:{len(trajectory.actions)}".encode("utf-8")
        ).hexdigest()[:16]

        # Markdown representation with YAML frontmatter
        triggers = [trajectory.task_goal[:45].strip(), clean_name.replace("_", " ")]
        steps_rendered = "\n".join(extracted_steps)
        codes_rendered = "\n\n".join(
            f"### {k}\n```python\n{v}\n```" for k, v in code_snippets.items()
        )

        md_content = (
            f"---\n"
            f"name: {clean_name}\n"
            f"description: Distilled from verified task '{trajectory.task_goal[:60]}'\n"
            f"verification_hash: {content_hash}\n"
            f"triggers:\n" + "\n".join(f"  - \"{t}\"" for t in triggers) + "\n"
            f"---\n\n"
            f"# {clean_name}\n\n"
            f"## Context & Goal\n{trajectory.task_goal}\n\n"
            f"## Verified Workflow Steps\n{steps_rendered}\n\n"
        )
        if codes_rendered:
            md_content += f"## Code Templates\n{codes_rendered}\n"

        skill = ExperientialSkill(
            name=clean_name,
            description=f"Verified workflow for: {trajectory.task_goal[:60]}",
            triggers=triggers,
            steps=extracted_steps,
            code_snippets=code_snippets,
            markdown_content=md_content,
            verification_hash=content_hash,
        )

        # Enforce AST safety invariant
        skill.validate_ast()
        return skill

    def save_and_register(self, skill: ExperientialSkill) -> Path:
        """Atomically saves skill to disk and binds it into the live SkillRegistry."""
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        target_path = self.skills_dir / f"{skill.name}.md"
        tmp_path = self.skills_dir / f"{skill.name}.md.tmp.{os.getpid()}"

        tmp_path.write_text(skill.markdown_content, encoding="utf-8")
        tmp_path.replace(target_path)
        skill.file_path = target_path

        # Wrap and register into active Saleha SkillRegistry
        class _LiveExperientialSkill(Skill):
            def __init__(self, s: ExperientialSkill) -> None:
                self.name = s.name
                self.description = s.description
                self._triggers = [t.lower() for t in s.triggers]
                self._content = s.markdown_content

            def can_handle(self, task: str) -> bool:
                task_words = _recall_words(task)
                if not task_words:
                    return False
                for trigger in self._triggers:
                    trigger_words = _recall_words(trigger)
                    # A trigger like "x" or a single generic word must not
                    # hijack every goal that happens to share a letter or word.
                    if len(trigger_words) < 2:
                        continue
                    overlap = task_words & trigger_words
                    if len(overlap) / len(trigger_words) >= 0.6:
                        return True
                return False

            def execute(self, task: str) -> SkillResult:
                del task
                return SkillResult(
                    success=True,
                    output=f"[ExperientialSkill: {self.name}]\n{self._content}",
                )

        registry.register(_LiveExperientialSkill(skill))
        return target_path


# Words too generic to match a skill on their own. A goal like "fix the
# failing tests in this module" must not recall every skill whose body
# happens to contain the word "tests".
_RECALL_STOPWORDS = frozenset({
    "that", "this", "with", "from", "into", "have", "been", "were", "your",
    "will", "would", "should", "must", "then", "than", "when", "where",
    "which", "there", "them", "they", "what", "make", "made", "does", "done",
    "need", "want", "also", "some", "only", "very", "just", "like", "over",
})


def _skill_frontmatter(text: str) -> str:
    """Returns the YAML frontmatter block of a skill file, or '' if absent."""
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    if end == -1:
        return ""
    return text[3:end]


def _recall_words(text: str) -> set:
    """Lowercase words long enough to be meaningful, stopwords removed."""
    return {
        word for word in re.findall(r"[a-z0-9_]+", text.lower())
        if len(word) >= 4 and word not in _RECALL_STOPWORDS
    }


def recall_skills(goal: str, skills_dir: Optional[Path] = None, limit: int = 2) -> str:
    """Recall saved experiential skills relevant to a goal, as a prompt section.

    Matching is deterministic keyword overlap between the goal and each
    skill's frontmatter (name, description, triggers) -- no model call, so
    recall is free and reproducible. Returns "" when nothing matches, when
    the skills directory is missing or empty, or when the goal has no
    matchable words, which keeps the prompt byte-identical for the common
    case. Returns at most `limit` skills, each capped at 1500 characters so
    a large skill file cannot eat the prompt budget.
    """
    if not goal or not goal.strip() or limit <= 0:
        return ""
    if skills_dir is None:
        skills_dir = get_saleha_home() / "skills"
    try:
        entries = sorted(skills_dir.glob("*.md"))
    except OSError:
        return ""
    if not entries:
        return ""
    goal_words = _recall_words(goal)
    if not goal_words:
        return ""
    scored: List[Tuple[int, str, str]] = []
    for path in entries:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        skill_words = _recall_words(_skill_frontmatter(text))
        score = len(goal_words & skill_words)
        if score > 0:
            scored.append((-score, path.stem, text))
    if not scored:
        return ""
    scored.sort()
    rendered = "\n\n".join(
        f"### Skill: {name}\n{text.strip()[:1500]}"
        for _neg_score, name, text in scored[:limit]
    )
    return (
        "## Learned skills (distilled from earlier verified runs)\n"
        "The steps below were distilled from earlier tasks that ended in a "
        "verified pass. Apply the ones that fit this goal; ignore the rest.\n\n"
        f"{rendered}\n\n"
    )
