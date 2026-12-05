"""
Unit & Integration Tests for Autonomous Issue & PR Resolver Bot & Live Wiring
"""

import unittest
from unittest.mock import MagicMock, patch

from saleha.agents.issue_resolver import (
    AutonomousIssueResolver,
    IssueResolutionPlan,
    issue_resolver,
)


class AutonomousIssueResolverTests(unittest.TestCase):
    def setUp(self):
        self.resolver = AutonomousIssueResolver()

        # Never run the live swarm here. It reaches the model provider, and
        # with Ollama down the cloud fallback can wait out a multi-minute
        # network timeout inside a unit test -- this file once hung the whole
        # suite that way. The contract under test is markdown rendering from a
        # SwarmExecutionResult, so supply one.
        self.engine = MagicMock()
        self.engine.execute_swarm.return_value = self._make_swarm_result()
        engine_patcher = patch.object(self.resolver, "engine", self.engine)
        engine_patcher.start()
        self.addCleanup(engine_patcher.stop)

    def _make_swarm_result(
        self,
        tests_passed: bool = True,
        security_clean: bool = True,
        token_savings_pct: float = 0.0,
    ):
        from saleha.core.swarm.swarm_pipeline_engine import (
            SwarmExecutionResult,
            SwarmPipelineStage,
        )

        return SwarmExecutionResult(
            execution_id="test-execution",
            goal="Fix issue",
            success=True,
            stages=[
                SwarmPipelineStage("1", "Architect", "success", 1.0, "Plan created"),
                SwarmPipelineStage("2", "Coder", "success", 2.0, "Patch synthesized"),
                SwarmPipelineStage("3", "SecurityGuard", "success", 1.0, "Static audit complete"),
                SwarmPipelineStage(
                    "4",
                    "QALead",
                    "success",
                    1.0,
                    "Generated test executed",
                    {"test_code": "assert fixed(1) == 2\n"},
                ),
                SwarmPipelineStage("5", "FinOpsOptimizer", "success", 1.0, "Token measured"),
            ],
            final_code="def fixed(value):\n    return value + 1\n",
            adr_title="ADR-001",
            security_clean=security_clean,
            tests_passed=tests_passed,
            token_savings_pct=token_savings_pct,
            total_duration_ms=6.0,
            memory_recalled_count=0,
            code_generated=True,
            tests_ran=True,
            security_checked=True,
        )

    def test_sanitize_branch_name(self):
        branch = self.resolver._sanitize_branch_name("ISSUE-101", "Fix Memory Leak in Sandbox Runner!")
        self.assertTrue(branch.startswith("fix/issue-101-fix-memory-leak-in-sandbox-runner"))

    def test_resolve_issue_generates_pr_markdown(self):
        issue_desc = "IndexError: list index out of range in tokenizer buffer during multi-turn chat"
        plan: IssueResolutionPlan = self.resolver.resolve_issue(issue_desc, repo_name="Saleha")

        self.assertTrue(plan.issue_id.startswith("ISSUE-"))
        self.assertTrue(plan.branch_name.startswith("fix/issue-"))
        self.assertIn("fix: resolve IndexError", plan.pr_title)
        self.assertIn("Root Cause Analysis (RCA)", plan.pr_body_markdown)
        self.assertIn("Multi-Agent Swarm Execution Trace", plan.pr_body_markdown)
        self.assertIn("AST Syntax Verification", plan.pr_body_markdown)

        # These used to be assertTrue(plan.security_clean) and
        # assertTrue(plan.tests_passed) against a real, unmocked swarm run --
        # so a genuinely failing security audit or a genuinely failing
        # generated test suite would have turned this test red and been read
        # as a regression in the resolver. That is the trap CLAUDE.md names:
        # a test that pins one outcome as invariant when the pipeline is
        # supposed to be free to report either.
        #
        # What must actually hold is the contract: both are real booleans,
        # and the PR body renders whichever outcome occurred -- checked when
        # it passed, unchecked with a reason when it did not.
        self.assertIsInstance(plan.security_clean, bool)
        self.assertIsInstance(plan.tests_passed, bool)

        if plan.tests_passed:
            self.assertIn("[x] **Generated-Test Execution", plan.pr_body_markdown)
        else:
            self.assertIn("[ ] **Generated-Test Execution", plan.pr_body_markdown)
            self.assertIn("did not pass", plan.pr_body_markdown)

        if plan.security_clean:
            self.assertIn("[x] **OWASP", plan.pr_body_markdown)
        else:
            self.assertIn("[ ] **OWASP", plan.pr_body_markdown)

    def test_pr_body_never_claims_the_repo_suite_was_run(self) -> None:
        """The generated-test box reports a sandbox run of tests this pipeline
        wrote for its own patch. Nothing here checks out the repository or
        invokes its test command, so the body must not read as a regression
        check -- the old heading said 'Unit & Regression Testing'."""
        plan = self.resolver.resolve_issue("AttributeError in cache layer")

        self.assertNotIn("Regression Testing", plan.pr_body_markdown)
        self.assertIn("Generated-Test Execution (sandbox)", plan.pr_body_markdown)
        self.assertIn("this repository's own test suite was not run",
                      plan.pr_body_markdown)

    def test_context_optimization_box_is_not_always_ticked(self) -> None:
        """The one box in the gate that used to be a hardcoded '[x]'. Token
        compression legitimately saves nothing on already-clean input, and a
        tick under a 'Verification Gate' heading asserts a check passed."""
        plan = self.resolver.resolve_issue("TypeError in parser")

        body = plan.pr_body_markdown
        self.assertIn("**Context Optimization**", body)
        if "[x] **Context Optimization**" in body:
            # The percentage is rendered inside backticks (`4.17%`), so assert
            # on the label rather than a substring spanning the closing tick.
            self.assertIn("token reduction", body)
        else:
            self.assertIn("no reduction", body)

    def test_context_optimization_box_ticks_with_measured_reduction(self) -> None:
        """The tick is allowed only when a measured reduction is reported."""
        self.engine.execute_swarm.return_value = self._make_swarm_result(
            token_savings_pct=4.17
        )
        plan = self.resolver.resolve_issue("TypeError in parser")

        body = plan.pr_body_markdown
        self.assertIn("[x] **Context Optimization**", body)
        self.assertIn("token reduction", body)

    def test_failed_checks_render_unchecked_with_a_reason(self) -> None:
        """A failing security audit or generated-test run must not read as a tick."""
        self.engine.execute_swarm.return_value = self._make_swarm_result(
            tests_passed=False,
            security_clean=False,
        )
        plan = self.resolver.resolve_issue("TypeError in parser")

        body = plan.pr_body_markdown
        self.assertFalse(plan.tests_passed)
        self.assertFalse(plan.security_clean)
        self.assertIn("[ ] **Generated-Test Execution (sandbox)**", body)
        self.assertIn("did not pass", body)
        self.assertIn("[ ] **OWASP & SAST Security Audit**", body)
        self.assertIn("vulnerabilities found and patched", body)

    def test_pr_body_makes_no_zero_token_waste_claim(self) -> None:
        """'($0 Token Waste)' was printed unconditionally with no computation
        anywhere behind it."""
        plan = self.resolver.resolve_issue("KeyError in config loader")
        self.assertNotIn("Token Waste", plan.pr_body_markdown)

    def test_singleton_resolver_instance(self):
        self.assertIsNotNone(issue_resolver)
        self.assertIsInstance(issue_resolver, AutonomousIssueResolver)


if __name__ == "__main__":
    unittest.main()
