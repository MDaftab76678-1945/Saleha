"""Tests for AgenticLoop advancements: Prompt Cache Hierarchy and Experiential Skill Synthesis."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any, List, Optional
from unittest.mock import patch

from saleha.agents.base_agent import AgentResponse
from saleha.core.loop.agentic_loop import AgentLoop, LoopResult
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
