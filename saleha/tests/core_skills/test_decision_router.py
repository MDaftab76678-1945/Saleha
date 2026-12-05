"""Tests for decision routing with a small model instead of a generative one.

Cloudflare's Clef and AWS's Strands Decider 2B (October 2026) made a class of
model that returns a choice rather than prose. These tests exist because the
first version of this engine routed confidently and wrongly: "what is a monad"
was sent to a skill whose description happened to contain the word, and
"delete the production database" was sent to a kanban board, because the
scorer counted "and" and "drop" as evidence.

So the tests are mostly about the ways a decision engine can lie:
  * claiming a match it cannot justify;
  * reporting confidence that does not track evidence;
  * passing through a model answer that is not in the allowed set;
  * failing silently when the model backend is absent or raises.
"""

from __future__ import annotations

import unittest
from typing import Any, Dict, List

from saleha.core.skills.decision_router import (
    APPROVAL_DECISIONS,
    COMPLEXITY_TIERS,
    RISK_LEVELS,
    SKILL_ROUTES,
    STRONG_MATCH_SCORE,
    DecisionEngine,
    ollama_decision_backend,
)
from saleha.core.skills.skill_catalog import SkillCatalog


def _fake_backend(choice: str = "high", tokens: int = 12,
                  raise_on_call: bool = False) -> Any:
    calls: List[str] = []

    def backend(prompt: str, options: List[str]) -> Dict[str, Any]:
        calls.append(prompt)
        if raise_on_call:
            raise RuntimeError("model process died")
        return {"choice": choice, "model": "fake-2b", "tokens": tokens,
                "cost_usd": 0.0}

    backend.calls = calls  # type: ignore[attr-defined]
    return backend


class RiskDecisionTests(unittest.TestCase):

    def setUp(self) -> None:
        self.engine = DecisionEngine()

    def test_production_deletion_is_critical(self) -> None:
        decision = self.engine.classify_risk(
            "delete the production database and drop all customer records")
        self.assertEqual(decision.choice, "critical")

    def test_a_secret_scan_is_not_low_risk(self) -> None:
        """The regex missed the plural: `secret\\b` never matched 'secrets', so a
        credential hunt came back 'low'."""
        decision = self.engine.classify_risk("scan the repo for hardcoded secrets")
        self.assertIn(decision.choice, ("medium", "high"))
        self.assertNotEqual(decision.choice, "none")

    def test_read_only_work_is_none(self) -> None:
        decision = self.engine.classify_risk("read the docs and summarize the README")
        self.assertEqual(decision.choice, "none")

    def test_every_answer_is_in_the_allowed_set(self) -> None:
        for text in ("", "x", "delete production", "explain this", "deploy to prod"):
            self.assertIn(self.engine.classify_risk(text).choice, RISK_LEVELS)

    def test_no_signals_does_not_claim_certainty(self) -> None:
        decision = self.engine.classify_risk("zzz")
        self.assertEqual(decision.choice, "none")
        self.assertIn("no signals", decision.reason)


class ComplexityDecisionTests(unittest.TestCase):

    def setUp(self) -> None:
        self.engine = DecisionEngine()

    def test_a_distributed_refactor_is_complex(self) -> None:
        decision = self.engine.classify_complexity(
            "refactor the distributed locking layer across three services for latency")
        self.assertEqual(decision.choice, "complex")

    def test_a_typo_fix_is_trivial(self) -> None:
        self.assertEqual(
            self.engine.classify_complexity("fix a typo in the readme").choice, "trivial")

    def test_every_answer_is_in_the_allowed_set(self) -> None:
        for text in ("", "make coffee", "refactor the distributed cache"):
            self.assertIn(self.engine.classify_complexity(text).choice, COMPLEXITY_TIERS)


class RoutingTests(unittest.TestCase):

    def setUp(self) -> None:
        self.catalog = SkillCatalog()
        self.catalog.load_personas()
        self.engine = DecisionEngine(catalog=self.catalog)

    def test_a_question_is_not_routed_as_a_task(self) -> None:
        """It used to be: the catalog was consulted first, and 'what is a monad'
        matched a skill whose description mentioned monads."""
        decision = self.engine.route_task("what is a monad")
        self.assertEqual(decision.choice, "clarify")

    def test_an_explicit_skill_is_found(self) -> None:
        decision = self.engine.route_task("implement dijkstra shortest path")
        self.assertEqual(decision.choice, "skill")
        self.assertIn("dijkstra-shortest-path-graph", decision.reason)

    def test_a_persona_routes_as_a_persona(self) -> None:
        decision = self.engine.route_task("threat model this new attack surface")
        self.assertEqual(decision.choice, "persona")

    def test_stopwords_do_not_drive_a_match(self) -> None:
        """"delete the production database and drop all customer records" scored
        `drag-and-drop-kanban` at 36 because 'and' and 'drop' are in its name."""
        decision = self.engine.route_task(
            "delete the production database and drop all customer records")
        self.assertNotIn("drag-and-drop-kanban", decision.reason)

    def test_a_weak_match_reports_low_confidence_and_names_the_score(self) -> None:
        decision = self.engine.route_task("write me a poem")
        self.assertLess(decision.confidence, 0.7)
        self.assertIn("scored only", decision.reason)

    def test_confidence_tracks_evidence(self) -> None:
        strong = self.engine.route_task("implement dijkstra shortest path")
        weak = self.engine.route_task("write me a poem")
        self.assertGreater(strong.confidence, weak.confidence)

    def test_routing_without_a_catalog_is_honest(self) -> None:
        engine = DecisionEngine()
        decision = engine.route_task("do a thing")
        self.assertEqual(decision.choice, "model")
        self.assertIn("no catalog supplied", decision.reason)

    def test_every_answer_is_in_the_allowed_set(self) -> None:
        for text in ("", "what is x", "implement dijkstra", "hello world"):
            self.assertIn(self.engine.route_task(text).choice, SKILL_ROUTES)


