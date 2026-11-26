"""Tests for ENRI externalized knowledge grounding, test-time search, and compounding."""

from __future__ import annotations

from pathlib import Path

from saleha.core.enri import ENRISimulator
from saleha.core.enri.knowledge_engine import ENRIKnowledgeEngine
from saleha.core.memory.hdc_memory import HDCMemoryStore


def test_external_knowledge_and_search_compounding(tmp_path: Path) -> None:
    sim = ENRISimulator()
    hdc = HDCMemoryStore(storage_path=tmp_path / "hdc.json")
    ke = ENRIKnowledgeEngine(
        hdc=hdc,
        topology=sim.topology,
        resources=sim.resources,
        repo_root=Path("."),
    )

    # 1. Externalized language semantics retrieved without any LLM call
    ctx = ke.ground_external_knowledge("fix rust ownership borrow checker bug")
    assert "Rust" in ctx.language_brief or "rust" in ctx.language_brief.lower()

    # 2. First solve: weak single-shot candidate[0] fails, search finds candidate[2]
    first = ke.search_and_verify(
        goal="fix rust borrow checker loop",
        candidates=["bad_1", "bad_2", "use_iter_mut_or_index"],
        verifier=lambda c: c == "use_iter_mut_or_index",
    )
    assert first.solved is True
    assert first.attempts == 3
    assert first.compounded is True
    assert first.recalled_from_hdc is False

    # 3. Second solve: recalled from HDC memory in 0 search attempts
    second = ke.search_and_verify(
        goal="fix rust borrow checker loop",
        candidates=["bad_1", "bad_2", "use_iter_mut_or_index"],
        verifier=lambda c: c == "use_iter_mut_or_index",
    )
    assert second.solved is True
    assert second.attempts == 0
    assert second.recalled_from_hdc is True
