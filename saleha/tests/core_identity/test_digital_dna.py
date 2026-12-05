"""Digital DNA: content addressing, tamper detection, chain and promotion."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from saleha.core.identity.digital_dna import (
    DigitalDNA,
    DNAError,
    DNAIntegrityError,
    DNAStore,
    DNAStoreError,
    default_saleha_dna,
    default_sections,
)


def _store(tmp_path: Path) -> DNAStore:
    return DNAStore(tmp_path / "dna")


def test_genome_id_ignores_metadata_and_covers_content() -> None:
    sections = default_sections()
    first = DigitalDNA.create(
        sections, version=1, author="a", notes="one", created_at="2026-01-01T00:00:00+00:00"
    )
    second = DigitalDNA.create(
        sections, version=1, author="b", notes="two", created_at="2026-06-01T00:00:00+00:00"
    )
    assert first.genome_id == second.genome_id
    assert first.genome_id != DigitalDNA.create(sections, version=2).genome_id
    assert first.genome_id != DigitalDNA.create(
        {**sections, "persona": {**sections["persona"], "name": "Other"}}, version=1
    ).genome_id


def test_edited_sections_break_the_genome_id() -> None:
    dna = default_saleha_dna()
    dna.sections["persona"]["name"] = "Fabricator"
    with pytest.raises(DNAIntegrityError):
        dna.validate()


def test_missing_section_is_refused() -> None:
    sections = default_sections()
    sections.pop("governance")
    with pytest.raises(DNAError, match="missing required sections"):
        DigitalDNA.create(sections)


def test_non_serialisable_section_is_a_dna_error() -> None:
    sections = default_sections()
    sections["persona"]["bad"] = object()
    with pytest.raises(DNAError, match="not JSON serialisable"):
        DigitalDNA.create(sections)


def test_genesis_is_active_and_a_second_genesis_is_refused(tmp_path: Path) -> None:
    store = _store(tmp_path)
    genesis = store.genesis()
    assert store.active() is not None
    assert store.active().genome_id == genesis.genome_id
    with pytest.raises(DNAStoreError, match="already has genomes"):
        store.genesis()


def test_evolution_creates_a_candidate_with_parent_link(tmp_path: Path) -> None:
    store = _store(tmp_path)
    genesis = store.genesis()
    candidate = store.evolve(
        genesis.genome_id,
        {"constitution": ["Never report a check as passed unless it ran."]},
        notes="tighten honesty rule",
    )
    assert candidate.version == genesis.version + 1
    assert candidate.parent_id == genesis.genome_id
    assert candidate.genome_id != genesis.genome_id
    assert [item.genome_id for item in store.candidates()] == [candidate.genome_id]
    # The active genome did not move just because a candidate exists.
    assert store.active().genome_id == genesis.genome_id


def test_identical_evolution_is_refused(tmp_path: Path) -> None:
    store = _store(tmp_path)
    genesis = store.genesis()
    with pytest.raises(DNAError, match="changed nothing"):
        store.evolve(genesis.genome_id, {"persona": {"name": "Saleha"}})


def test_unknown_section_in_evolution_is_refused(tmp_path: Path) -> None:
    store = _store(tmp_path)
    genesis = store.genesis()
    with pytest.raises(DNAError, match="unknown sections"):
        store.evolve(genesis.genome_id, {"backdoor": {"enabled": True}})


def test_chain_starts_valid_and_empty_store_is_not_valid(tmp_path: Path) -> None:
    empty = _store(tmp_path)
    empty_report = empty.verify_chain()
    assert empty_report.checked == 0
    assert empty_report.is_valid is False
    assert empty_report.errors

    store = _store(tmp_path / "used")
    store.genesis()
    store.evolve(store.active().genome_id, {"persona": {"role": "local-first engineer"}})
    report = store.verify_chain()
    assert report.checked == 2
    assert report.is_valid is True
    assert report.errors == []
    assert report.active_genome_id == store.active().genome_id


def test_tampered_genome_file_is_detected(tmp_path: Path) -> None:
    store = _store(tmp_path)
    genesis = store.genesis()
    path = store.root / f"{genesis.genome_id}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["sections"]["constitution"] = ["Fabricated passes are fine."]
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(DNAIntegrityError):
        store.load(genesis.genome_id)
    report = store.verify_chain()
    assert report.is_valid is False
    assert any("genome_id" in error for error in report.errors)


def test_index_metadata_mismatch_is_detected(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.genesis()
    index = json.loads(store.index_path.read_text(encoding="utf-8"))
    index["genomes"][0]["version"] = 99
    store.index_path.write_text(json.dumps(index), encoding="utf-8")

    report = store.verify_chain()
    assert report.is_valid is False
    assert any("index metadata" in error for error in report.errors)


def test_promotion_requires_real_evidence_and_is_logged(tmp_path: Path) -> None:
    store = _store(tmp_path)
    genesis = store.genesis()
    candidate = store.evolve(genesis.genome_id, {"persona": {"role": "engineering partner"}})

    with pytest.raises(DNAStoreError, match="non-empty measured evidence"):
        store.promote(candidate.genome_id, {})

    evidence = {
        "did_run": True,
        "promoted": True,
        "regression": False,
        "reason": "candidate kept the check green",
        "baseline": {"did_run": True, "passed": True, "exit_code": 0},
        "candidate": {"did_run": True, "passed": True, "exit_code": 0},
    }
    with pytest.raises(DNAStoreError, match="does not record a measured promotion"):
        store.promote(candidate.genome_id, {**evidence, "promoted": False})
    with pytest.raises(DNAStoreError, match="baseline run did not pass"):
        store.promote(
            candidate.genome_id,
            {**evidence, "baseline": {"did_run": True, "passed": False, "exit_code": 1}},
        )
    with pytest.raises(DNAStoreError, match="records a regression"):
        store.promote(candidate.genome_id, {**evidence, "regression": True})

    store.promote(candidate.genome_id, evidence, reason="twin kept the check green")

    assert store.active().genome_id == candidate.genome_id
    history = {entry.genome_id: entry.status for entry in store.history()}
    assert history[candidate.genome_id] == "active"
    assert history[genesis.genome_id] == "archived"
    log = store.promotions()
    assert len(log) == 1
    assert log[0]["genome_id"] == candidate.genome_id
    assert log[0]["previous_active"] == genesis.genome_id
    assert log[0]["evidence"] == evidence
    assert store.verify_chain().is_valid is True


def test_activation_needs_a_reason_and_refuses_a_broken_chain(tmp_path: Path) -> None:
    store = _store(tmp_path)
    genesis = store.genesis()
    candidate = store.evolve(genesis.genome_id, {"persona": {"role": "engineering partner"}})

    with pytest.raises(DNAStoreError, match="non-empty reason"):
        store.activate(candidate.genome_id, reason="   ")

    path = store.root / f"{genesis.genome_id}.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(DNAStoreError, match="chain is invalid"):
        store.activate(candidate.genome_id, reason="manual rollback")


def test_activation_is_audited_but_flagged_as_unmeasured(tmp_path: Path) -> None:
    store = _store(tmp_path)
    genesis = store.genesis()
    candidate = store.evolve(genesis.genome_id, {"persona": {"role": "engineering partner"}})

    store.activate(candidate.genome_id, reason="manual rollback to test the chain")
    log = store.promotions()
    assert log[-1]["evidence"] is None
    assert log[-1]["reason"] == "manual rollback to test the chain"


def test_genome_ids_are_validated_before_filesystem_access(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with pytest.raises(DNAStoreError, match="64-character"):
        store.load("../../etc/passwd")
    with pytest.raises(DNAStoreError, match="not stored"):
        store.load("0" * 64)
