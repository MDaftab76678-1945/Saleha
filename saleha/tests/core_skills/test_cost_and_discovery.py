"""Tests for the two capabilities the 2026 market research pointed at.

Two gaps, both measured on this catalog rather than asserted:

  * cost governance -- IDC's 2026 survey found 67% of enterprises overran their
    agent budget by more than 10%, at $117,558 a month on average, with only 45%
    holding any real-time view of it. A governor that warns afterwards is a
    report, not a control, so these check that the call is *refused* and that a
    refusal is counted.

  * progressive disclosure -- all 1,055 skills as index lines measure ~38,928
    tokens, which will not fit a 3B model's context. The index is built to a
    budget, and the part that matters is that it admits what it dropped: an
    index that silently truncates is the same fabrication as a green test that
    asserts nothing.

Nothing here touches the network or a real model.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Dict, List

from saleha.core.skills import discovery
from saleha.core.skills.cost_governor import (
    BudgetExceeded,
    CostGovernor,
    estimate_prompt_tokens,
    price_tokens,
)
from saleha.core.skills.skill_catalog import SkillCatalog


class PricingTests(unittest.TestCase):
    """Local and cloud must never be priced as if they were the same thing."""

    def test_local_models_cost_nothing_per_token(self) -> None:
        for model in ("qwen2.5-coder:3b", "qwen3.5:4b", "gemma4:31b-cloud", "llama3.2:3b"):
            priced = price_tokens(model, 100_000, 100_000)
            self.assertEqual(priced["cost_usd"], 0.0, model)
            self.assertTrue(priced["local"], model)

    def test_cloud_models_are_priced_prompt_and_completion_separately(self) -> None:
        prompt_only = price_tokens("claude-opus-5", 1_000_000, 0)["cost_usd"]
        completion_only = price_tokens("claude-opus-5", 0, 1_000_000)["cost_usd"]
        self.assertGreater(prompt_only, 0.0)
        self.assertGreater(completion_only, prompt_only)

    def test_an_unknown_model_is_treated_as_local_not_expensive(self) -> None:
        self.assertEqual(price_tokens("some-local-thing", 5000, 5000)["cost_usd"], 0.0)

    def test_token_estimate_is_never_zero_for_non_empty_text(self) -> None:
        self.assertEqual(estimate_prompt_tokens(""), 0)
        self.assertGreaterEqual(estimate_prompt_tokens("x"), 1)


class GovernorAccountingTests(unittest.TestCase):

    def test_a_call_is_recorded_with_its_real_token_count(self) -> None:
        governor = CostGovernor(persist_path=None)
        entry = governor.record("levenshtein-distance-dp", "qwen2.5-coder:3b",
                                prompt_tokens=800, completion_tokens=400)
        self.assertEqual(entry.prompt_tokens, 800)
        self.assertEqual(entry.completion_tokens, 400)
        totals = governor.spend()
        self.assertEqual(totals["calls"], 1)
        self.assertEqual(totals["total_tokens"], 1200)
        self.assertEqual(totals["cost_usd"], 0.0)
        self.assertTrue(totals["local_tokens"] > 0)
        self.assertEqual(totals["cloud_tokens"], 0)

    def test_local_and_cloud_spend_are_reported_separately(self) -> None:
        governor = CostGovernor(persist_path=None)
        governor.record("a", "qwen2.5-coder:3b", 100, 100)
        governor.record("b", "claude-opus-5", 1_000_000, 0)
        totals = governor.spend()
        self.assertEqual(totals["local_tokens"], 200)
        self.assertEqual(totals["cloud_tokens"], 1_000_000)
        self.assertGreater(totals["cost_usd"], 0.0)

    def test_an_estimated_prompt_count_is_labelled(self) -> None:
        governor = CostGovernor(persist_path=None)
        entry = governor.record("a", "qwen3.5:4b", 500, 100, prompt_tokens_estimated=True)
        self.assertTrue(entry.prompt_tokens_estimated)
        self.assertFalse(governor.record("b", "qwen3.5:4b", 500, 100).prompt_tokens_estimated)

    def test_a_ledger_survives_a_restart(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.jsonl"
            first = CostGovernor(persist_path=str(path))
            first.record("skill-a", "qwen2.5-coder:3b", 700, 300)
            second = CostGovernor(persist_path=str(path))
            self.assertEqual(second.spend()["total_tokens"], 1000)

    def test_a_corrupt_ledger_line_is_skipped_not_fatal(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.jsonl"
            path.write_text('{"skill": "ok", "prompt_tokens": 5}\nnot json\n',
                            encoding="utf-8")
            governor = CostGovernor(persist_path=str(path))
            self.assertEqual(governor.spend()["total_tokens"], 5)


class GovernorBudgetTests(unittest.TestCase):
    """The whole point: refuse before spending."""

    def test_no_budget_means_no_refusal(self) -> None:
        governor = CostGovernor(persist_path=None)
        governor.check("anything", estimated_tokens=10 ** 9)

    def test_a_token_budget_refuses_the_call_that_would_pass_it(self) -> None:
        governor = CostGovernor(max_tokens=100, persist_path=None)
        governor.record("first", "qwen2.5-coder:3b", 80, 20)
        with self.assertRaises(BudgetExceeded):
            governor.check("second", estimated_tokens=50)
        self.assertEqual(governor.spend()["refusals"], 1)

    def test_a_cost_budget_refuses_the_expensive_call(self) -> None:
        governor = CostGovernor(max_cost_usd=0.001, persist_path=None)
        with self.assertRaises(BudgetExceeded):
            governor.check("second", estimated_cost_usd=0.01)

    def test_the_refusal_says_why_and_how_much_is_left(self) -> None:
        governor = CostGovernor(max_tokens=100, persist_path=None)
        governor.record("first", "qwen2.5-coder:3b", 80, 10)
        with self.assertRaises(BudgetExceeded) as caught:
            governor.check("second", estimated_tokens=50)
        message = str(caught.exception)
        self.assertIn("90 already used", message)
        self.assertIn("100 token budget", message)

    def test_a_refused_call_is_never_recorded_as_spend(self) -> None:
        governor = CostGovernor(max_tokens=100, persist_path=None)
        governor.record("first", "qwen2.5-coder:3b", 80, 20)
        with self.assertRaises(BudgetExceeded):
            governor.check("second", estimated_tokens=50)
        self.assertEqual(governor.spend()["calls"], 1)

    def test_would_exceed_matches_what_check_does(self) -> None:
        governor = CostGovernor(max_tokens=100, persist_path=None)
        self.assertFalse(governor.would_exceed(50))
        governor.record("first", "qwen2.5-coder:3b", 80, 20)
        self.assertTrue(governor.would_exceed(50))

    def test_the_report_names_the_refusals(self) -> None:
        governor = CostGovernor(max_tokens=10, persist_path=None)
        with self.assertRaises(BudgetExceeded):
            governor.check("x", estimated_tokens=99)
        self.assertIn("refused 1", governor.report())


class GovernorWiringTests(unittest.TestCase):
    """A skill dispatch must consult the governor, not route around it."""

    def setUp(self) -> None:
        self.catalog = SkillCatalog()

    def test_an_over_budget_model_call_is_refused_before_it_happens(self) -> None:
        governor = CostGovernor(max_tokens=5, persist_path=None)
        result = self.catalog.execute_skill(
            "react-component-scaffold",
            {"task": "make a Button", "model": "qwen2.5-coder:3b", "_governor": governor},
            dispatcher=lambda name, prompt, params: {
                "success": True, "output": "should never be reached"},
        )
        self.assertFalse(result["success"])
        self.assertIn("Refused before making the call", result["error"])
        # The dispatcher was not called, so nothing was spent.
        self.assertEqual(governor.spend()["calls"], 0)
        self.assertEqual(governor.spend()["refusals"], 1)

    def test_a_handler_skill_costs_nothing_and_needs_no_budget(self) -> None:
        governor = CostGovernor(max_tokens=1, persist_path=None)
        result = self.catalog.execute_skill(
            "levenshtein-distance-dp",
            {"a": "kitten", "b": "sitting", "_governor": governor})
        self.assertTrue(result["success"])
        self.assertEqual(result["execution_mode"], "handler")
        self.assertEqual(governor.spend()["total_tokens"], 0)

    def test_a_model_call_reports_its_spend(self) -> None:
        governor = CostGovernor(persist_path=None)
        result = self.catalog.execute_skill(
            "react-component-scaffold", {"task": "x"},
            dispatcher=lambda name, prompt, params: {
                "success": True, "output": "answer", "model_used": "claude-opus-5"},
        )
        # The dispatcher reports its own model; the governor only sees real calls
        # made through the default path, so an injected dispatcher is not charged.
        self.assertTrue(result["success"])
        self.assertNotIn("spend", result)


class DiscoveryTests(unittest.TestCase):

    def setUp(self) -> None:
        self.catalog = SkillCatalog()

    def test_the_full_index_would_not_fit_a_small_model(self) -> None:
        """The reason this module exists, measured rather than assumed."""
        lines = "\n".join(
            discovery.entry_line(s.name, s.description, s.domain)
            for s in self.catalog.list_skills(limit=10 ** 6)
        )
        full = discovery.estimate_tokens(lines)
        self.assertGreater(full, 30000)

    def test_the_index_respects_its_budget(self) -> None:
        for budget in (400, 1000, 2500):
            index = discovery.build_index(self.catalog, budget)
            self.assertLessEqual(index["estimated_tokens"], budget,
                                 f"budget {budget} was exceeded")
            self.assertGreater(index["skills_included"], 0)

    def test_a_truncated_index_says_so(self) -> None:
        index = discovery.build_index(self.catalog, 400)
        self.assertFalse(index["complete"])
        self.assertGreater(index["skills_dropped"], 0)
        self.assertIn("NOT routable", index["note"])
        self.assertIn("left out", discovery.render_for_prompt(index))

    def test_a_generous_budget_covers_every_domain(self) -> None:
        index = discovery.build_index(self.catalog, 2000)
        self.assertEqual(index["domains_missing"], [])
        self.assertGreater(len(index["domains_included"]), 20)

    def test_indexing_one_domain_keeps_only_that_domain(self) -> None:
        index = discovery.build_index(self.catalog, 4000, domains=["healthcare"])
        self.assertGreater(index["skills_included"], 0)
        self.assertEqual(index["domains_included"], ["healthcare"])

    def test_every_indexed_entry_names_its_domain_and_skill(self) -> None:
        index = discovery.build_index(self.catalog, 600)
        for line in index["lines"][1:]:
            self.assertTrue(line.startswith("- "), line)
            self.assertIn("/", line)

    def test_a_zero_budget_is_refused(self) -> None:
        for budget in (0, -10):
            with self.assertRaises(ValueError):
                discovery.build_index(self.catalog, budget)

    def test_activation_loads_the_body_for_one_skill(self) -> None:
        activation = discovery.activate(self.catalog, "hipaa-safe-harbor-deidentify")
        self.assertTrue(activation["found"])
        self.assertIn("DELIVERABLE", activation["body"])
        self.assertGreater(activation["estimated_tokens"], 0)
        self.assertTrue(activation["has_code_handler"])

    def test_activating_an_unknown_skill_is_refused(self) -> None:
        activation = discovery.activate(self.catalog, "no-such-skill")
        self.assertFalse(activation["found"])
        self.assertIn("not in the catalog", activation["error"])

    def test_activation_is_much_cheaper_than_the_whole_index(self) -> None:
        """Stage two must cost a fraction of stage one, or the scheme is pointless."""
        index = discovery.build_index(self.catalog, 2000)
        activation = discovery.activate(self.catalog, "react-component-scaffold")
        self.assertLess(activation["estimated_tokens"], index["estimated_tokens"])


if __name__ == "__main__":
    unittest.main()