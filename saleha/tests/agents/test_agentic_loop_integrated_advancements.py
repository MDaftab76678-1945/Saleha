"""End-to-End integration tests for frontier advancements inside AgentLoop."""

from __future__ import annotations

import ast
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, List, Optional
from unittest.mock import MagicMock, patch

from saleha.agents.base_agent import AgentResponse
from saleha.core.loop.agentic_loop import AgentLoop


class _ScriptedAgent:
    """Sequential scripted agent returning predefined responses."""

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


class AgenticLoopIntegratedAdvancementsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "example.py").write_text("def hello():\n    return 'world'\n", encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_grammar_guard_write_file_auto_repair(self) -> None:
        agent = _ScriptedAgent([
            _tool_call(
                "write_file",
                path="broken_syntax.py",
                content="def compute(x)\n    if x > 0\n        return 42\n    return 0\n",
            ),
            _finish("Wrote repaired file"),
        ])
        loop = AgentLoop(
            agent=agent,
            root_dir=str(self.root),
            max_steps=5,
            min_actions_before_finish=1,
            allow_write=True,
            enable_grammar_guard=True,
        )
        loop.repair_goal = False
        res = loop.run(goal="Write compute function")
        self.assertTrue(res.success, f"Expected success, got: {res.error}")
        self.assertGreaterEqual(res.grammar_repairs_count, 1)

        written_path = self.root / "broken_syntax.py"
        self.assertTrue(written_path.exists())
        # Assert the written file is 100% syntactically valid Python
        ast.parse(written_path.read_text(encoding="utf-8"))

    def test_grammar_guard_patch_file_auto_repair(self) -> None:
        calc_file = self.root / "calc.py"
        calc_file.write_text("def run(val):\n    return val\n", encoding="utf-8")

        agent = _ScriptedAgent([
            _tool_call(
                "patch_file",
                path="calc.py",
                search="    return val",
                # Missing colon after if condition
                replace="    if val > 10\n        return val * 2\n    return val",
            ),
            _finish("Patched calc.py"),
        ])
        loop = AgentLoop(
            agent=agent,
            root_dir=str(self.root),
            max_steps=5,
            min_actions_before_finish=1,
            allow_write=True,
            enable_grammar_guard=True,
        )
        loop.repair_goal = False
        res = loop.run(goal="Patch calc file")
        self.assertTrue(res.success, f"Expected success, got: {res.error}")
        self.assertGreaterEqual(res.grammar_repairs_count, 1)

        # Assert resulting file parses cleanly
        ast.parse(calc_file.read_text(encoding="utf-8"))

    def test_sbfl_fault_localization_in_test_runs(self) -> None:
        target_file = self.root / "math_mod.py"
        target_file.write_text("def div(x, y):\n    return x / y\n", encoding="utf-8")

        mock_proc = MagicMock()
        mock_proc.returncode = 1
        mock_proc.stdout = "FAILED test_div"
        mock_proc.stderr = (
            f'Traceback (most recent call last):\n'
            f'  File "{target_file.as_posix()}", line 2, in div\n'
            f'    return x / y\n'
            f'ZeroDivisionError: division by zero'
        )

        loop = AgentLoop(
            agent=_ScriptedAgent([]),
            root_dir=str(self.root),
            enable_sbfl_localization=True,
        )
        with patch.object(loop, "_discover_test_command", return_value=(["pytest"], "pytest detected")), \
             patch("saleha.core.loop.agentic_loop.run_bounded", return_value=mock_proc):
            out = loop._tool_run_tests()
            self.assertIn("### Spectrum-Based Fault Localization", out)
            self.assertIn("math_mod.py:2", out)
            self.assertGreaterEqual(loop.sbfl_hints_injected, 1)

    def test_diagnose_causal_fault_tool(self) -> None:
        logic_file = self.root / "logic.py"
        logic_file.write_text(
            "def check_bound(x, y):\n"
            "    if x > 100:\n"
            "        return False\n"
            "    return y > 0\n",
            encoding="utf-8",
        )
        loop = AgentLoop(
            agent=_ScriptedAgent([]),
            root_dir=str(self.root),
        )
        out = loop._tool_diagnose_causal_fault("logic.py", "check_bound")
        self.assertIn("Causal diagnosis completed", out)

    def test_disassemble_bytecode_tool(self) -> None:
        dead_code_file = self.root / "dead_logic.py"
        dead_code_file.write_text(
            "def worker():\n"
            "    return 42\n"
            "    print('dead instruction')\n",
            encoding="utf-8",
        )
        loop = AgentLoop(
            agent=_ScriptedAgent([]),
            root_dir=str(self.root),
        )
        out = loop._tool_disassemble_bytecode("dead_logic.py")
        self.assertIn("Bytecode analyzed", out)
        self.assertIn("instructions emitted", out)
        self.assertIn("Warning: 1 dead code lines detected", out)

    def test_shadow_worktree_initialization(self) -> None:
        loop = AgentLoop(
            agent=_ScriptedAgent([]),
            root_dir=str(self.root),
            enable_shadow_isolation=True,
        )
        from saleha.core.platform.shadow_worktree import ShadowWorkspaceManager
        self.assertIsInstance(loop.shadow_worktree, ShadowWorkspaceManager)

    def test_full_agent_turn_with_bytecode_tool(self) -> None:
        agent = _ScriptedAgent([
            _tool_call("disassemble_bytecode", path="example.py"),
            _finish("Bytecode inspected"),
        ])
        loop = AgentLoop(
            agent=agent,
            root_dir=str(self.root),
            max_steps=5,
            min_actions_before_finish=1,
        )
        loop.repair_goal = False
        res = loop.run(goal="Inspect bytecode of example.py")
        self.assertTrue(res.success, f"Expected success, got: {res.error}")
        self.assertEqual(len(res.steps), 2)
        self.assertEqual(res.steps[0].action, "disassemble_bytecode")
        self.assertIn("Bytecode analyzed", res.steps[0].observation)

    def test_scale_test_time_search_tool(self) -> None:
        target_file = self.root / "predicate.py"
        target_file.write_text("def is_allowed(val):\n    return val < 0\n", encoding="utf-8")

        loop = AgentLoop(
            agent=_ScriptedAgent([]),
            root_dir=str(self.root),
            enable_test_time_compute=True,
        )

        def mock_run_tests(target: str = "") -> str:
            content = target_file.read_text(encoding="utf-8")
            if "<=" in content:
                return "PASSED: 1 passed in 0.01s"
            return "FAILED: assertion failed"

        with patch.object(loop, "_tool_run_tests", side_effect=mock_run_tests):
            out = loop._tool_scale_test_time_search(
                file="predicate.py",
                function="is_allowed",
                error_feedback="val == 0 failed",
            )
            self.assertIn("Test-time compute SUCCESS", out)
            self.assertIn("Patch applied", out)
            self.assertIn("<=", target_file.read_text(encoding="utf-8"))

    def test_diagnose_causal_fault_with_test_code(self) -> None:
        calc_file = self.root / "calc_fault.py"
        calc_file.write_text("def compute(a, b):\n    return a - b\n", encoding="utf-8")
        loop = AgentLoop(
            agent=_ScriptedAgent([]),
            root_dir=str(self.root),
        )
        test_code = "assert compute(10, 4) == 14\n"
        out = loop._tool_diagnose_causal_fault("calc_fault.py", "compute", test_code=test_code)
        self.assertIn("Causal fault localized in compute()", out)
        self.assertIn("Replace '-' with '+'", out)

    def test_mcts_search_tool_with_file_patch(self) -> None:
        calc_file = self.root / "calc_mcts.py"
        calc_file.write_text("def calc(a, b):\n    return a - b\n", encoding="utf-8")
        loop = AgentLoop(
            agent=_ScriptedAgent([]),
            root_dir=str(self.root),
            allow_write=True,
        )
        test_code = "assert calc(2, 3) == 5\nassert calc(10, 10) == 20\n"
        out = loop._tool_mcts_search(
            prompt="Sum two numbers",
            test_code=test_code,
            file="calc_mcts.py",
        )
        self.assertIn("MCTS search SUCCESS", out)
        self.assertIn("Winning patch applied to calc_mcts.py", out)
        self.assertIn("a + b", calc_file.read_text(encoding="utf-8"))

    def test_causal_diagnostic_hint_in_run_tests(self) -> None:
        mock_proc = MagicMock()
        mock_proc.returncode = 1
        mock_proc.stdout = (
            "def test_index_out_of_bounds():\n"
            ">       assert index < max_len\n"
            "E       where index = 5\n"
            "E       where max_len = 5\n"
        )
        mock_proc.stderr = ""
        loop = AgentLoop(
            agent=_ScriptedAgent([]),
            root_dir=str(self.root),
        )
        with patch.object(loop, "_discover_test_command", return_value=(["pytest"], "pytest detected")), \
             patch("saleha.core.loop.agentic_loop.run_bounded", return_value=mock_proc):
            out = loop._tool_run_tests()
            self.assertIn("[Causal Diagnostic Hint]", out)
            self.assertIn("Root cause:", out)
