"""
Saleha Core: Autonomous Deep Research & Scientific Analysis Engine.

Implements the research loop:
1. Deconstructs a technical question into a hypothesis DAG.
2. Harvests code evidence by matching definitions in the AST, not by text.
3. Grounds each evidence item by re-parsing its file and confirming that the
   named definition exists at the recorded line.
4. Reports grounded, ungrounded and dead-path evidence separately.

What it does not do: `ast.parse` on a file is not a proof of a claim. The old
version counted every syntactically valid file as a "VERIFIED_AST claim" and
labelled a hypothesis REFUTED when no evidence was found. Absence of evidence
is reported as NO_EVIDENCE.
"""

from __future__ import annotations

import ast
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from saleha.core.memory.hdc_memory import hdc_memory_store


@dataclass
class ResearchHypothesis:
    id: str
    query: str
    domain: str
    target_symbols: List[str] = field(default_factory=list)
    # PENDING, INVESTIGATING, SUPPORTED, NO_EVIDENCE
    status: str = "PENDING"


@dataclass
class EvidenceItem:
    source_file: str
    line_number: int
    symbol: str
    snippet: str
    # VERIFIED_AST, GROUNDED, UNGROUNDED, UNVERIFIED_SYNTAX_ERROR, REFUTED_DEAD_PATH
    verification_status: str
    confidence: float


@dataclass
class ExternalEvidenceItem:
    source_type: str  # "notebooklm", "web", "mcp_tool"
    title: str
    source_identifier: str  # URL or Notebook ID / Source ID
    snippet: str
    confidence: float = 0.85
    verification_status: str = "EXTERNAL_GROUNDED"


@dataclass
class DeepResearchReport:
    topic: str
    hypotheses: List[ResearchHypothesis]
    evidence_gathered: List[EvidenceItem]
    verified_claim_count: int
    refuted_claim_count: int
    duration_seconds: float
    synthesis_markdown: str
    recommendations: List[str]
    ungrounded_evidence_count: int = 0
    external_evidence: List[ExternalEvidenceItem] = field(default_factory=list)

    @property
    def total_evidence_count(self) -> int:
        return len(self.evidence_gathered) + len(self.external_evidence)


