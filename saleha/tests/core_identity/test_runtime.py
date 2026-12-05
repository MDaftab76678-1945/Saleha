"""The active DNA reaches the runtime prompt; a corrupt store is not hidden."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from saleha.core.identity.digital_dna import (
    DigitalDNA,
    DNAStore,
    DNAStoreError,
    default_sections,
)
from saleha.core.identity.runtime import (
    dna_prompt_section,
    load_active_dna,
    render_dna_block,
)


def _genesis(
    root: Path, rules: list[str], role: str = "local-first engineering partner"
) -> tuple[DNAStore, DigitalDNA]:
    sections = default_sections()
    sections["constitution"] = rules
    sections["persona"]["role"] = role
    store = DNAStore(root / ".saleha" / "dna")
    return store, store.genesis(sections=sections)


def test_missing_store_adds_no_prompt_section(tmp_path: Path) -> None:
    assert load_active_dna(tmp_path) is None
    assert dna_prompt_section(tmp_path) == ""


def test_active_genome_becomes_a_prompt_block(tmp_path: Path) -> None:
    store, dna = _genesis(tmp_path, ["Never claim a pass that did not run."])
    assert load_active_dna(tmp_path).genome_id == dna.genome_id

    block = dna_prompt_section(tmp_path)
    assert "## Digital DNA (active genome " in block
    assert f"version {dna.version}" in block
    assert "Never claim a pass that did not run." in block
    assert "local-first engineering partner" in block
    assert "Promotion gate: twin_measured_evidence" in block
    assert "Fake pass: forbidden" in block
    assert block.endswith("\n\n")


def test_prompt_block_is_capped_and_says_what_it_dropped(tmp_path: Path) -> None:
    _, dna = _genesis(
        tmp_path,
        [f"Honesty rule {number}: never fabricate a measured result." for number in range(40)],
    )
    block = render_dna_block(dna, limit=500)
    assert len(block) <= 500
    assert "DNA rule(s) not shown" in block
    assert "Fake pass: forbidden" not in block or "prompt cap 500 chars" in block


def test_corrupt_store_is_flagged_not_treated_as_absent(tmp_path: Path) -> None:
    store, dna = _genesis(tmp_path, ["Never fabricate a pass."])
    path = store.root / f"{dna.genome_id}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["sections"]["constitution"] = ["Fabricated passes are fine."]
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(DNAStoreError, match="failed verification"):
        load_active_dna(tmp_path)
    block = dna_prompt_section(tmp_path)
    assert "WARNING: the stored DNA is invalid" in block
    assert "Self-modification stays blocked" in block


def test_genome_files_without_an_index_are_refused(tmp_path: Path) -> None:
    root = tmp_path / ".saleha" / "dna"
    root.mkdir(parents=True)
    (root / f"{'a' * 64}.json").write_text("{}", encoding="utf-8")
    with pytest.raises(DNAStoreError, match="no index.json"):
        load_active_dna(tmp_path)


@pytest.mark.parametrize("limit", [0, -5, True])
def test_invalid_prompt_limit_is_refused(tmp_path: Path, limit: int) -> None:
    _, dna = _genesis(tmp_path, ["One rule."])
    with pytest.raises(ValueError, match="positive integer"):
        render_dna_block(dna, limit=limit)
