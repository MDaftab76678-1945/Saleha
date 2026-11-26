"""AA-Style Frontier Capability Modules for ENRI.

Closes structural gaps highlighted by Artificial Analysis v5.0.2 categories:
- Long-context chunking + anti-hallucination citation gate (AA-LCR / Harvey LAB / Omniscience)
- Exact tabular/CSV quantitative analysis (AA-AnalystAgent)
- Topology + trace root-cause incident localization (ITBench-AA)
- Verifiable output constraint checking (IFBench)

Note: These implement the structural capabilities and local verification tests;
they do not claim to hold private third-party AA evaluation datasets.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from saleha.core.enri.topology_engine import TopologyEngine


@dataclass(frozen=True)
class DocumentChunk:
    """Indexed slice of a long document for bounded-context retrieval."""

    chunk_id: str
    text: str
    start_char: int
    end_char: int


@dataclass(frozen=True)
class FaithfulnessVerdict:
    """Anti-hallucination check: every citation quote must physically exist in sources."""

    faithful: bool
    verified_quotes: int
    hallucinated_quotes: tuple[str, ...]
    reason: str


def chunk_long_document(
    text: str, chunk_size: int = 800, overlap: int = 100
) -> tuple[DocumentChunk, ...]:
    """Split a 10k-100k+ char document into overlapping indexed chunks."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be >= 0 and < chunk_size")
    if not text:
        return ()

    chunks: list[DocumentChunk] = []
    step = chunk_size - overlap
    pos = 0
    idx = 0
    while pos < len(text):
        end = min(len(text), pos + chunk_size)
        chunks.append(
            DocumentChunk(
                chunk_id=f"chunk-{idx:04d}",
                text=text[pos:end],
                start_char=pos,
                end_char=end,
            )
        )
        if end >= len(text):
            break
        pos += step
        idx += 1
    return tuple(chunks)


def retrieve_relevant_chunks(
    chunks: Sequence[DocumentChunk],
    query: str,
    top_k: int = 3,
) -> tuple[DocumentChunk, ...]:
    """Retrieve top-k chunks by lexical token overlap."""
    q_tokens = {tok for tok in re.findall(r"[a-z0-9_]+", (query or "").lower()) if len(tok) >= 2}
    if not q_tokens or not chunks:
        return ()
    scored: list[tuple[int, int, DocumentChunk]] = []
    for idx, ch in enumerate(chunks):
        c_tokens = set(re.findall(r"[a-z0-9_]+", ch.text.lower()))
        overlap = len(q_tokens & c_tokens)
        if overlap > 0:
            scored.append((overlap, -idx, ch))
    scored.sort(reverse=True)
    return tuple(item[2] for item in scored[:top_k])


def verify_grounded_citations(
    source_docs: dict[str, str],
    cited_quotes: Sequence[tuple[str, str]],
) -> FaithfulnessVerdict:
    """Harvey LAB / Omniscience gate: zero credit if any cited quote is fabricated."""
    if not cited_quotes:
        return FaithfulnessVerdict(False, 0, (), "no_citations_provided")

    bad: list[str] = []
    good = 0
    for doc_id, quote in cited_quotes:
        src = source_docs.get(doc_id)
        if src is None or not quote.strip() or quote not in src:
            bad.append(f"{doc_id}: {quote[:60]}")
        else:
            good += 1

    if bad:
        return FaithfulnessVerdict(False, good, tuple(bad), "material_hallucination_detected")
    return FaithfulnessVerdict(True, good, (), "all_citations_verified")


def analyze_csv_metric(
    csv_text: str,
    value_col: str,
    agg: str = "sum",
    filter_col: str | None = None,
    filter_val: str | None = None,
) -> float:
    """Deterministic CSV/spreadsheet quantitative evaluator (AA-AnalystAgent)."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    values: list[float] = []
    for row in reader:
        if filter_col is not None and row.get(filter_col) != filter_val:
            continue
        raw = row.get(value_col)
        if raw is None or raw == "":
            continue
        values.append(float(raw))

    if not values:
        raise ValueError("No matching numeric rows found")
    if agg == "sum":
        return sum(values)
    if agg == "mean":
        return sum(values) / len(values)
    if agg == "min":
        return min(values)
    if agg == "max":
        return max(values)
    if agg == "count":
        return float(len(values))
    raise ValueError(f"Unsupported aggregation: {agg}")


def localize_incident_root_cause(
    dependencies: Sequence[tuple[str, str]],
    failing_nodes: Sequence[str],
) -> tuple[str, ...]:
    """ITBench-style topology root-cause finder: find upstream failing dependencies."""
    topo = TopologyEngine()
    for caller, callee in dependencies:
        topo.upsert_edge(source=caller, target=callee, relation="depends_on", weight=1.0)

    failing = set(failing_nodes)
    if not failing:
        return ()

    # A failing node X whose failing dependencies explain downstream failures:
    # if A -> B (A depends on B) and both A and B fail, B is the upstream root cause.
    root_causes: list[str] = []
    for node in sorted(failing):
        deps = [edge.target for edge in topo.neighbors(node)]
        if not any(d in failing for d in deps):
            root_causes.append(node)
    return tuple(root_causes)


def verify_output_constraints(
    text: str, constraints: dict[str, Any]
) -> tuple[bool, tuple[str, ...]]:
    """IFBench-style programmatic verification of output constraints."""
    violations: list[str] = []
    words = text.split()

    if "max_words" in constraints and len(words) > int(constraints["max_words"]):
        violations.append(f"max_words exceeded ({len(words)} > {constraints['max_words']})")
    if "min_words" in constraints and len(words) < int(constraints["min_words"]):
        violations.append(f"min_words unmet ({len(words)} < {constraints['min_words']})")
    for req in constraints.get("must_contain", ()):
        if str(req) not in text:
            violations.append(f"missing_required_substring: {req}")
    for forb in constraints.get("must_not_contain", ()):
        if str(forb) in text:
            violations.append(f"forbidden_substring_present: {forb}")
    if constraints.get("must_be_json", False):
        try:
            parsed = json.loads(text)
            for key in constraints.get("required_json_keys", ()):
                if not isinstance(parsed, dict) or key not in parsed:
                    violations.append(f"missing_json_key: {key}")
        except ValueError:
            violations.append("invalid_json")

    return len(violations) == 0, tuple(violations)
