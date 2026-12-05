"""Tests for AgenticLoop advancements: Prompt Cache Hierarchy and Experiential Skill Synthesis."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, List, Optional
from unittest.mock import patch

from saleha.agents.base_agent import AgentResponse
from saleha.core.loop.agentic_loop import AgentLoop
from saleha.core.skills.experiential_synthesizer import recall_skills
from saleha.core.skills.skill_registry import registry


class _ScriptedAgent:
    """Scripted agent returning sequential pre-programmed responses."""

    def __init__(self, responses: List[str]) -> None:
        self.responses = list(responses)
        self.prompts: List[str] = []

    def think(
        self,
        prompt: str,
        previous_error_reflexion: Optional[str] = None,
        complexity_score: float = 0.0,
        disable_reasoning: bool = False,
        **kwargs: Any,
    ) -> AgentResponse:
        self.prompts.append(prompt)
        if not self.responses:
            return AgentResponse(success=False, content="", error_message="Exhausted scripted responses")
        content = self.responses.pop(0)
        return AgentResponse(success=True, content=content)


def _tool_call(tool: str, **args: Any) -> str:
    return f'```tool_call\n{{"tool": "{tool}", "args": {json.dumps(args)}}}\n```'


def _finish(summary: str = "done") -> str:
    return f'```json\n{{"finish": "{summary}"}}\n```'


class AgenticLoopAdvancementsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "example.py").write_text("def hello():\n    return 'world'\n", encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_prompt_cache_hierarchy_tracks_hits(self) -> None:
        agent = _ScriptedAgent([
            _tool_call("list_dir", path="."),
            _tool_call("read_file", path="example.py"),
            _finish("Inspection complete"),
        ])
        loop = AgentLoop(
            agent=agent,
            root_dir=str(self.root),
            max_steps=5,
            min_actions_before_finish=0,
            enable_prompt_cache_hierarchy=True,
            enable_experiential_learning=False,
        )
        loop.repair_goal = False
        res = loop.run(goal="Inspect example.py structure")
        self.assertTrue(res.success, f"Expected run success, got error: {res.error}")
        self.assertGreaterEqual(
            res.prompt_cache_hits,
            2,
            f"Expected at least 2 prompt cache hits across 3 turns, got {res.prompt_cache_hits}",
        )

    def test_prompt_cache_hierarchy_disabled(self) -> None:
        agent = _ScriptedAgent([
            _tool_call("list_dir", path="."),
            _finish("Done"),
        ])
        loop = AgentLoop(
            agent=agent,
            root_dir=str(self.root),
            max_steps=5,
            min_actions_before_finish=1,
            enable_prompt_cache_hierarchy=False,
            enable_experiential_learning=False,
        )
        loop.repair_goal = False
        res = loop.run(goal="Quick directory listing")
        self.assertTrue(res.success)
        self.assertEqual(res.prompt_cache_hits, 0)

    def test_experiential_learning_distills_verified_skill(self) -> None:
        with tempfile.TemporaryDirectory() as skills_tmp:
            skills_dir = Path(skills_tmp)
            with patch("saleha.core.skills.experiential_synthesizer.get_saleha_home", return_value=skills_dir):
                agent = _ScriptedAgent([
                    _tool_call("list_dir", path="."),
                    _tool_call("read_file", path="example.py"),
                    _finish("Successfully verified example code"),
                ])
                loop = AgentLoop(
                    agent=agent,
                    root_dir=str(self.root),
                    max_steps=5,
                    min_actions_before_finish=1,
                    enable_prompt_cache_hierarchy=True,
                    enable_experiential_learning=True,
                )
                loop.repair_goal = False
                res = loop.run(goal="Verify example.py integrity")
                self.assertTrue(res.success, f"Run failed: {res.error}")
                self.assertIsNotNone(res.synthesized_skill_path)
                self.assertTrue(Path(res.synthesized_skill_path).exists())

                # Assert skill was registered in live registry
                found = registry.find_skill("Verify example.py integrity")
                self.assertIsNotNone(found)

    def test_experiential_learning_disabled_flag(self) -> None:
        agent = _ScriptedAgent([
            _tool_call("list_dir", path="."),
            _finish("Finished"),
        ])
        loop = AgentLoop(
            agent=agent,
            root_dir=str(self.root),
            max_steps=5,
            min_actions_before_finish=1,
            enable_experiential_learning=False,
        )
        loop.repair_goal = False
        res = loop.run(goal="Scan directory")
        self.assertTrue(res.success)
        self.assertIsNone(res.synthesized_skill_path)

    def test_learned_skill_is_recalled_into_the_prompt(self) -> None:
        """A saved skill whose triggers match the goal goes into the prompt."""
        with tempfile.TemporaryDirectory() as skills_tmp:
            skills_dir = Path(skills_tmp) / "skills"
            skills_dir.mkdir()
            (skills_dir / "verify_example_integrity.md").write_text(
                "---\n"
                "name: verify_example_integrity\n"
                "description: Distilled from verified task 'Verify example.py integrity'\n"
                "verification_hash: 0123456789abcdef\n"
                "triggers:\n"
                "  - \"Verify example.py integrity\"\n"
                "---\n\n"
                "# verify_example_integrity\n\n"
                "## Verified Workflow Steps\n"
                "1. [list_dir] .\n"
                "2. [read_file] example.py\n",
                encoding="utf-8",
            )
            with patch(
                "saleha.core.skills.experiential_synthesizer.get_saleha_home",
                return_value=Path(skills_tmp),
            ):
                agent = _ScriptedAgent([
                    _tool_call("list_dir", path="."),
                    _tool_call("read_file", path="example.py"),
                    _finish("Inspection complete"),
                ])
                loop = AgentLoop(
                    agent=agent,
                    root_dir=str(self.root),
                    max_steps=5,
                    min_actions_before_finish=1,
                    enable_prompt_cache_hierarchy=True,
                    enable_experiential_learning=False,
                )
                loop.repair_goal = False
                res = loop.run(goal="Verify example.py integrity")
                self.assertTrue(res.success, f"Run failed: {res.error}")
                recalled = [p for p in agent.prompts if "Learned skills" in p]
                self.assertTrue(
                    recalled,
                    "expected the recalled-skill section in at least one prompt",
                )
                self.assertIn("verify_example_integrity", recalled[0])

    def test_an_unrelated_skill_is_not_recalled(self) -> None:
        """No keyword overlap means no section, so the prompt stays unchanged."""
        with tempfile.TemporaryDirectory() as skills_tmp:
            skills_dir = Path(skills_tmp) / "skills"
            skills_dir.mkdir()
            (skills_dir / "sort_rust_crate.md").write_text(
                "---\n"
                "name: sort_rust_crate\n"
                "description: Distilled from verified task 'Sort rust crate dependencies'\n"
                "triggers:\n"
                "  - \"Sort rust crate dependencies\"\n"
                "---\n\n"
                "# sort_rust_crate\n",
                encoding="utf-8",
            )
            with patch(
                "saleha.core.skills.experiential_synthesizer.get_saleha_home",
                return_value=Path(skills_tmp),
            ):
                agent = _ScriptedAgent([
                    _tool_call("list_dir", path="."),
                    _finish("Done"),
                ])
                loop = AgentLoop(
                    agent=agent,
                    root_dir=str(self.root),
                    max_steps=5,
                    min_actions_before_finish=1,
                    enable_experiential_learning=False,
                )
                loop.repair_goal = False
                res = loop.run(goal="Scan directory")
                self.assertTrue(res.success)
                self.assertFalse(
                    any("Learned skills" in p for p in agent.prompts),
                    "an unrelated skill must not enter the prompt",
                )

    def test_skill_recall_disabled_flag(self) -> None:
        with tempfile.TemporaryDirectory() as skills_tmp:
            skills_dir = Path(skills_tmp) / "skills"
            skills_dir.mkdir()
            (skills_dir / "verify_example_integrity.md").write_text(
                "---\nname: verify_example_integrity\n"
                "triggers:\n  - \"Verify example.py integrity\"\n---\n",
                encoding="utf-8",
            )
            with patch(
                "saleha.core.skills.experiential_synthesizer.get_saleha_home",
                return_value=Path(skills_tmp),
            ):
                agent = _ScriptedAgent([_finish("Done")])
                loop = AgentLoop(
                    agent=agent,
                    root_dir=str(self.root),
                    max_steps=3,
                    min_actions_before_finish=0,
                    enable_experiential_learning=False,
                    enable_skill_recall=False,
                )
                loop.repair_goal = False
                res = loop.run(goal="Verify example.py integrity")
                self.assertTrue(res.success)
                self.assertFalse(any("Learned skills" in p for p in agent.prompts))


class RecallSkillsTests(unittest.TestCase):
    """Direct tests for the deterministic recall_skills matcher."""

    def _skill(self, skills_dir: Path, name: str, trigger: str) -> None:
        (skills_dir / f"{name}.md").write_text(
            "---\n"
            f"name: {name}\n"
            f"description: Distilled from verified task '{trigger}'\n"
            f"triggers:\n  - \"{trigger}\"\n"
            "---\n\n"
            f"# {name}\n",
            encoding="utf-8",
        )

    def test_a_matching_skill_is_returned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skills_dir = Path(tmp)
            self._skill(skills_dir, "fix_fizzbuzz", "Fix the fizzbuzz function")
            section = recall_skills("Please fix the fizzbuzz function in my repo",
                                    skills_dir=skills_dir)
            self.assertIn("Learned skills", section)
            self.assertIn("fix_fizzbuzz", section)

    def test_no_match_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skills_dir = Path(tmp)
            self._skill(skills_dir, "sort_rust_crate", "Sort rust crate dependencies")
            self.assertEqual(
                recall_skills("Repair the broken parser module", skills_dir=skills_dir),
                "",
            )

    def test_missing_directory_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(
                recall_skills("Fix the fizzbuzz function",
                              skills_dir=Path(tmp) / "nope"),
                "",
            )

    def test_empty_goal_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(recall_skills("", skills_dir=Path(tmp)), "")
            self.assertEqual(recall_skills("   ", skills_dir=Path(tmp)), "")

    def test_higher_overlap_ranks_first(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skills_dir = Path(tmp)
            self._skill(skills_dir, "weak_match", "Verify example.py integrity")
            self._skill(skills_dir, "strong_match",
                        "Fix the fizzbuzz function and verify example.py integrity")
            section = recall_skills("Verify example.py integrity and fix the fizzbuzz function",
                                    skills_dir=skills_dir)
            self.assertLess(section.index("strong_match"), section.index("weak_match"))

    def test_stopword_only_overlap_does_not_match(self) -> None:
        """Generic words like 'with'/'that' alone must not recall a skill."""
        with tempfile.TemporaryDirectory() as tmp:
            skills_dir = Path(tmp)
            self._skill(skills_dir, "generic", "Work with that and from into")
            self.assertEqual(
                recall_skills("Design a solution with that idea", skills_dir=skills_dir),
                "",
            )
