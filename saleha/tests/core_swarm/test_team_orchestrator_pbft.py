"""Unit tests for PBFT Byzantine quorum consensus integration inside TeamOrchestrator."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from saleha.agents.base_agent import AgentResponse
from saleha.core.swarm.swarm_consensus import ConsensusDecision
from saleha.core.swarm.team_orchestrator import TeamOrchestrator


class MockAgent:
    """Mock agent returning deterministic responses for orchestration stages."""

    def __init__(self, content: str = "ok") -> None:
        self.content = content

    def think(self, prompt: str, **kwargs: object) -> AgentResponse:
        return AgentResponse(success=True, content=self.content)


class TeamOrchestratorPBFTTests(unittest.TestCase):
    """Verifies that TeamOrchestrator binds PBFT Byzantine quorum voting."""

    def setUp(self) -> None:
        self.orchestrator = TeamOrchestrator(model="test-model")

    def test_deliberate_pbft_consensus_ratifies_valid_proposal(self) -> None:
        """Asserts that 2f+1 Byzantine supermajority ratifies architecture contracts."""
        decision = self.orchestrator.deliberate_pbft_consensus(
            target_name="auth_service_contract.py",
            proposal_content="class AuthService:\n    def authenticate(self): pass",
            proposer="Software Designer",
            validators=["Product Manager", "Software Designer", "Senior Software Engineer", "Security Engineer"],
        )

        self.assertIsInstance(decision, ConsensusDecision)
        self.assertTrue(decision.committed)
        self.assertEqual(decision.total_validators, 4)
        self.assertEqual(decision.f_faults_tolerated, 1)
        self.assertGreaterEqual(decision.prepare_votes, decision.required_quorum)
        self.assertGreaterEqual(decision.commit_votes, decision.required_quorum)
        self.assertIn("COMMITTED", decision.summary)

    def test_debate_mode_triggers_pbft_consensus_in_workflow(self) -> None:
        """Verifies that debate=True executes PBFT Byzantine quorum deliberation."""
        mock_designer = MockAgent("class Router:\n    def route(self): return True")
        mock_coder = MockAgent("```python\ndef route():\n    return True\n```")
        mock_sec = MockAgent("Security Status: APPROVED\nClean implementation.")
        mock_qa = MockAgent("```python\nimport unittest\nclass T(unittest.TestCase):\n    def test_r(self):\n        self.assertTrue(True)\n```")

        def agent_dispatcher(profile_id: str, default_role: str) -> MockAgent:
            if "designer" in profile_id or "Designer" in default_role:
                return mock_designer
            if "engineer" in profile_id or "Engineer" in default_role:
                return mock_coder
            if "security" in profile_id or "Security" in default_role:
                return mock_sec
            if "test" in profile_id or "Architect" in default_role:
                return mock_qa
            return MockAgent("Default spec")

        self.orchestrator._get_agent = MagicMock(side_effect=agent_dispatcher)
        self.orchestrator._parallel_critiques = MagicMock(return_value=("Security OK", "SDE OK"))

        result = self.orchestrator.run_team_workflow(
            goal="Design secure router",
            debate=True,
        )

        self.assertIn("Architecture & Consensus Deliberation", result.stages_completed)
        self.assertIn("Architecture PBFT consensus reached", result.log)


if __name__ == "__main__":
    unittest.main()
