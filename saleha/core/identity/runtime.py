"""Bind the active Digital DNA to the runtime, so identity changes behaviour.

Without this module the genome is only a file. Here the active genome becomes
a compact prompt section: who Saleha is, the rules it must not break, and the
promotion gate it must respect. A missing store adds nothing; a corrupt store
is never silently ignored -- the section says the DNA is invalid and must not
be trusted.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from saleha.core.identity.digital_dna import (
    DEFAULT_STORE_ROOT,
    DigitalDNA,
    DNAError,
    DNAStore,
    DNAStoreError,
)

DEFAULT_DNA_CHARS = 1200


def load_active_dna(
    root_dir: Path | str = ".",
    store_root: Optional[Path | str] = None,
) -> Optional[DigitalDNA]:
    """The verified active genome, or None when no DNA store exists.

    Raises :class:`DNAError` when the store exists but its chain does not
    verify. An unverified identity must never be treated as absent.
    """
    base = Path(root_dir)
    store_path = Path(store_root) if store_root is not None else base / DEFAULT_STORE_ROOT
    if not store_path.exists():
        return None
    store = DNAStore(store_path)
    if not store.index_path.exists():
        if not store.root.exists() or not any(store.root.glob("*.json")):
            return None
        raise DNAStoreError(
            f"DNA store at {store_path} has genome files but no index.json; refusing to guess"
        )
    report = store.verify_chain()
    if not report.is_valid:
        raise DNAStoreError(
            "DNA chain failed verification: " + ("; ".join(report.errors) or "unknown reason")
        )
    dna = store.active()
    if dna is None:
        raise DNAStoreError("the DNA store verifies but reports no active genome")
    return dna


def render_dna_block(dna: DigitalDNA, limit: int = DEFAULT_DNA_CHARS) -> str:
    """A capped prompt block: persona, constitution rules, promotion gate."""
    if isinstance(limit, bool) or limit <= 0:
        raise ValueError("limit must be a positive integer")
    persona = dna.sections.get("persona", {})
    governance = dna.sections.get("governance", {})
    rules = [str(rule) for rule in dna.sections.get("constitution", [])]
    header = [
        f"## Digital DNA (active genome {dna.genome_id[:12]}, version {dna.version})",
        f"Role: {persona.get('name', 'Saleha')} -- {persona.get('role', 'engineering assistant')}",
        "Constitution:",
    ]
    rule_lines = [f"- {rule}" for rule in rules]
    tail = [
        f"Promotion gate: {governance.get('promotion', 'twin_measured_evidence')}",
        f"Fake pass: {governance.get('fake_pass', 'forbidden')}",
    ]
    if len("\n".join(header + rule_lines + tail)) <= limit:
        return "\n".join(header + rule_lines + tail)

    kept: List[str] = []
    for line in rule_lines:
        candidate = header + kept + [line]
        note = f"...[{len(rule_lines) - len(kept) - 1} DNA rule(s) not shown; prompt cap {limit} chars]"
        if len("\n".join(candidate + [note] + tail)) > limit:
            break
        kept.append(line)
    note = f"...[{len(rule_lines) - len(kept)} DNA rule(s) not shown; prompt cap {limit} chars]"
    lines = header + kept
    if len("\n".join(lines + [note] + tail)) <= limit:
        return "\n".join(lines + [note] + tail)
    if len("\n".join(lines + [note])) <= limit:
        return "\n".join(lines + [note])
    return "\n".join(header + [note])[:limit]


def dna_prompt_section(
    root_dir: Path | str = ".",
    limit: int = DEFAULT_DNA_CHARS,
    store_root: Optional[Path | str] = None,
) -> str:
    """The prompt section for the active genome, safe to concatenate."""
    try:
        dna = load_active_dna(root_dir, store_root=store_root)
    except DNAError as exc:
        return (
            "## Digital DNA\n"
            f"WARNING: the stored DNA is invalid and must not be trusted: {exc}\n"
            "Self-modification stays blocked until `saleha dna verify` passes.\n\n"
        )
    if dna is None:
        return ""
    return render_dna_block(dna, limit=limit) + "\n\n"
