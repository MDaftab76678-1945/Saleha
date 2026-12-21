"""Canonical Unified Digital DNA Envelope reconciling all three DNA schemas.

Connects without breaking existing modules:
1. Identity DNA sections (`saleha/core/identity/digital_dna.py`)
2. Architecture Genome `ENRIGenome` (`saleha/core/enri/digital_dna.py`)
3. Executable safe-primitive `CapabilityGenome` (`saleha/core/rsi/ucis_substrate.py`)

Every envelope is content-addressed by canonical SHA-256 so silent mutation fails
`verify_integrity()` loudly.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from saleha.core.enri.digital_dna import ENRIGenome
from saleha.core.rsi.ucis_substrate import CapabilityGene, CapabilityGenome

UNIFIED_DNA_SCHEMA_VERSION = 1


def _canonical_digest(payload: Dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


@dataclass
class UnifiedDNAEnvelope:
    """Single content-addressed record bridging identity, architecture, and executable DNA."""

    generation: int
    identity_sections: Dict[str, Any]
    enri_genome: ENRIGenome
    capability_genome: CapabilityGenome
    parent_id: str = ""
    schema_version: int = UNIFIED_DNA_SCHEMA_VERSION
    notes: str = ""
    canonical_id: str = ""
    lineage_tags: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.canonical_id:
            self.canonical_id = self.compute_id()

    def payload_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "generation": self.generation,
            "parent_id": self.parent_id,
            "identity_sections": self.identity_sections,
            "enri_genome": {
                "modules": list(self.enri_genome.modules),
                "connections": [list(c) for c in self.enri_genome.connections],
                "parameters": self.enri_genome.parameters,
                "capabilities": list(self.enri_genome.capabilities),
                "resource_limits": self.enri_genome.resource_limits,
                "parent_hash": self.enri_genome.parent_hash,
                "version_hash": self.enri_genome.version_hash,
            },
            "capability_genome": {
                "genome_id": self.capability_genome.genome_id,
                "generation": self.capability_genome.generation,
                "parent_ids": list(self.capability_genome.parent_ids),
                "genes": [
                    {
                        "gene_id": g.gene_id,
                        "primitive_op": g.primitive_op,
                        "input_type": g.input_type,
                        "output_type": g.output_type,
                        "dependencies": list(g.dependencies),
                        "epigenetic_tags": list(g.epigenetic_tags),
                        "eval_criterion": g.eval_criterion,
                    }
                    for g in self.capability_genome.genes
                ],
            },
            "notes": self.notes,
        }

    def compute_id(self) -> str:
        return _canonical_digest(self.payload_dict())

    def verify_integrity(self) -> bool:
        """Returns False if any field was altered after canonical_id was computed."""
        return self.canonical_id == self.compute_id()

    def to_dict(self) -> Dict[str, Any]:
        data = self.payload_dict()
        data["canonical_id"] = self.canonical_id
        data["lineage_tags"] = list(self.lineage_tags)
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> UnifiedDNAEnvelope:
        enri_raw = data["enri_genome"]
        enri = ENRIGenome(
            modules=tuple(enri_raw["modules"]),
            connections=tuple((c[0], c[1]) for c in enri_raw["connections"]),
            parameters=copy.deepcopy(enri_raw.get("parameters", {})),
            capabilities=tuple(enri_raw.get("capabilities", ())),
            resource_limits=copy.deepcopy(enri_raw.get("resource_limits", {})),
            parent_hash=enri_raw.get("parent_hash", ""),
            version_hash=enri_raw.get("version_hash", ""),
        )
        cap_raw = data["capability_genome"]
        genes = [
            CapabilityGene(
                gene_id=g["gene_id"],
                primitive_op=g["primitive_op"],
                input_type=g["input_type"],
                output_type=g["output_type"],
                dependencies=tuple(g.get("dependencies", ())),
                epigenetic_tags=tuple(g.get("epigenetic_tags", ())),
                eval_criterion=g.get("eval_criterion", "non_empty_output"),
            )
            for g in cap_raw["genes"]
        ]
        cap = CapabilityGenome(
            genome_id=cap_raw["genome_id"],
            generation=cap_raw["generation"],
            genes=genes,
            parent_ids=tuple(cap_raw.get("parent_ids", ())),
        )
        env = cls(
            generation=data["generation"],
            identity_sections=copy.deepcopy(data["identity_sections"]),
            enri_genome=enri,
            capability_genome=cap,
            parent_id=data.get("parent_id", ""),
            schema_version=data.get("schema_version", UNIFIED_DNA_SCHEMA_VERSION),
            notes=data.get("notes", ""),
            canonical_id=data.get("canonical_id", ""),
            lineage_tags=list(data.get("lineage_tags", [])),
        )
        if not env.verify_integrity():
            raise ValueError("UnifiedDNAEnvelope integrity check failed: canonical_id mismatch")
        return env


class UnifiedDNAManager:
    """Manages verified promotion and rollback across unified DNA lineages."""

    def __init__(self, genesis: UnifiedDNAEnvelope) -> None:
        if not genesis.verify_integrity():
            raise ValueError("Genesis envelope failed integrity verification")
        self._lineage: List[UnifiedDNAEnvelope] = [copy.deepcopy(genesis)]

    @property
    def active(self) -> UnifiedDNAEnvelope:
        return copy.deepcopy(self._lineage[-1])

    @property
    def lineage_ids(self) -> Tuple[str, ...]:
        return tuple(e.canonical_id for e in self._lineage)

    def commit(self, candidate: UnifiedDNAEnvelope, independently_verified: bool) -> None:
        if not independently_verified:
            raise PermissionError("Cannot promote UnifiedDNAEnvelope without independent verification")
        if not candidate.verify_integrity():
            raise ValueError("Candidate envelope failed integrity verification")
        if candidate.parent_id != self._lineage[-1].canonical_id:
            raise ValueError("Candidate parent_id does not match active canonical_id")
        self._lineage.append(copy.deepcopy(candidate))

    def rollback(self) -> UnifiedDNAEnvelope:
        if len(self._lineage) <= 1:
            raise RuntimeError("Cannot rollback past genesis UnifiedDNAEnvelope")
        self._lineage.pop()
        return self.active

    def evolve_capability_and_param(
        self,
        new_capability: CapabilityGenome,
        enri_param_key: Optional[str] = None,
        enri_param_val: Any = None,
        notes: str = "",
    ) -> UnifiedDNAEnvelope:
        """Creates an uncommitted candidate envelope derived from active lineage."""
        cur = self._lineage[-1]
        params = dict(cur.enri_genome.parameters)
        if enri_param_key is not None:
            params[enri_param_key] = enri_param_val
        next_enri = ENRIGenome(
            modules=cur.enri_genome.modules,
            connections=cur.enri_genome.connections,
            parameters=params,
            capabilities=cur.enri_genome.capabilities,
            resource_limits=dict(cur.enri_genome.resource_limits),
            parent_hash=cur.enri_genome.version_hash,
        )
        return UnifiedDNAEnvelope(
            generation=cur.generation + 1,
            identity_sections=copy.deepcopy(cur.identity_sections),
            enri_genome=next_enri,
            capability_genome=copy.deepcopy(new_capability),
            parent_id=cur.canonical_id,
            notes=notes,
        )
