"""Unit tests for LSP navigation tools inside AgentLoop."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from typing import Any, List

from saleha.agents.base_agent import AgentResponse
from saleha.core.loop.agentic_loop import AgentLoop


def _tool_call(name: str, **kwargs: Any) -> str:
    payload = {"tool": name, "args": kwargs}
    return f"```tool_call\n{json.dumps(payload)}\n```"


def _finish(summary: str = "done") -> str:
    payload = {"finish": summary}
    return f"```json\n{json.dumps(payload)}\n```"


class ScriptedAgent:
    def __init__(self, responses: List[str]) -> None:
        self.responses = list(responses)
        self.calls: List[str] = []

    def think(self, prompt: str, **kwargs: Any) -> AgentResponse:
        self.calls.append(prompt)
        if self.responses:
            return AgentResponse(success=True, content=self.responses.pop(0))
        return AgentResponse(success=True, content=_finish("exhausted scripted responses"))


class AgentLoopLSPTests(unittest.TestCase):

    def setUp(self) -> None:
        self.tmpdir_obj = tempfile.TemporaryDirectory()
        self.root = self.tmpdir_obj.name

        # Create multi-file package structure
        pkg = os.path.join(self.root, "mypkg")
        os.makedirs(pkg, exist_ok=True)

        with open(os.path.join(pkg, "__init__.py"), "w", encoding="utf-8") as f:
            f.write("")

        # engine.py
        with open(os.path.join(pkg, "engine.py"), "w", encoding="utf-8") as f:
            f.write(
                '"""Core engine module."""\n\n'
                'def run_computation(factor: int = 2) -> int:\n'
                '    """Runs heavy computation."""\n'
                '    res = factor * 42\n'
                '    return res\n\n'
                'class EngineManager:\n'
                '    def start(self) -> None:\n'
                '        run_computation(5)\n'
            )

        # driver.py
        with open(os.path.join(pkg, "driver.py"), "w", encoding="utf-8") as f:
            f.write(
                'from mypkg.engine import run_computation\n\n'
                'def main_driver():\n'
                '    return run_computation(10)\n'
            )

    def tearDown(self) -> None:
        self.tmpdir_obj.cleanup()

    def test_goto_definition_in_loop(self) -> None:
        agent = ScriptedAgent([
            _tool_call("goto_definition", symbol="run_computation"),
            _finish("located definition"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        res = loop.run("find where run_computation is defined")
        self.assertTrue(res.success)
        obs = res.steps[0].observation
        self.assertIn("mypkg/engine.py:3", obs)
        self.assertIn("lines 3-6", obs)
        self.assertIn("def run_computation", obs)

    def test_find_references_in_loop(self) -> None:
        agent = ScriptedAgent([
            _tool_call("find_references", symbol="run_computation"),
            _finish("located references"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        res = loop.run("find where run_computation is called")
        self.assertTrue(res.success)
        obs = res.steps[0].observation
        self.assertIn("mypkg/driver.py:4", obs)
        self.assertIn("main_driver", obs)
        self.assertIn("run_computation(10)", obs)

    def test_inspect_symbol_in_loop(self) -> None:
        agent = ScriptedAgent([
            _tool_call("inspect_symbol", symbol="run_computation"),
            _finish("inspected"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        res = loop.run("inspect run_computation")
        self.assertTrue(res.success)
        obs = res.steps[0].observation
        self.assertIn("=== FUNCTION run_computation", obs)
        self.assertIn("mypkg/engine.py:3-6", obs)
        self.assertIn("Runs heavy computation.", obs)
        self.assertIn("res = factor * 42", obs)
        self.assertIn("Referenced by", obs)

    def test_get_document_symbols_in_loop(self) -> None:
        agent = ScriptedAgent([
            _tool_call("get_document_symbols", path="mypkg/engine.py"),
            _finish("got symbols"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root)
        res = loop.run("outline engine.py")
        self.assertTrue(res.success)
        obs = res.steps[0].observation
        self.assertIn("function run_computation", obs)
        self.assertIn("class EngineManager", obs)
        self.assertIn("method start", obs)

    def test_cache_invalidation_after_patch(self) -> None:
        agent = ScriptedAgent([
            _tool_call("patch_file", path="mypkg/engine.py",
                       search="def run_computation(factor: int = 2) -> int:\n    \"\"\"Runs heavy computation.\"\"\"\n    res = factor * 42\n    return res",
                       replace="def run_computation(factor: int = 2) -> int:\n    return factor * 42\n\ndef dynamic_injected_symbol():\n    return 999"),
            _tool_call("goto_definition", symbol="dynamic_injected_symbol"),
            _finish("verified patch and new symbol"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root, allow_write=True)
        res = loop.run("patch engine and find dynamic_injected_symbol")
        self.assertTrue(res.success)
        self.assertIn("successfully patched", res.steps[0].observation)
        obs_def = res.steps[1].observation
        self.assertIn("mypkg/engine.py", obs_def)
        self.assertIn("dynamic_injected_symbol", obs_def)


if __name__ == "__main__":
    unittest.main()
