"""Tests for the Deep Research Engine's evidence grounding.

The engine must distinguish "no evidence found" from "claim refuted", and it
must not count a file that merely parses as proof of a definition.
"""

from __future__ import annotations

from pathlib import Path

from saleha.core.research.deep_research_engine import (
    DeepResearchEngine,
    EvidenceItem,
    ResearchHypothesis,
)


def test_no_matching_definition_is_no_evidence_not_refutation(tmp_path: Path) -> None:
    engine = DeepResearchEngine(repo_root=tmp_path)
    report = engine.conduct_deep_research("quantum banana teleportation")

    assert report.verified_claim_count == 0
    assert report.refuted_claim_count == 0
    assert report.ungrounded_evidence_count == 0
    assert report.evidence_gathered == []
    assert all(hyp.status == "NO_EVIDENCE" for hyp in report.hypotheses)


def test_harvest_grounds_real_ast_definition(tmp_path: Path) -> None:
    source_dir = tmp_path / "saleha" / "core"
    source_dir.mkdir(parents=True)
    source = source_dir / "sample_engine.py"
    source.write_text(
        "class NeedleEngine:\n"
        "    def run(self) -> int:\n"
        "        return 1\n",
        encoding="utf-8",
    )

    engine = DeepResearchEngine(repo_root=tmp_path)
    hypothesis = ResearchHypothesis(
        id="HYP-TEST-01",
        query="Find the needle engine",
        domain="architecture",
        target_symbols=["needle"],
    )

    harvested = engine.harvest_evidence(hypothesis)
    assert len(harvested) == 1
    assert harvested[0].symbol == "NeedleEngine"
    assert harvested[0].verification_status == "GROUNDED"

    audited = engine.cross_examine_evidence(harvested)
    assert audited[0].verification_status == "VERIFIED_AST"
    assert audited[0].confidence == 0.95


def test_stale_line_number_is_ungrounded(tmp_path: Path) -> None:
    source_dir = tmp_path / "saleha" / "core"
    source_dir.mkdir(parents=True)
    source = source_dir / "sample_engine.py"
    source.write_text("def real_definition() -> int:\n    return 1\n", encoding="utf-8")

    engine = DeepResearchEngine(repo_root=tmp_path)
    evidence = EvidenceItem(
        source_file=str(source.relative_to(tmp_path)),
        line_number=99,
        symbol="real_definition",
        snippet="def real_definition() -> int:",
        verification_status="GROUNDED",
        confidence=0.5,
    )

    audited = engine.cross_examine_evidence([evidence])
    assert audited[0].verification_status == "UNGROUNDED"
    assert audited[0].confidence == 0.0


def test_missing_file_is_dead_path(tmp_path: Path) -> None:
    engine = DeepResearchEngine(repo_root=tmp_path)
    evidence = EvidenceItem(
        source_file="saleha/core/does_not_exist.py",
        line_number=1,
        symbol="ghost",
        snippet="def ghost(): ...",
        verification_status="GROUNDED",
        confidence=0.5,
    )

    audited = engine.cross_examine_evidence([evidence])
    assert audited[0].verification_status == "REFUTED_DEAD_PATH"
    assert audited[0].confidence == 0.0


def test_notebooklm_external_evidence_harvesting(tmp_path: Path) -> None:
    engine = DeepResearchEngine(repo_root=tmp_path)
    hypothesis = ResearchHypothesis(
        id="HYP-NLM-01",
        query="Explain state-space memory models",
        domain="cognitive",
        target_symbols=["mamba", "memory"],
    )

    class FakeNotebookClient:
        def is_available(self) -> bool:
            return True

        def list_notebooks(self, max_results: int = 5):
            return [{"id": "nb_test_01", "title": "Cognitive Architectures"}]

        def query(self, notebook_id: str, query_text: str):
            return {
                "answer": "State-space models like Mamba utilize continuous state transitions.",
                "citations": [{"source_id": "src_1", "title": "Mamba Paper"}],
            }

    evidence = engine.harvest_notebooklm_evidence(hypothesis, client=FakeNotebookClient())
    assert len(evidence) == 1
    assert evidence[0].source_type == "notebooklm"
    assert "Cognitive Architectures" in evidence[0].title
    assert evidence[0].confidence == 0.90
    assert "State-space models" in evidence[0].snippet


def test_web_search_evidence_harvesting(tmp_path: Path) -> None:
    engine = DeepResearchEngine(repo_root=tmp_path)
    hypothesis = ResearchHypothesis(
        id="HYP-WEB-01",
        query="Latest transformer optimizations",
        domain="architecture",
    )

    def fake_web_search(q: str):
        return [
            {
                "title": "FlashAttention-3 Paper",
                "url": "https://arxiv.org/abs/2407.08608",
                "snippet": "FlashAttention-3 accelerates FP8 attention on Hopper GPUs.",
            }
        ]

    evidence = engine.harvest_web_evidence(hypothesis, search_provider=fake_web_search)
    assert len(evidence) == 1
    assert evidence[0].source_type == "web"
    assert "FlashAttention" in evidence[0].title
    assert evidence[0].confidence == 0.80
    assert evidence[0].source_identifier == "https://arxiv.org/abs/2407.08608"


def test_deep_research_synthesis_includes_external_sources(tmp_path: Path) -> None:
    engine = DeepResearchEngine(repo_root=tmp_path)

    class FakeClient:
        def is_available(self) -> bool:
            return True

        def list_notebooks(self, max_results: int = 5):
            return [{"id": "nb_ext", "title": "AI Frontier"}]

        def query(self, notebook_id: str, query_text: str):
            return {"answer": "Autonomous AI systems benefit from dual-process deliberative reasoning."}

    report = engine.conduct_deep_research(
        "deliberative reasoning",
        include_external=True,
        notebooklm_client=FakeClient(),
    )
    assert len(report.external_evidence) > 0
    assert "## 4. Grounded External Knowledge & Literature Sources" in report.synthesis_markdown
    assert any(hyp.status == "SUPPORTED" for hyp in report.hypotheses)
