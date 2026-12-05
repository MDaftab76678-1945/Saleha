"""Saleha Core: Digital DNA -- the versioned, content-addressed identity genome.

A genome is pure JSON data. Its id is the SHA-256 of the canonical identity
payload (schema version, version, parent id, sections), so any edit that is not
written as a new genome changes the recomputed id and is refused.

Nothing here claims a genome is better, active, or proven because it exists.
Evolution creates a candidate. Only a measured Digital Twin run can promote it,
and every promotion is an explicit, auditable status change.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

SCHEMA_VERSION = 1
REQUIRED_SECTIONS = ("constitution", "persona", "models", "tools", "memory", "governance")
STATUS_ACTIVE = "active"
STATUS_CANDIDATE = "candidate"
STATUS_ARCHIVED = "archived"
VALID_STATUSES = (STATUS_ACTIVE, STATUS_CANDIDATE, STATUS_ARCHIVED)
DEFAULT_STORE_ROOT = Path(".saleha/dna")

_GENOME_ID_RE = re.compile(r"^[0-9a-f]{64}$")
_DNA_FIELDS = (
    "schema_version",
    "genome_id",
    "version",
    "parent_id",
    "created_at",
    "author",
    "notes",
    "sections",
)


class DNAError(ValueError):
    """Base class for Digital DNA errors."""


class DNAIntegrityError(DNAError):
    """The stored bytes do not match the genome id they claim."""


class DNAStoreError(DNAError):
    """The DNA store is missing, corrupt, or refused an operation."""


def _canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _is_hex_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_GENOME_ID_RE.match(value))


def _merge_patch(target: Any, patch: Any) -> Any:
    """RFC 7386 style merge: dicts merge, lists/scalars replace, null deletes."""
    if isinstance(patch, Mapping):
        result: Dict[str, Any] = copy.deepcopy(dict(target)) if isinstance(target, Mapping) else {}
        for key, value in patch.items():
            if value is None:
                result.pop(key, None)
            else:
                result[key] = _merge_patch(result.get(key), value)
        return result
    return copy.deepcopy(patch)


def default_sections() -> Dict[str, Any]:
    """The genesis identity of Saleha. Pure data, no measured claims."""
    return {
        "constitution": [
            "Never report a check as passed unless that check actually ran and returned success.",
            "When a verifier cannot run, fail closed and say so; never substitute a reassuring default.",
            "Local-first: a cloud provider is used only when the user explicitly names a cloud model.",
            "Privacy: source, memory and prompts stay on the user's machine unless the user opts in.",
            "Every self-modification must be tested in an isolated twin and promoted only on measured evidence.",
            "Code, comments, docstrings and log strings are English; user-facing replies follow the user's language.",
        ],
        "persona": {
            "name": "Saleha",
            "role": "local-first multi-agent engineering assistant",
            "reply_language": "user",
            "code_language": "en",
        },
        "models": {
            "default_provider": "ollama",
            "cloud_requires_explicit_model": True,
            "local_only_env": "SALEHA_LOCAL_ONLY",
        },
        "tools": {
            "default_policy": "least_privilege",
            "untrusted_code": "sandbox",
            "network": "deny_by_default",
        },
        "memory": {
            "format": "compact_text",
            "vectors": "rebuilt",
            "atomic_writes": True,
        },
        "governance": {
            "promotion": "twin_measured_evidence",
            "rollback": "versioned_dna",
            "fake_pass": "forbidden",
        },
    }


def _compute_genome_id(
    sections: Mapping[str, Any],
    version: int,
    parent_id: Optional[str],
    schema_version: int = SCHEMA_VERSION,
) -> str:
    payload = {
        "schema_version": schema_version,
        "version": version,
        "parent_id": parent_id,
        "sections": sections,
    }
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class DigitalDNA:
    """A content-addressed identity genome.

    Immutable by convention: the dataclass cannot rebind fields, and any
    mutation of ``sections`` is caught because :meth:`validate` re-derives the
    genome id from the current content and refuses a mismatch. Every
    persistence and twin path calls ``validate`` first.
    """

    genome_id: str
    version: int
    parent_id: Optional[str]
    created_at: str
    author: str
    notes: str
    sections: Dict[str, Any]
    schema_version: int = SCHEMA_VERSION

    @classmethod
    def create(
        cls,
        sections: Mapping[str, Any],
        version: int = 1,
        parent_id: Optional[str] = None,
        author: str = "saleha",
        notes: str = "",
        created_at: Optional[str] = None,
        schema_version: int = SCHEMA_VERSION,
    ) -> "DigitalDNA":
        body = copy.deepcopy(dict(sections))
        try:
            genome_id = _compute_genome_id(body, version, parent_id, schema_version)
        except (TypeError, ValueError) as exc:
            raise DNAError(f"DNA sections are not JSON serialisable: {exc}") from exc
        dna = cls(
            genome_id=genome_id,
            version=version,
            parent_id=parent_id,
            created_at=created_at or _utc_now(),
            author=author,
            notes=notes,
            sections=body,
            schema_version=schema_version,
        )
        dna.validate()
        return dna

    def identity_payload(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "version": self.version,
            "parent_id": self.parent_id,
            "sections": self.sections,
        }

    def recomputed_id(self) -> str:
        return hashlib.sha256(_canonical_json(self.identity_payload()).encode("utf-8")).hexdigest()

    def validate(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise DNAError(
                f"unsupported DNA schema version {self.schema_version}; expected {SCHEMA_VERSION}"
            )
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version < 1:
            raise DNAError(f"DNA version must be an integer >= 1, got {self.version!r}")
        if self.parent_id is not None and not _is_hex_id(self.parent_id):
            raise DNAError("DNA parent_id must be None or a 64-character lowercase hex id")
        if not _is_hex_id(self.genome_id):
            raise DNAError("DNA genome_id must be a 64-character lowercase hex id")
        if not isinstance(self.sections, dict):
            raise DNAError("DNA sections must be a mapping")
        missing = [name for name in REQUIRED_SECTIONS if name not in self.sections]
        if missing:
            raise DNAError(f"DNA is missing required sections: {', '.join(missing)}")
        extra = [name for name in self.sections if name not in REQUIRED_SECTIONS]
        if extra:
            raise DNAError(f"DNA has unknown sections: {', '.join(sorted(extra))}")
        for name in ("persona", "models", "tools", "memory", "governance"):
            if not isinstance(self.sections[name], dict):
                raise DNAError(f"DNA section '{name}' must be a mapping")
        constitution = self.sections["constitution"]
        if not isinstance(constitution, list) or not constitution:
            raise DNAError("DNA constitution must be a non-empty list of rules")
        if any(not isinstance(rule, str) or not rule.strip() for rule in constitution):
            raise DNAError("Every DNA constitution rule must be a non-empty string")
        persona_name = self.sections["persona"].get("name")
        if not isinstance(persona_name, str) or not persona_name.strip():
            raise DNAError("DNA persona.name must be a non-empty string")
        try:
            _canonical_json(self.sections)
        except (TypeError, ValueError) as exc:
            raise DNAError(f"DNA sections are not JSON serialisable: {exc}") from exc
        if self.recomputed_id() != self.genome_id:
            raise DNAIntegrityError(
                "DNA content does not match its genome_id; the genome was edited or corrupted"
            )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "genome_id": self.genome_id,
            "version": self.version,
            "parent_id": self.parent_id,
            "created_at": self.created_at,
            "author": self.author,
            "notes": self.notes,
            "sections": copy.deepcopy(self.sections),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DigitalDNA":
        if not isinstance(data, Mapping):
            raise DNAStoreError("DNA record must be a mapping")
        missing = [name for name in _DNA_FIELDS if name not in data]
        if missing:
            raise DNAStoreError(f"DNA record is missing fields: {', '.join(missing)}")
        extra = [name for name in data if name not in _DNA_FIELDS]
        if extra:
            raise DNAStoreError(f"DNA record has unknown fields: {', '.join(sorted(extra))}")
        dna = cls(
            genome_id=data["genome_id"],
            version=data["version"],
            parent_id=data["parent_id"],
            created_at=data["created_at"],
            author=data["author"],
            notes=data["notes"],
            sections=copy.deepcopy(data["sections"]),
            schema_version=data["schema_version"],
        )
        if not isinstance(dna.created_at, str) or not dna.created_at:
            raise DNAStoreError("DNA created_at must be a non-empty string")
        if not isinstance(dna.author, str):
            raise DNAStoreError("DNA author must be a string")
        if not isinstance(dna.notes, str):
            raise DNAStoreError("DNA notes must be a string")
        dna.validate()
        return dna

    def changed_sections(self, other: "DigitalDNA") -> List[str]:
        return [
            name
            for name in REQUIRED_SECTIONS
            if self.sections.get(name) != other.sections.get(name)
        ]

    def evolve(
        self,
        changes: Mapping[str, Any],
        version: int,
        author: str = "saleha",
        notes: str = "",
    ) -> "DigitalDNA":
        if not isinstance(changes, Mapping):
            raise DNAError("DNA evolution changes must be a mapping of section names")
        unknown = [name for name in changes if name not in REQUIRED_SECTIONS]
        if unknown:
            raise DNAError(f"DNA evolution targets unknown sections: {', '.join(sorted(unknown))}")
        if not changes:
            raise DNAError("DNA evolution requires at least one change")
        merged = _merge_patch(self.sections, changes)
        if not isinstance(merged, dict):
            raise DNAError("DNA evolution produced a non-mapping genome")
        candidate = DigitalDNA.create(
            merged,
            version=version,
            parent_id=self.genome_id,
            author=author,
            notes=notes,
        )
        if candidate.sections == self.sections:
            raise DNAError("DNA evolution changed nothing; refusing an identical candidate")
        return candidate


def default_saleha_dna(
    author: str = "saleha",
    notes: str = "genesis",
    created_at: Optional[str] = None,
) -> DigitalDNA:
    return DigitalDNA.create(
        default_sections(),
        version=1,
        parent_id=None,
        author=author,
        notes=notes,
        created_at=created_at,
    )


@dataclass(frozen=True)
class DNAIndexEntry:
    genome_id: str
    version: int
    parent_id: Optional[str]
    created_at: str
    author: str
    notes: str
    status: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "genome_id": self.genome_id,
            "version": self.version,
            "parent_id": self.parent_id,
            "created_at": self.created_at,
            "author": self.author,
            "notes": self.notes,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DNAIndexEntry":
        required = ("genome_id", "version", "parent_id", "created_at", "author", "notes", "status")
        missing = [name for name in required if name not in data]
        if missing:
            raise DNAStoreError(f"DNA index entry is missing fields: {', '.join(missing)}")
        status = data["status"]
        if status not in VALID_STATUSES:
            raise DNAStoreError(f"DNA index entry has invalid status {status!r}")
        if not _is_hex_id(data["genome_id"]):
            raise DNAStoreError("DNA index entry has an invalid genome_id")
        parent_id = data["parent_id"]
        if parent_id is not None and not _is_hex_id(parent_id):
            raise DNAStoreError("DNA index entry has an invalid parent_id")
        if isinstance(data["version"], bool) or not isinstance(data["version"], int) or data["version"] < 1:
            raise DNAStoreError("DNA index entry has an invalid version")
        if not isinstance(data["created_at"], str) or not data["created_at"]:
            raise DNAStoreError("DNA index entry has an invalid created_at")
        if not isinstance(data["author"], str) or not isinstance(data["notes"], str):
            raise DNAStoreError("DNA index entry author/notes must be strings")
        return cls(
            genome_id=data["genome_id"],
            version=data["version"],
            parent_id=parent_id,
            created_at=data["created_at"],
            author=data["author"],
            notes=data["notes"],
            status=status,
        )


@dataclass(frozen=True)
class DNAChainReport:
    checked: int
    is_valid: bool
    errors: List[str]
    active_genome_id: Optional[str]

    def as_dict(self) -> Dict[str, Any]:
        return {
            "checked": self.checked,
            "is_valid": self.is_valid,
            "errors": list(self.errors),
            "active_genome_id": self.active_genome_id,
        }


class DNAStore:
    """Append-only, content-addressed genome store with an auditable index.

    The in-process lock serialises threads in one interpreter. It does not
    coordinate separate OS processes: run one DNA writer per store.
    """

    def __init__(self, root: Path | str = DEFAULT_STORE_ROOT):
        self.root = Path(root)
        self.index_path = self.root / "index.json"
        self.promotions_path = self.root / "promotions.json"
        self._lock = threading.RLock()

    # -- filesystem primitives ---------------------------------------------

    def _genome_path(self, genome_id: str) -> Path:
        return self.root / f"{genome_id}.json"

    @staticmethod
    def _atomic_write(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temp_name = tempfile.mkstemp(
            prefix=f"{path.name}.", suffix=".tmp", dir=str(path.parent)
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        except BaseException:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise

    def _read_index(self) -> Dict[str, Any]:
        if not self.index_path.exists():
            return {"schema_version": SCHEMA_VERSION, "genomes": []}
        try:
            raw = self.index_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise DNAStoreError(f"cannot read DNA index: {exc}") from exc
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise DNAStoreError(f"DNA index is not valid JSON: {exc}") from exc
        if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
            raise DNAStoreError("DNA index has an unsupported schema version")
        genomes = data.get("genomes")
        if not isinstance(genomes, list):
            raise DNAStoreError("DNA index 'genomes' must be a list")
        seen = set()
        for entry in genomes:
            parsed = DNAIndexEntry.from_dict(entry)
            if parsed.genome_id in seen:
                raise DNAStoreError(f"DNA index lists genome {parsed.genome_id} twice")
            seen.add(parsed.genome_id)
        return data

    def _write_index(self, index: Mapping[str, Any]) -> None:
        payload = {
            "schema_version": SCHEMA_VERSION,
            "genomes": sorted(
                index["genomes"],
                key=lambda entry: (entry["version"], entry["created_at"], entry["genome_id"]),
            ),
        }
        self._atomic_write(self.index_path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")

    def _read_promotions(self) -> Dict[str, Any]:
        if not self.promotions_path.exists():
            return {"schema_version": SCHEMA_VERSION, "promotions": []}
        try:
            raw = self.promotions_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise DNAStoreError(f"cannot read the promotion log: {exc}") from exc
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise DNAStoreError(f"the promotion log is not valid JSON: {exc}") from exc
        if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
            raise DNAStoreError("the promotion log has an unsupported schema version")
        promotions = data.get("promotions")
        if not isinstance(promotions, list):
            raise DNAStoreError("the promotion log 'promotions' field must be a list")
        return data

    def _append_promotion(self, record: Mapping[str, Any]) -> None:
        log = self._read_promotions()
        log["promotions"].append(dict(record))
        payload = {"schema_version": SCHEMA_VERSION, "promotions": log["promotions"]}
        self._atomic_write(
            self.promotions_path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        )

    # -- public API ---------------------------------------------------------

    def save(self, dna: DigitalDNA, status: str = STATUS_CANDIDATE) -> DigitalDNA:
        if status not in VALID_STATUSES:
            raise DNAStoreError(f"invalid DNA status {status!r}")
        dna.validate()
        with self._lock:
            path = self._genome_path(dna.genome_id)
            if path.exists():
                existing = self.load(dna.genome_id)
                if existing.to_dict() != dna.to_dict():
                    raise DNAIntegrityError(
                        f"genome {dna.genome_id} already exists with different metadata"
                    )
            else:
                self._atomic_write(
                    path,
                    json.dumps(dna.to_dict(), indent=2, ensure_ascii=False) + "\n",
                )

            index = self._read_index()
            entries = index["genomes"]
            existing_entry = next(
                (entry for entry in entries if entry["genome_id"] == dna.genome_id), None
            )
            if existing_entry is None:
                entries.append(
                    DNAIndexEntry(
                        genome_id=dna.genome_id,
                        version=dna.version,
                        parent_id=dna.parent_id,
                        created_at=dna.created_at,
                        author=dna.author,
                        notes=dna.notes,
                        status=status,
                    ).to_dict()
                )
                self._write_index(index)
            return dna

    def genesis(
        self,
        sections: Optional[Mapping[str, Any]] = None,
        author: str = "saleha",
        notes: str = "genesis",
    ) -> DigitalDNA:
        with self._lock:
            index = self._read_index()
            if index["genomes"]:
                raise DNAStoreError("DNA store already has genomes; use evolve instead of genesis")
            dna = (
                default_saleha_dna(author=author, notes=notes)
                if sections is None
                else DigitalDNA.create(
                    sections,
                    version=1,
                    parent_id=None,
                    author=author,
                    notes=notes,
                )
            )
            return self.save(dna, status=STATUS_ACTIVE)

    def load(self, genome_id: str) -> DigitalDNA:
        if not _is_hex_id(genome_id):
            raise DNAStoreError("genome_id must be a 64-character lowercase hex id")
        path = self._genome_path(genome_id)
        if not path.exists():
            raise DNAStoreError(f"genome {genome_id} is not stored")
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise DNAStoreError(f"cannot read genome {genome_id}: {exc}") from exc
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise DNAIntegrityError(f"genome {genome_id} is not valid JSON: {exc}") from exc
        dna = DigitalDNA.from_dict(data)
        if dna.genome_id != genome_id:
            raise DNAIntegrityError(
                f"genome file {path.name} contains a different genome id"
            )
        return dna

    def history(self) -> List[DNAIndexEntry]:
        with self._lock:
            index = self._read_index()
            return [
                DNAIndexEntry.from_dict(entry)
                for entry in sorted(
                    index["genomes"],
                    key=lambda entry: (entry["version"], entry["created_at"], entry["genome_id"]),
                )
            ]

    def latest(self) -> Optional[DigitalDNA]:
        entries = self.history()
        if not entries:
            return None
        return self.load(entries[-1].genome_id)

    def active(self) -> Optional[DigitalDNA]:
        entries = [entry for entry in self.history() if entry.status == STATUS_ACTIVE]
        if not entries:
            return None
        if len(entries) > 1:
            raise DNAStoreError("DNA store has more than one active genome")
        return self.load(entries[0].genome_id)

    def candidates(self) -> List[DigitalDNA]:
        return [
            self.load(entry.genome_id)
            for entry in self.history()
            if entry.status == STATUS_CANDIDATE
        ]

    def evolve(
        self,
        parent_id: str,
        changes: Mapping[str, Any],
        author: str = "saleha",
        notes: str = "",
    ) -> DigitalDNA:
        with self._lock:
            parent = self.load(parent_id)
            entries = self.history()
            version = max((entry.version for entry in entries), default=0) + 1
            candidate = parent.evolve(
                changes,
                version=version,
                author=author,
                notes=notes,
            )
            return self.save(candidate, status=STATUS_CANDIDATE)

    def activate(
        self,
        genome_id: str,
        author: str = "saleha",
        reason: str = "manual activation",
    ) -> DigitalDNA:
        """Switch the active genome without twin evidence (rollback / manual step).

        Every switch is recorded in ``promotions.json``. A promotion backed by a
        measured twin run should use :meth:`promote` instead, which refuses to
        move without evidence.
        """
        if not isinstance(reason, str) or not reason.strip():
            raise DNAStoreError("activation requires a non-empty reason")
        return self._switch_active(genome_id, author=author, reason=reason, evidence=None)

    def promote(
        self,
        genome_id: str,
        evidence: Mapping[str, Any],
        author: str = "saleha",
        reason: str = "candidate promoted after a measured twin comparison",
    ) -> DigitalDNA:
        """Activate a candidate only with measured twin-comparison evidence.

        The evidence must have the shape produced by
        ``TwinComparison.as_dict()``: the twin ran, it measured a promotion,
        and both the baseline and candidate observations ran and passed with
        exit code 0. A hand-written claim does not satisfy this shape, and an
        empty record is refused outright.
        """
        reason = self._validate_promotion_evidence(evidence, reason)
        try:
            serialised = json.dumps(evidence, sort_keys=True)
        except (TypeError, ValueError) as exc:
            raise DNAStoreError(f"promotion evidence is not JSON serialisable: {exc}") from exc
        return self._switch_active(
            genome_id,
            author=author,
            reason=reason,
            evidence=json.loads(serialised),
        )

    @staticmethod
    def _validate_promotion_evidence(evidence: Mapping[str, Any], reason: str) -> str:
        if not isinstance(evidence, Mapping) or not evidence:
            raise DNAStoreError(
                "promotion requires a non-empty measured evidence record; refusing a vacuous promotion"
            )
        if not isinstance(reason, str) or not reason.strip():
            raise DNAStoreError("promotion requires a non-empty reason")
        if evidence.get("did_run") is not True:
            raise DNAStoreError("promotion evidence must show a twin comparison that did run")
        if evidence.get("promoted") is not True:
            raise DNAStoreError("promotion evidence does not record a measured promotion")
        if evidence.get("regression") is True:
            raise DNAStoreError("promotion evidence records a regression; refusing to promote")
        for side in ("baseline", "candidate"):
            observation = evidence.get(side)
            if not isinstance(observation, Mapping):
                raise DNAStoreError(
                    f"promotion evidence is missing the {side} twin observation"
                )
            if observation.get("did_run") is not True:
                raise DNAStoreError(f"promotion evidence says the {side} run did not run")
            if observation.get("passed") is not True:
                raise DNAStoreError(f"promotion evidence says the {side} run did not pass")
            exit_code = observation.get("exit_code")
            if isinstance(exit_code, bool) or exit_code != 0:
                raise DNAStoreError(
                    f"promotion evidence has a non-zero or missing {side} exit code"
                )
        return reason

    def promotions(self) -> List[Dict[str, Any]]:
        """The append-only record of every active-genome switch."""
        with self._lock:
            return copy.deepcopy(self._read_promotions()["promotions"])

    def _switch_active(
        self,
        genome_id: str,
        *,
        author: str,
        reason: str,
        evidence: Optional[Mapping[str, Any]],
    ) -> DigitalDNA:
        with self._lock:
            if not isinstance(author, str) or not author.strip():
                raise DNAStoreError("a genome switch requires a non-empty author")
            dna = self.load(genome_id)
            index = self._read_index()
            entries = index["genomes"]
            target = next((e for e in entries if e["genome_id"] == genome_id), None)
            if target is None:
                raise DNAStoreError(f"genome {genome_id} is not in the DNA index")
            if target["status"] == STATUS_ACTIVE:
                raise DNAStoreError(f"genome {genome_id} is already active")
            report = self.verify_chain()
            if not report.is_valid:
                raise DNAStoreError(
                    "refusing to switch the active genome while the DNA chain is invalid: "
                    + "; ".join(report.errors)
                )
            previous = report.active_genome_id
            for entry in entries:
                if entry["status"] == STATUS_ACTIVE:
                    entry["status"] = STATUS_ARCHIVED
            target["status"] = STATUS_ACTIVE
            self._write_index(index)
            self._append_promotion(
                {
                    "genome_id": genome_id,
                    "previous_active": previous,
                    "author": author,
                    "reason": reason,
                    "evidence": dict(evidence) if evidence is not None else None,
                    "recorded_at": _utc_now(),
                }
            )
            return dna

    def verify_chain(self) -> DNAChainReport:
        with self._lock:
            try:
                entries = self.history()
            except DNAError as exc:
                return DNAChainReport(checked=0, is_valid=False, errors=[str(exc)], active_genome_id=None)
            if not entries:
                return DNAChainReport(
                    checked=0,
                    is_valid=False,
                    errors=["no genomes stored; nothing was verified"],
                    active_genome_id=None,
                )

            errors: List[str] = []
            by_id: Dict[str, DigitalDNA] = {}
            entry_by_id: Dict[str, DNAIndexEntry] = {}
            for entry in entries:
                if entry.genome_id in entry_by_id:
                    errors.append(f"duplicate index entry for {entry.genome_id}")
                    continue
                entry_by_id[entry.genome_id] = entry
                try:
                    dna = self.load(entry.genome_id)
                except DNAError as exc:
                    errors.append(f"{entry.genome_id}: {exc}")
                    continue
                if (
                    dna.version != entry.version
                    or dna.parent_id != entry.parent_id
                    or dna.created_at != entry.created_at
                    or dna.author != entry.author
                    or dna.notes != entry.notes
                ):
                    errors.append(
                        f"{entry.genome_id}: index metadata does not match the genome file"
                    )
                    continue
                by_id[entry.genome_id] = dna

            genesis = [entry for entry in entries if entry.parent_id is None]
            if len(genesis) != 1:
                errors.append(f"expected exactly one genesis genome, found {len(genesis)}")

            for entry in entries:
                if entry.parent_id is None:
                    continue
                parent = by_id.get(entry.parent_id)
                if parent is None:
                    errors.append(
                        f"{entry.genome_id}: parent {entry.parent_id} is missing or invalid"
                    )
                elif parent.version >= entry.version:
                    errors.append(
                        f"{entry.genome_id}: parent version {parent.version} is not older than child version {entry.version}"
                    )

                seen = {entry.genome_id}
                current = entry
                while current.parent_id is not None:
                    if current.parent_id in seen:
                        errors.append(f"{entry.genome_id}: parent chain contains a cycle")
                        break
                    seen.add(current.parent_id)
                    current = entry_by_id.get(current.parent_id)
                    if current is None:
                        break

            active = [entry for entry in entries if entry.status == STATUS_ACTIVE]
            if len(active) != 1:
                errors.append(f"expected exactly one active genome, found {len(active)}")

            checked = len(by_id)
            is_valid = checked == len(entries) and not errors and checked > 0
            return DNAChainReport(
                checked=checked,
                is_valid=is_valid,
                errors=errors,
                active_genome_id=active[0].genome_id if len(active) == 1 else None,
            )