class DeepResearchEngine:
    """Autonomous recursive deep research and technical investigation engine."""

    def __init__(self, repo_root: Optional[Path] = None) -> None:
        self.repo_root = repo_root or Path(__file__).resolve().parents[3]
        self._definition_index: Optional[List[Tuple[Path, str, int]]] = None

    def deconstruct_topic(self, topic: str) -> List[ResearchHypothesis]:
        """Decomposes a technical topic into AST search hypotheses derived from topic terms."""
        topic_lower = topic.lower()
        topic_terms = [
            t.strip(".,:;!?")
            for t in topic_lower.replace("-", " ").replace("_", " ").split()
            if len(t) > 2 and t not in {"the", "and", "for", "with", "how", "why", "what", "can"}
        ]
        hypotheses: List[ResearchHypothesis] = []

        hypotheses.append(
            ResearchHypothesis(
                id="HYP-ARCH-01",
                query=f"Architectural implementation and execution flow for '{topic}'",
                domain="architecture",
                target_symbols=list(dict.fromkeys(topic_terms + ["engine", "orchestrator", "pipeline", "controller"])),
            )
        )
        hypotheses.append(
            ResearchHypothesis(
                id="HYP-VERIF-02",
                query=f"Formal correctness, boundaries, and validation contracts for '{topic}'",
                domain="verification",
                target_symbols=list(dict.fromkeys(topic_terms + ["verifier", "guard", "smt", "auditor", "check"])),
            )
        )
        if any(w in topic_lower for w in ["memory", "token", "cache", "efficiency", "optimi", "trace"]):
            hypotheses.append(
                ResearchHypothesis(
                    id="HYP-PERF-03",
                    query=f"Memory footprint, token economics, and caching for '{topic}'",
                    domain="performance",
                    target_symbols=list(dict.fromkeys(topic_terms + ["memory", "cache", "store", "vector", "state"])),
                )
            )
        if any(w in topic_lower for w in ["swarm", "multi", "agent", "consensus", "mesh", "bft"]):
            hypotheses.append(
                ResearchHypothesis(
                    id="HYP-SWARM-04",
                    query=f"Multi-agent coordination protocols and consensus for '{topic}'",
                    domain="coordination",
                    target_symbols=list(dict.fromkeys(topic_terms + ["swarm", "consensus", "mesh", "bft", "coordinator"])),
                )
            )
        return hypotheses

    def _build_definition_index(self) -> List[Tuple[Path, str, int]]:
        """AST definitions under the research roots, built once per research pass."""
        if self._definition_index is not None:
            return self._definition_index

        index: List[Tuple[Path, str, int]] = []
        target_dirs = [
            self.repo_root / "saleha" / "core",
            self.repo_root / "saleha" / "cli",
            self.repo_root / ".agents" / "skills",
        ]
        for target_dir in target_dirs:
            if not target_dir.exists():
                continue
            for py_file in target_dir.rglob("*.py"):
                if "__pycache__" in str(py_file):
                    continue
                try:
                    tree = ast.parse(py_file.read_text(encoding="utf-8", errors="replace"))
                except (OSError, SyntaxError, ValueError):
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        index.append((py_file, node.name, node.lineno))
        self._definition_index = index
        return index

    def harvest_evidence(self, hypothesis: ResearchHypothesis) -> List[EvidenceItem]:
        """Collects AST definitions whose names match the hypothesis symbols."""
        evidence: List[EvidenceItem] = []
        seen: set[Tuple[str, int]] = set()
        line_cache: dict[Path, List[str]] = {}

        def matches(name: str) -> bool:
            lowered = name.lower()
            return any(sym in lowered for sym in hypothesis.target_symbols)

        candidates = [
            (path, name, line)
            for path, name, line in self._build_definition_index()
            if matches(name)
        ]
        # Exact symbol matches first, then substring matches.
        candidates.sort(
            key=lambda item: (
                0 if item[1].lower() in hypothesis.target_symbols else 1,
                item[0].as_posix(),
                item[2],
            )
        )

        for path, name, line in candidates:
            if len(evidence) >= 12:
                break
            key = (str(path), line)
            if key in seen:
                continue
            seen.add(key)
            lines = line_cache.get(path)
            if lines is None:
                try:
                    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
                except OSError:
                    continue
                line_cache[path] = lines
            snippet = "\n".join(lines[line - 1 : min(len(lines), line + 5)])
            evidence.append(
                EvidenceItem(
                    source_file=str(path.relative_to(self.repo_root)),
                    line_number=line,
                    symbol=name,
                    snippet=snippet.strip(),
                    verification_status="GROUNDED",
                    confidence=0.5,
                )
            )
        return evidence

    def cross_examine_evidence(self, evidence_list: List[EvidenceItem]) -> List[EvidenceItem]:
        """Confirms that each recorded definition actually exists at its line."""
        audited: List[EvidenceItem] = []
        for item in evidence_list:
            full_path = self.repo_root / item.source_file
            if not full_path.exists():
                item.verification_status = "REFUTED_DEAD_PATH"
                item.confidence = 0.0
                audited.append(item)
                continue
            try:
                tree = ast.parse(full_path.read_text(encoding="utf-8", errors="replace"))
            except (OSError, SyntaxError, ValueError):
                item.verification_status = "UNVERIFIED_SYNTAX_ERROR"
                item.confidence = 0.0
                audited.append(item)
                continue

            found = any(
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and node.name == item.symbol
                and node.lineno == item.line_number
                for node in ast.walk(tree)
            )
            if found:
                item.verification_status = "VERIFIED_AST"
                item.confidence = 0.95
            else:
                item.verification_status = "UNGROUNDED"
                item.confidence = 0.0
            audited.append(item)
        return audited

    def harvest_notebooklm_evidence(
        self,
        hypothesis: ResearchHypothesis,
        client: Optional[Any] = None,
    ) -> List[ExternalEvidenceItem]:
        """Harvests grounded citations from Google NotebookLM indexed sources."""
        external_items: List[ExternalEvidenceItem] = []
        if client is None:
            return external_items
        try:
            if not getattr(client, "is_available", lambda: False)():
                return external_items

            notebooks = client.list_notebooks(max_results=5)
            for nb in (notebooks or []):
                nb_id = nb.get("id", "")
                nb_title = nb.get("title", "Untitled Notebook")
                if not nb_id:
                    continue
                try:
                    res = client.query(nb_id, hypothesis.query)
                    answer = (
                        res.get("answer", "")
                        if isinstance(res, dict)
                        else getattr(res, "answer", "")
                    )
                    if answer and answer.strip():
                        snippet = answer.strip()[:350]
                        external_items.append(
                            ExternalEvidenceItem(
                                source_type="notebooklm",
                                title=f"NotebookLM: {nb_title}",
                                source_identifier=nb_id,
                                snippet=snippet,
                                confidence=0.90,
                                verification_status="EXTERNAL_GROUNDED",
                            )
                        )
                except Exception:
                    continue
        except Exception:
            pass
        return external_items

    def harvest_web_evidence(
        self,
        hypothesis: ResearchHypothesis,
        search_provider: Optional[Callable[[str], List[Dict[str, Any]]]] = None,
    ) -> List[ExternalEvidenceItem]:
        """Harvests grounded citations from web or MCP literature provider when present."""
        items: List[ExternalEvidenceItem] = []
        if search_provider is None:
            return items
        try:
            results = search_provider(hypothesis.query)
            for r in (results or [])[:3]:
                title = r.get("title", "External Resource")
                identifier = r.get("url") or r.get("link") or r.get("id") or "web"
                snippet = r.get("snippet") or r.get("summary") or r.get("content") or ""
                if snippet:
                    items.append(
                        ExternalEvidenceItem(
                            source_type="web",
                            title=str(title),
                            source_identifier=str(identifier),
                            snippet=str(snippet)[:350],
                            confidence=0.80,
                            verification_status="EXTERNAL_GROUNDED",
                        )
                    )
        except Exception:
            pass
        return items

    def conduct_deep_research(
        self,
        topic: str,
        include_external: bool = True,
        notebooklm_client: Optional[Any] = None,
        web_search_provider: Optional[Callable[[str], List[Dict[str, Any]]]] = None,
    ) -> DeepResearchReport:
        """Executes planning, grounded code harvesting, cross-examination, external grounding and synthesis."""
        start_t = time.perf_counter()
        self._definition_index = None
        hypotheses = self.deconstruct_topic(topic)
        all_evidence: List[EvidenceItem] = []
        external_evidence: List[ExternalEvidenceItem] = []

        try:
            mem_hits = hdc_memory_store.query_memory(topic, top_k=2)
        except Exception:
            mem_hits = []

        for hyp in hypotheses:
            hyp.status = "INVESTIGATING"
            ev = self.harvest_evidence(hyp)
            ev = self.cross_examine_evidence(ev)
            all_evidence.extend(ev)

            # Harvest external grounded knowledge if enabled
            ext_ev: List[ExternalEvidenceItem] = []
            if include_external:
                ext_ev.extend(self.harvest_notebooklm_evidence(hyp, client=notebooklm_client))
                ext_ev.extend(self.harvest_web_evidence(hyp, search_provider=web_search_provider))
                external_evidence.extend(ext_ev)

            grounded_code = any(e.verification_status == "VERIFIED_AST" for e in ev)
            grounded_external = any(e.verification_status == "EXTERNAL_GROUNDED" for e in ext_ev)
            hyp.status = "SUPPORTED" if (grounded_code or grounded_external) else "NO_EVIDENCE"

        verified_count = sum(
            1 for e in all_evidence if e.verification_status == "VERIFIED_AST"
        )
        refuted_count = sum(
            1 for e in all_evidence if e.verification_status == "REFUTED_DEAD_PATH"
        )
        ungrounded_count = sum(
            1
            for e in all_evidence
            if e.verification_status in {"UNGROUNDED", "UNVERIFIED_SYNTAX_ERROR"}
        )
        duration = round(time.perf_counter() - start_t, 3)

        md_lines = [
            f"# Autonomous Deep Research Dossier: {topic}",
            "",
            (
                f"**Research Duration**: {duration}s | "
                f"**Grounded definitions**: {verified_count} | "
                f"**External sources**: {len(external_evidence)} | "
                f"**Ungrounded**: {ungrounded_count} | "
                f"**Dead paths**: {refuted_count}"
            ),
            "",
            "## 1. Executive Summary & Problem Formulation",
            (
                f"Investigation into '{topic}' across architectural pipelines, "
                "external grounded sources, memory boundaries, and verification invariants."
            ),
            "",
            "## 2. Technical Hypotheses Decomposition",
        ]

        for h in hypotheses:
            if h.status == "SUPPORTED":
                status_tag = "[SUPPORTED]"
            elif h.status == "NO_EVIDENCE":
                status_tag = "[NO_EVIDENCE]"
            else:
                status_tag = f"[{h.status}]"
            md_lines.append(f"- **{h.id}** ({h.domain}): {h.query} {status_tag}")

        md_lines.extend(["", "## 3. Physical Evidence & Code Grounding"])

        if all_evidence:
            for ev in all_evidence[:6]:
                md_lines.append(
                    f"### `{ev.source_file}:{ev.line_number}` (Symbol: `{ev.symbol}`)"
                )
                md_lines.append(
                    f"Status: **{ev.verification_status}** "
                    f"(Confidence: {ev.confidence * 100:.1f}%)"
                )
                md_lines.append("```python")
                md_lines.append(ev.snippet)
                md_lines.append("```")
                md_lines.append("")
        else:
            md_lines.append(
                "No definition in the scanned roots matched the target symbols. "
                "This is not evidence that the feature is absent outside those roots."
            )

        if external_evidence:
            md_lines.extend(["", "## 4. Grounded External Knowledge & Literature Sources"])
            for ext in external_evidence[:6]:
                md_lines.append(
                    f"### [{ext.source_type.upper()}] {ext.title}"
                )
                md_lines.append(
                    f"Source ID / Reference: `{ext.source_identifier}` | Confidence: {ext.confidence * 100:.1f}%"
                )
                md_lines.append(f"> {ext.snippet}")
                md_lines.append("")

        if mem_hits:
            md_lines.append("## 5. Hyperdimensional Associative Memory Traces")
            for sim, mem in mem_hits:
                md_lines.append(
                    f"- [Similarity: {sim:.3f}] Pattern: `{mem.get('bug_signature', 'N/A')}`"
                )
                md_lines.append(f"  Fix Guidance: `{mem.get('fix_pattern', 'N/A')}`")
            md_lines.append("")

        recommendations: List[str] = []
        if verified_count or external_evidence:
            recommendations.append(
                f"Synthesize the {verified_count} grounded code definitions and "
                f"{len(external_evidence)} external references into the design plan."
            )
        else:
            recommendations.append(
                "No grounded definition or external source matched; widen target symbols or inspect "
                "the codebase manually. This pass did not prove the feature absent."
            )
        recommendations.append(
            "This research pass ran no SMT proof; any formal claim needs a separate "
            "Z3 check with a stated property."
        )

        md_lines.append("## 6. Architectural Recommendations")
        for rec in recommendations:
            md_lines.append(f"- {rec}")

        return DeepResearchReport(
            topic=topic,
            hypotheses=hypotheses,
            evidence_gathered=all_evidence,
            verified_claim_count=verified_count,
            refuted_claim_count=refuted_count,
            duration_seconds=duration,
            synthesis_markdown="\n".join(md_lines),
            recommendations=recommendations,
            ungrounded_evidence_count=ungrounded_count,
            external_evidence=external_evidence,
        )


deep_research_engine = DeepResearchEngine()
