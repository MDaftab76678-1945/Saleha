"""Saleha Tools: Spec-Before-Code & Unified Security/Blast-Radius Gate (`SpecGateTool`).

Combines Superpowers-style pre-implementation specification enforcement with
Claude-BugHunter AST security auditing and RepoMap reverse-importer blast radius.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List

from saleha.tools.base import BaseTool, ToolResult
from saleha.tools.repo_mapper import build_repo_dependency_graph


class SpecGateTool(BaseTool):
    """Validate implementation spec completeness, blast radius, and SAST findings before coding."""

    name = "spec_gate"
    description = (
        "Enforce spec-before-code discipline: validate goal, target files, acceptance checks, "
        "reverse-importer blast radius, and AST SAST security scan."
    )
    tags = ["spec", "security", "sast", "verification"]
    parameters = {
        "type": "object",
        "properties": {
            "goal": {"type": "string", "description": "Problem or change specification."},
            "target_files": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Relative target file paths to modify.",
            },
            "acceptance_checks": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Concrete verification checks/tests that define done.",
            },
            "root_dir": {"type": "string", "description": "Workspace root directory (default '.')."},
            "fail_on_high_sast": {
                "type": "boolean",
                "description": "Fail gate if HIGH severity SAST findings exist in target files (default True).",
            },
        },
        "required": ["goal", "target_files", "acceptance_checks"],
    }

    def execute(self, **kwargs: Any) -> ToolResult:
        goal = str(kwargs.get("goal", "")).strip()
        target_files = [str(f).strip().replace("\\", "/") for f in (kwargs.get("target_files") or []) if str(f).strip()]
        checks = [str(c).strip() for c in (kwargs.get("acceptance_checks") or []) if str(c).strip()]

        if len(goal) < 8:
            return ToolResult(success=False, error="Spec rejected: 'goal' is too short/vague.")
        if not target_files:
            return ToolResult(success=False, error="Spec rejected: at least one target file is required.")
        if not checks:
            return ToolResult(success=False, error="Spec rejected: at least one acceptance check is required.")

        ws_root = Path(os.getcwd()).resolve()
        raw_root = str(kwargs.get("root_dir") or ".")
        root = Path(raw_root).resolve() if Path(raw_root).is_absolute() else (ws_root / raw_root).resolve()
        try:
            root.relative_to(ws_root)
        except ValueError:
            return ToolResult(success=False, error=f"Root directory escapes workspace: {root}")
        if not root.is_dir():
            return ToolResult(success=False, error=f"Directory does not exist: {root}")

        missing: List[str] = []
        escaped: List[str] = []
        resolved_targets: List[Path] = []
        for rel in target_files:
            candidate = (root / rel).resolve()
            try:
                candidate.relative_to(root)
            except ValueError:
                escaped.append(rel)
                continue
            if not candidate.exists():
                missing.append(rel)
            else:
                resolved_targets.append(candidate)

        if escaped:
            return ToolResult(success=False, error=f"Spec rejected: paths escape root: {escaped}")
        if missing:
            return ToolResult(success=False, error=f"Spec rejected: missing target files: {missing}")

        graph = build_repo_dependency_graph(str(root))
        rev_map = graph.get("reverse_importers", {})
        blast_radius: Dict[str, List[str]] = {
            rel: sorted(rev_map.get(rel, [])) for rel in target_files
        }
        impacted = sorted({imp for imps in blast_radius.values() for imp in imps})

        from saleha.core.verification.security_scanner import ASTSecurityScanner

        scanner = ASTSecurityScanner()
        findings: List[Dict[str, Any]] = []
        high_count = 0
        for p in resolved_targets:
            vulns = scanner.scan_code(p.read_text(encoding="utf-8", errors="replace"), filename=str(p))
            for v in vulns:
                if v.severity == "HIGH":
                    high_count += 1
                findings.append({
                    "rule_id": v.rule_id,
                    "severity": v.severity,
                    "file": p.relative_to(root).as_posix(),
                    "line": v.line_number,
                    "description": v.description,
                })

        fail_high = bool(kwargs.get("fail_on_high_sast", True))
        gate_passed = not (fail_high and high_count > 0)
        return ToolResult(
            success=gate_passed,
            data={
                "spec_valid": True,
                "target_files": target_files,
                "acceptance_checks": checks,
                "blast_radius": blast_radius,
                "impacted_modules": impacted,
                "sast_findings": findings,
                "high_severity_count": high_count,
            },
            error=None if gate_passed else f"Spec gate blocked by {high_count} HIGH severity SAST finding(s).",
        )