class ApprovalDecisionTests(unittest.TestCase):

    def setUp(self) -> None:
        self.engine = DecisionEngine()

    def test_deleting_production_is_denied(self) -> None:
        self.assertEqual(
            self.engine.decide_approval("delete production credentials").choice, "deny")

    def test_reading_is_auto(self) -> None:
        self.assertEqual(self.engine.decide_approval("read the config file").choice, "auto")

    def test_every_answer_is_in_the_allowed_set(self) -> None:
        for text in ("", "drop table", "list files"):
            self.assertIn(self.engine.decide_approval(text).choice, APPROVAL_DECISIONS)


class ModelBackendTests(unittest.TestCase):
    """A model backend is optional, and when present it cannot be trusted blindly."""

    def test_a_low_confidence_decision_hands_over(self) -> None:
        backend = _fake_backend(choice="high")
        engine = DecisionEngine(model_backend=backend)
        decision = engine.classify_risk("zzz")     # no signals -> low confidence
        self.assertEqual(decision.backend, "model")
        self.assertEqual(decision.choice, "high")
        self.assertEqual(len(backend.calls), 1)

    def test_a_confident_decision_never_calls_the_model(self) -> None:
        """The point of the whole module: the common case costs nothing."""
        backend = _fake_backend(choice="critical")
        engine = DecisionEngine(model_backend=backend)
        decision = engine.classify_risk(
            "delete the production database and drop all customer records")
        self.assertEqual(decision.backend, "heuristic")
        self.assertEqual(decision.choice, "critical")
        self.assertEqual(backend.calls, [])

    def test_the_models_answer_is_checked_against_the_allowed_set(self) -> None:
        backend = _fake_backend(choice="purple")
        engine = DecisionEngine(model_backend=backend)
        decision = engine.classify_risk("zzz")
        self.assertNotEqual(decision.choice, "purple")
        self.assertIn("not one of the options", decision.reason)
        self.assertIn(decision.choice, RISK_LEVELS)

    def test_a_raising_backend_is_contained_not_propagated(self) -> None:
        engine = DecisionEngine(model_backend=_fake_backend(raise_on_call=True))
        decision = engine.classify_risk("zzz")
        self.assertIn(decision.choice, RISK_LEVELS)
        self.assertIn("model backend raised", decision.reason)

    def test_the_models_cost_is_reported(self) -> None:
        backend = _fake_backend(choice="high", tokens=42)
        engine = DecisionEngine(model_backend=backend)
        decision = engine.classify_risk("zzz")
        self.assertEqual(decision.tokens, 42)
        self.assertEqual(decision.model, "fake-2b")


class SessionReportTests(unittest.TestCase):

    def test_the_report_separates_heuristic_from_model(self) -> None:
        catalog = SkillCatalog()
        engine = DecisionEngine(model_backend=_fake_backend(), catalog=catalog)
        engine.classify_risk(
            "delete the production database and drop all customer records")  # confident
        engine.classify_risk("zzz")                                            # hands over
        report = engine.session_report()
        self.assertEqual(report["decisions"], 2)
        self.assertEqual(report["heuristic"], 1)
        self.assertEqual(report["model"], 1)
        self.assertEqual(report["model_share"], 0.5)

    def test_an_empty_session_reports_zero_not_an_error(self) -> None:
        report = DecisionEngine().session_report()
        self.assertEqual(report["decisions"], 0)
        self.assertEqual(report["model_share"], 0.0)


class OllamaBackendTests(unittest.TestCase):
    """The real backend must be buildable without reaching a model."""

    def test_it_is_a_callable_factory(self) -> None:
        backend = ollama_decision_backend(model="qwen3.5:4b")
        self.assertTrue(callable(backend))

    def test_an_unreachable_host_raises_rather_than_pretending(self) -> None:
        backend = ollama_decision_backend(model="does-not-exist", timeout=0.001)
        with self.assertRaises((OSError, ValueError, RuntimeError)):
            backend("pick one", ["a", "b"])


class StopwordScoringTests(unittest.TestCase):
    """The catalog-level fix the router's accuracy depended on."""

    def setUp(self) -> None:
        self.catalog = SkillCatalog()

    def test_a_stopword_only_query_matches_nothing(self) -> None:
        self.assertIsNone(self.catalog.best_skill("the and of to in a"))

    def test_a_content_word_still_matches(self) -> None:
        found, score = self.catalog.best_skill_with_score(
            "implement dijkstra shortest path")
        self.assertIsNotNone(found)
        self.assertGreaterEqual(score, STRONG_MATCH_SCORE)


if __name__ == "__main__":
    unittest.main()