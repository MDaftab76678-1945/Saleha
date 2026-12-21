"""Ground-truth tests for UnifiedDNAEnvelope reconciling all three Digital DNA schemas."""

from __future__ import annotations

import pytest

from saleha.core.enri.digital_dna import ENRIGenome
from saleha.core.identity.digital_dna import default_sections
from saleha.core.identity.unified_dna import UnifiedDNAEnvelope, UnifiedDNAManager
from saleha.core.rsi.ucis_substrate import CapabilityGene, CapabilityGenome


def _make_genesis() -> UnifiedDNAEnvelope:
    enri = ENRIGenome(
        modules=("planner", "executor", "verifier"),
        connections=(("planner", "executor"), ("executor", "verifier")),
        parameters={"max_retries": 2},
        capabilities=("code", "verify"),
        resource_limits={"vram_mb": 4096.0},
    )
    cap = CapabilityGenome(
        genome_id="cap_v0",
        generation=0,
        genes=[CapabilityGene("pos", "filter_positive", "list", "list")],
    )
    return UnifiedDNAEnvelope(
        generation=0,
        identity_sections=default_sections(),
        enri_genome=enri,
        capability_genome=cap,
        notes="genesis",
    )


def test_unified_dna_round_trip_and_tamper_detection() -> None:
    genesis = _make_genesis()
    assert genesis.verify_integrity() is True
    assert len(genesis.canonical_id) == 64

    raw = genesis.to_dict()
    reloaded = UnifiedDNAEnvelope.from_dict(raw)
    assert reloaded.canonical_id == genesis.canonical_id
    assert reloaded.capability_genome.execute([-3.0, 4.0]) == [4.0]

    # Tampering any field must fail integrity check loudly.
    tampered = genesis.to_dict()
    tampered["notes"] = "silently altered"
    with pytest.raises(ValueError, match="integrity check failed"):
        UnifiedDNAEnvelope.from_dict(tampered)


def test_unified_dna_manager_evolution_verification_and_rollback() -> None:
    genesis = _make_genesis()
    mgr = UnifiedDNAManager(genesis)

    next_cap = genesis.capability_genome.mutate_swap_op(0, "square", "cap_v1")
    cand = mgr.evolve_capability_and_param(
        new_capability=next_cap,
        enri_param_key="max_retries",
        enri_param_val=4,
        notes="square transform",
    )

    with pytest.raises(PermissionError, match="without independent verification"):
        mgr.commit(cand, independently_verified=False)

    mgr.commit(cand, independently_verified=True)
    assert mgr.active.generation == 1
    assert mgr.active.enri_genome.parameters["max_retries"] == 4
    assert mgr.active.capability_genome.execute([2.0, 3.0]) == [4.0, 9.0]

    reverted = mgr.rollback()
    assert reverted.canonical_id == genesis.canonical_id
    assert len(mgr.lineage_ids) == 1
