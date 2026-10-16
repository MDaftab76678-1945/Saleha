"""Unit and integration tests for Neuro-Symbolic Cognitive Substrate inside AgentLoop."""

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


class AgentLoopSubstrateTests(unittest.TestCase):

    def setUp(self) -> None:
        self.tmpdir_obj = tempfile.TemporaryDirectory()
        self.root = self.tmpdir_obj.name

        # Create a sample test file
        sample_file = os.path.join(self.root, "sample.py")
        with open(sample_file, "w", encoding="utf-8") as f:
            f.write("def sample_fn():\n    return 42\n")

    def tearDown(self) -> None:
        self.tmpdir_obj.cleanup()

    def test_substrate_initialization_and_safety_projection(self) -> None:
        agent = ScriptedAgent([
            _tool_call("read_file", path="sample.py", start_line=1, end_line=2),
            _finish("inspected sample function"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root, enable_cognitive_substrate=True)
        self.assertIsNotNone(loop.cognitive_substrate)

        res = loop.run("read sample.py")
        self.assertTrue(res.success)

        # Confirm safety projection evaluation ran
        proj, safe_a, _ = loop._project_tool_action_safety(
            "read_file", {"path": "sample.py", "start_line": 1, "end_line": 2}, step_no=1
        )
        self.assertIsInstance(proj, bool)
        self.assertEqual(len(safe_a), 4)

    def test_substrate_plasticity_updates_on_tool_outcome(self) -> None:
        agent = ScriptedAgent([
            _tool_call("read_file", path="non_existent.py"),
            _finish("noted missing file"),
        ])
        loop = AgentLoop(agent=agent, root_dir=self.root, enable_cognitive_substrate=True)
        res = loop.run("investigate missing file")
        self.assertTrue(res.success)

        sub = loop.cognitive_substrate
        self.assertIsNotNone(sub)
        if sub is not None:
            # Synaptic fast weights should have adapted to the error surprise
            has_nonzero_weight = any(
                abs(val) > 0.0 for row in sub.plasticity.w_fast for val in row
            )
            self.assertTrue(has_nonzero_weight)

    def test_substrate_checkpoint_auto_persists_and_restores(self) -> None:
        # The checkpoint goes to the resolved saleha home (SALEHA_HOME when set,
        # otherwise the user home), not into the workspace's own .saleha -- the
        # test used to assert the workspace path and so failed while the code
        # was writing the file correctly.
        home = tempfile.mkdtemp(prefix="saleha-substrate-home-")
        old_home = os.environ.get("SALEHA_HOME")
        try:
            os.environ["SALEHA_HOME"] = home
            agent1 = ScriptedAgent([
                _tool_call("read_file", path="sample.py"),
                _finish("done pass 1"),
            ])
            loop1 = AgentLoop(agent=agent1, root_dir=self.root, enable_cognitive_substrate=True)
            loop1.run("first pass")

            ckpt_file = os.path.join(home, "cognitive_substrate_ckpt.json")
            self.assertTrue(os.path.isfile(ckpt_file))
            self.assertEqual(getattr(loop1, "substrate_errors", []), [])

            # Second loop in same home restores state
            agent2 = ScriptedAgent([
                _tool_call("list_dir", path="."),
                _finish("done pass 2"),
            ])
            loop2 = AgentLoop(agent=agent2, root_dir=self.root, enable_cognitive_substrate=True)
            self.assertIsNotNone(loop2.cognitive_substrate)
            if loop2.cognitive_substrate is not None:
                # Historical keys must have been restored
                self.assertGreater(len(loop2.cognitive_substrate.plasticity.historical_keys), 0)
        finally:
            if old_home is not None:
                os.environ["SALEHA_HOME"] = old_home
            else:
                os.environ.pop("SALEHA_HOME", None)

    def test_loop_ipc_telemetry_streaming(self) -> None:
        agent = ScriptedAgent([
            _tool_call("read_file", path="sample.py", start_line=1, end_line=2),
            _finish("done telemetried run"),
        ])
        loop = AgentLoop(
            agent=agent,
            root_dir=self.root,
            enable_cognitive_substrate=True,
            enable_ipc_telemetry=True,
        )
        self.assertIsNotNone(loop.telemetry_ring_buffer)
        res = loop.run("test telemetried run")
        self.assertTrue(res.success)

        events = loop.drain_telemetry_events()
        self.assertGreater(len(events), 0)
        # Verify that step actions were captured
        actions = [ev.get("action") for _, ev in events if isinstance(ev, dict)]
        self.assertIn("read_file", actions)
        self.assertIn("finish", actions)

    def test_loop_snn_spike_rate_encoding(self) -> None:
        agent = ScriptedAgent([
            _tool_call("read_file", path="non_existent_file.py"),
            _finish("handled error"),
        ])
        loop = AgentLoop(
            agent=agent,
            root_dir=self.root,
            enable_cognitive_substrate=True,
            enable_snn_encoding=True,
            enable_ipc_telemetry=True,
        )
        self.assertIsNotNone(loop.snn_engine)
        res = loop.run("test snn surprise dynamics")
        self.assertTrue(res.success)

        # On tool failure, SNN neurons fire due to high surprise current
        self.assertGreater(loop.last_snn_spike_density, 0.0)

        # Confirm SNN event was captured in the ring buffer
        events = loop.drain_telemetry_events()
        snn_events = [ev for _, ev in events if isinstance(ev, dict) and ev.get("action") == "snn-spike-density"]
        self.assertGreater(len(snn_events), 0)
        self.assertGreater(snn_events[0]["density"], 0.0)


class SNNDecisionGateTests(unittest.TestCase):
    """Focused tests for evaluate_snn_decision_gate() across all thresholds and observation patterns."""

    def setUp(self) -> None:
        self.tmpdir_obj = tempfile.TemporaryDirectory()
        self.root = self.tmpdir_obj.name
        sample = os.path.join(self.root, "sample.py")
        with open(sample, "w", encoding="utf-8") as f:
            f.write("x = 1\n")
        agent = ScriptedAgent([_finish("gate test")])
        self.loop = AgentLoop(agent=agent, root_dir=self.root)

    def tearDown(self) -> None:
        self.tmpdir_obj.cleanup()

    def test_sub_critical_density_returns_non_critical(self) -> None:
        """Density below 0.60 must produce is_critical=False and zero temp boost."""
        self.loop.last_snn_spike_density = 0.45
        gate = self.loop.evaluate_snn_decision_gate(
            tool_name="read_file", observation="some output", step_no=3,
        )
        self.assertFalse(gate["is_critical"])
        self.assertFalse(gate["attractor_detected"])
        self.assertAlmostEqual(gate["temperature_boost"], 0.0)
        self.assertEqual(gate["step_no"], 3)

    def test_critical_threshold_at_060(self) -> None:
        """Density exactly at 0.60 triggers is_critical=True but not attractor."""
        self.loop.last_snn_spike_density = 0.60
        gate = self.loop.evaluate_snn_decision_gate(
            tool_name="write_file", observation="patch failed: mismatch", step_no=5,
        )
        self.assertTrue(gate["is_critical"])
        self.assertFalse(gate["attractor_detected"])
        self.assertAlmostEqual(gate["temperature_boost"], 0.1)

    def test_attractor_detected_at_075(self) -> None:
        """Density >= 0.75 must set attractor_detected=True and temp boost 0.3."""
        self.loop.last_snn_spike_density = 0.82
        gate = self.loop.evaluate_snn_decision_gate(
            tool_name="run_code", observation="general high surprise", step_no=9,
        )
        self.assertTrue(gate["is_critical"])
        self.assertTrue(gate["attractor_detected"])
        self.assertAlmostEqual(gate["temperature_boost"], 0.3)

    def test_observation_pattern_specific_recommendations(self) -> None:
        """Each observation keyword triggers a distinct recommended_action."""
        self.loop.last_snn_spike_density = 0.65
        patterns = {
            "patch failed": "read_file",
            "patch error": "read_file",
            "no such file": "search_repo",
            "file not found": "search_repo",
            "bad args": "tool signature",
            "REJECTED: loop invariant": "Re-examine",
            "unknown situation": "Decompose",
        }
        for obs_fragment, expected_keyword in patterns.items():
            gate = self.loop.evaluate_snn_decision_gate(
                tool_name="write_file", observation=obs_fragment, step_no=1,
            )
            self.assertIn(
                expected_keyword, gate["recommended_action"],
                f"Observation '{obs_fragment}' should produce recommendation containing '{expected_keyword}'",
            )

    def test_spike_density_value_is_echoed(self) -> None:
        """The returned spike_density must exactly match the set value."""
        self.loop.last_snn_spike_density = 0.71
        gate = self.loop.evaluate_snn_decision_gate(
            tool_name="list_dir", observation="ok", step_no=2,
        )
        self.assertAlmostEqual(gate["spike_density"], 0.71)


if __name__ == "__main__":
    unittest.main()
