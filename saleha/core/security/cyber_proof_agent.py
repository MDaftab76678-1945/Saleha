"""Proof-carrying cyber defense: exploit, patch, counterfactual proof, antibodies.

This module turns a vulnerability fix into a reproducible proof instead of a
claim. It takes an original target, a patched target and one or more exploit
scripts whose contract is:

    exit code 0  -> the vulnerability is present (exploit succeeded)
    exit != 0    -> the vulnerability is blocked (exploit failed safely)

Every phase runs in the platform sandbox (``UniversalSandbox``) with a timeout
and memory ceiling. The result is one of these honest verdicts:

    PROVEN                 all exploits reproduce on the original, all are
                           blocked on the patch, regression tests pass, at
                           least one reverted changed hunk reopens an exploit,
                           mutations ran cleanly and no static finding remains.
    PROVEN_WITH_RESIDUAL   the exploit proof is valid, but the static scanner
                           still flags the same vulnerability rule on the patch.
    NOT_REPRODUCED         the exploit did not succeed on the original target.
    BYPASSED               at least one exploit still succeeds on the patch.
    REGRESSION             the regression command failed on the patch.
    WEAK_PROOF             no single changed hunk could be reverted to reopen
                           the exploit, so the proof is not tied to the change.
    INCONCLUSIVE           a sandbox error, timeout, invalid mutation or budget
                           limit prevented a complete proof.

Beyond a one-shot exploit check this adds:
- counterfactual hunk reverts (which changed block actually carries the fix),
- mutation stress on changed lines (exploit re-run against small code mutants),
- static residual scanning for the same rule after the patch,
- an append-only antibody store + sibling sweep so one discovered pattern
  immunises other files against the same vulnerability, and
- a hash-chained receipt ledger verifiable after the fact.
"""

from __future__ import annotations

import ast
import difflib
import hashlib
import hmac
import json
import os
import shutil
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from saleha.core.platform.path_utils import get_saleha_home
from saleha.core.sandbox.universal_sandbox import UniversalSandbox

if TYPE_CHECKING:
    from saleha.core.verification.security_scanner import SecurityVulnerability

PROVEN = "PROVEN"
PROVEN_WITH_RESIDUAL = "PROVEN_WITH_RESIDUAL"
NOT_REPRODUCED = "NOT_REPRODUCED"
BYPASSED = "BYPASSED"
REGRESSION = "REGRESSION"
WEAK_PROOF = "WEAK_PROOF"
INCONCLUSIVE = "INCONCLUSIVE"

ANTIBODY_FORMAT = "saleha-cyber-antibody-v1"
RECEIPT_FORMAT = "saleha-cyber-receipt-v1"
GENESIS_HASH = hashlib.sha256(b"saleha-cyber-receipts-v1").hexdigest()

RULE_CLASSES: Dict[str, str] = {
    "SEC001": "sql_injection",
    "SEC201": "sql_injection",
    "SEC002": "code_injection",
    "SEC101": "code_injection",
    "SEC004": "command_injection",
    "SEC103": "command_injection",
    "SEC003": "hardcoded_secret",
    "SEC005": "weak_crypto",
    "SEC102": "xss",
    "SEC202": "unsafe_deserialization",
    "SEC301": "unsafe_code",
}

CLASS_RULES: Dict[str, Tuple[str, ...]] = {
    "sql_injection": ("SEC001", "SEC201"),
    "code_injection": ("SEC002", "SEC101"),
    "command_injection": ("SEC004", "SEC103"),
    "hardcoded_secret": ("SEC003",),
    "weak_crypto": ("SEC005",),
    "xss": ("SEC102",),
    "unsafe_deserialization": ("SEC202",),
    "unsafe_code": ("SEC301",),
}
VALID_CLASSES: Tuple[str, ...] = ("generic", *sorted(CLASS_RULES))

SWEEP_SKIP_DIRS = {
    ".git", "__pycache__", "node_modules", "venv", ".venv", ".venv_train",
    ".venv_laya", "build", "dist", "target", "vendor", ".pytest_cache",
    ".saleha", ".claude", ".agents", "site-packages", ".mypy_cache",
    ".ruff_cache", "scratch",
}


@dataclass
class ProofConfig:
    """Limits and budget for one proof run."""

    timeout_sec: float = 10.0
    memory_limit_mb: int = 256
    mutation_budget: int = 8

    def __post_init__(self) -> None:
        if not isinstance(self.timeout_sec, (int, float)) or self.timeout_sec <= 0:
            raise ValueError("timeout_sec must be > 0")
        if not isinstance(self.memory_limit_mb, int) or self.memory_limit_mb < 32:
            raise ValueError("memory_limit_mb must be >= 32")
        if not isinstance(self.mutation_budget, int) or self.mutation_budget < 1:
            raise ValueError("mutation_budget must be >= 1")


@dataclass
class CyberProofResult:
    """Full evidence trail for one exploit -> patch proof."""

    verdict: str
    reason: str
    target: str
    patched: str
    exploits: List[str]
    target_sha256: str
    patched_sha256: str
    exploit_sha256: List[str]
    vuln_class: str = "generic"
    target_rules: List[str] = field(default_factory=list)
    residual_findings: List[Dict[str, Any]] = field(default_factory=list)
    baseline: List[Dict[str, Any]] = field(default_factory=list)
    patched_runs: List[Dict[str, Any]] = field(default_factory=list)
    regression: Optional[Dict[str, Any]] = None
    revert_hunks: List[Dict[str, Any]] = field(default_factory=list)
    mutants: List[Dict[str, Any]] = field(default_factory=list)
    hunks_truncated: bool = False
    mutants_truncated: bool = False
    mutation_status: str = "NOT_RUN"
    antibody: Optional[Dict[str, Any]] = None
    antibody_created: bool = False
    sibling_hits: List[Dict[str, Any]] = field(default_factory=list)
    receipt: Optional[Dict[str, Any]] = None
    receipt_hash: str = ""
    ledger_ok: Optional[bool] = None
    elapsed_s: float = 0.0

    @property
    def proven(self) -> bool:
        return self.verdict in (PROVEN, PROVEN_WITH_RESIDUAL)

    @property
    def exit_code(self) -> int:
        return 0 if self.proven else 1

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["proven"] = self.proven
        data["exit_code"] = self.exit_code
        return data


def default_cyber_store_dir() -> Path:
    """Default directory for antibody and receipt JSONL ledgers."""
    path = get_saleha_home() / "cyber"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _tail(text: Any, limit: int = 600) -> str:
    value = "" if text is None else str(text).strip()
    if len(value) <= limit:
        return value
    return value[-limit:]


def _norm_snippet(text: str) -> str:
    return " ".join(text.strip().split())


def _vuln_dict(v: SecurityVulnerability) -> Dict[str, Any]:
    return {
        "rule_id": v.rule_id,
        "severity": v.severity,
        "line_number": v.line_number,
        "code_snippet": v.code_snippet,
        "description": v.description,
        "remediation": v.remediation,
    }


def _class_for_rules(rule_ids: Iterable[str]) -> Optional[str]:
    rules = set(rule_ids)
    matches = [
        cls for cls, cls_rules in CLASS_RULES.items()
        if any(rule in cls_rules for rule in rules)
    ]
    if not matches:
        return None
    return sorted(
        matches,
        key=lambda cls: (
            -sum(1 for rule in rules if rule in CLASS_RULES[cls]),
            cls,
        ),
    )[0]


def _validate_python_file(path: Path, label: str) -> Path:
    if not path.is_file():
        raise ValueError(f"{label} not found: {path}")
    if path.suffix.lower() != ".py":
        raise ValueError(f"{label} must be a .py file: {path}")
    return path


def _validate_aux_files(
    aux_files: Sequence[Path | str],
    exploit_count: int,
) -> List[Path]:
    out: List[Path] = []
    seen: Set[str] = set()
    reserved = {"target.py", *(f"exploit_{index}.py" for index in range(exploit_count))}
    for raw in aux_files:
        path = Path(raw)
        if not path.is_file():
            raise ValueError(f"aux file not found: {path}")
        name = path.name
        if name in reserved:
            raise ValueError(f"aux file name is reserved: {name}")
        if name in seen:
            raise ValueError(f"duplicate aux file name: {name}")
        seen.add(name)
        out.append(path)
    return out


def _prepare_workspace(
    workspace: Path,
    target_text: str,
    exploit_scripts: Sequence[Tuple[str, str]],
    aux_files: Sequence[Path],
) -> None:
    (workspace / "target.py").write_bytes(target_text.encode("utf-8"))
    for name, code in exploit_scripts:
        (workspace / name).write_bytes(code.encode("utf-8"))
    for src in aux_files:
        shutil.copyfile(src, workspace / src.name)


def _stage_entry(
    stage: str,
    script: str,
    result: Any,
) -> Dict[str, Any]:
    timed_out = bool(getattr(result, "timed_out", False))
    exit_code = int(getattr(result, "exit_code", -1))
    passed = bool(getattr(result, "passed", False))
    memory_hit = bool(getattr(result, "memory_limit_hit", False))
    if timed_out or memory_hit or exit_code < 0:
        status = "error"
    elif passed:
        status = "succeeded"
    else:
        status = "failed"
    return {
        "stage": stage,
        "script": script,
        "status": status,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "memory_limit_hit": memory_hit,
        "output_tail": _tail(getattr(result, "output", "")),
        "error_tail": _tail(getattr(result, "error", "")),
    }


def _run_exploits_in_workspace(
    workspace: Path,
    script_names: Sequence[str],
    timeout_sec: float,
    memory_limit_mb: int,
) -> List[Dict[str, Any]]:
    env = {**os.environ, "PYTHONPATH": str(workspace)}
    runs: List[Dict[str, Any]] = []
    for name in script_names:
        try:
            sandbox = UniversalSandbox(
                memory_limit_mb=memory_limit_mb,
                timeout_sec=timeout_sec,
            )
            result = sandbox.run_isolated(
                [sys.executable, "-B", name],
                timeout_sec=timeout_sec,
                cwd=str(workspace),
                env=env,
            )
            runs.append(_stage_entry("exploit", name, result))
        except Exception as exc:  # sandbox launch failures are evidence, never PASS
            runs.append({
                "stage": "exploit",
                "script": name,
                "status": "error",
                "exit_code": -1,
                "timed_out": False,
                "memory_limit_hit": False,
                "output_tail": "",
                "error_tail": _tail(exc),
            })
    return runs


def _run_exploits_phase(
    target_text: str,
    exploit_scripts: Sequence[Tuple[str, str]],
    aux_files: Sequence[Path],
    timeout_sec: float,
    memory_limit_mb: int,
) -> List[Dict[str, Any]]:
    with tempfile.TemporaryDirectory(prefix="saleha-cyber-") as tmp:
        workspace = Path(tmp)
        _prepare_workspace(workspace, target_text, exploit_scripts, aux_files)
        return _run_exploits_in_workspace(
            workspace,
            [name for name, _ in exploit_scripts],
            timeout_sec,
            memory_limit_mb,
        )


def _run_regression_phase(
    target_text: str,
    command: Sequence[str],
    aux_files: Sequence[Path],
    timeout_sec: float,
    memory_limit_mb: int,
) -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="saleha-cyber-reg-") as tmp:
        workspace = Path(tmp)
        _prepare_workspace(workspace, target_text, [], aux_files)
        env = {**os.environ, "PYTHONPATH": str(workspace)}
        try:
            sandbox = UniversalSandbox(
                memory_limit_mb=memory_limit_mb,
                timeout_sec=timeout_sec,
            )
            result = sandbox.run_isolated(
                list(command),
                timeout_sec=timeout_sec,
                cwd=str(workspace),
                env=env,
            )
            entry = _stage_entry("regression", "regression", result)
        except Exception as exc:
            entry = {
                "stage": "regression",
                "script": "regression",
                "status": "error",
                "exit_code": -1,
                "timed_out": False,
                "memory_limit_hit": False,
                "output_tail": "",
                "error_tail": _tail(exc),
            }
        entry["command"] = list(command)
        return entry


def _mutant_status(runs: Sequence[Dict[str, Any]]) -> str:
    if any(run["status"] == "succeeded" for run in runs):
        return "reopened"
    if any(run["status"] == "error" for run in runs):
        return "error"
    return "blocked"


def _change_hunks(original_text: str, patched_text: str) -> List[Dict[str, Any]]:
    original_lines = original_text.splitlines(keepends=True)
    patched_lines = patched_text.splitlines(keepends=True)
    matcher = difflib.SequenceMatcher(None, original_lines, patched_lines, autojunk=False)
    hunks: List[Dict[str, Any]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        hunks.append({
            "tag": tag,
            "i1": i1,
            "i2": i2,
            "j1": j1,
            "j2": j2,
        })
    return hunks


def _revert_hunk_text(
    original_lines: Sequence[str],
    patched_lines: Sequence[str],
    hunk: Dict[str, Any],
) -> str:
    tag = hunk["tag"]
    i1, i2 = hunk["i1"], hunk["i2"]
    j1, j2 = hunk["j1"], hunk["j2"]
    lines = list(patched_lines)
    if tag == "replace":
        lines[j1:j2] = original_lines[i1:i2]
    elif tag == "insert":
        del lines[j1:j2]
    elif tag == "delete":
        lines[j1:j1] = original_lines[i1:i2]
    return "".join(lines)


def _append_antibody_line(
    path: Path,
    record: Dict[str, Any],
) -> Tuple[Dict[str, Any], bool]:
    existing = load_antibodies(path)
    for item in existing:
        if item["antibody_id"] == record["antibody_id"]:
            return item, False
    _validate_antibody(record)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=True, sort_keys=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    return record, True


def _validate_antibody(record: Any) -> None:
    if not isinstance(record, dict):
        raise ValueError("antibody record must be an object")
    if record.get("format") != ANTIBODY_FORMAT:
        raise ValueError(f"antibody format must be {ANTIBODY_FORMAT}")
    for key in ("antibody_id", "vuln_class"):
        if not isinstance(record.get(key), str) or not record[key]:
            raise ValueError(f"antibody field {key} must be a non-empty string")
    for key in ("rule_ids", "signatures"):
        value = record.get(key)
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"antibody field {key} must be a list of strings")


def load_antibodies(path: Path | str) -> List[Dict[str, Any]]:
    """Load and validate an antibody JSONL store. Missing file means empty."""
    target = Path(path)
    if not target.is_file():
        return []
    records: List[Dict[str, Any]] = []
    with open(target, "r", encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                record = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"antibody store {target} line {line_no} is not valid JSON: {exc}"
                ) from exc
            try:
                _validate_antibody(record)
            except ValueError as exc:
                raise ValueError(
                    f"antibody store {target} line {line_no}: {exc}"
                ) from exc
            records.append(record)
    return records


def _iter_python_files(workspace: Path, max_files: int = 2000) -> List[Path]:
    found: List[Path] = []
    for root, dirs, files in os.walk(workspace):
        dirs[:] = sorted(d for d in dirs if d not in SWEEP_SKIP_DIRS)
        for name in sorted(files):
            if not name.endswith(".py"):
                continue
            found.append(Path(root) / name)
            if len(found) >= max_files:
                return found
    return found


def sweep_antibodies(
    workspace: Path | str,
    antibodies: Sequence[Dict[str, Any]],
    *,
    exclude: Iterable[Path | str] = (),
    max_files: int = 2000,
) -> List[Dict[str, Any]]:
    """Scan Python files for antibody signatures or same-class rule hits."""
    root = Path(workspace)
    if not root.is_dir():
        raise ValueError(f"workspace is not a directory: {root}")
    if not antibodies:
        return []
    excluded = {Path(item).resolve() for item in exclude}
    from saleha.core.verification.security_scanner import ASTSecurityScanner
    scanner = ASTSecurityScanner()
    hits: List[Dict[str, Any]] = []
    seen: Set[Tuple[str, int, str, str]] = set()
    for path in _iter_python_files(root, max_files=max_files):
        resolved = path.resolve()
        if resolved in excluded:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for vuln in scanner.scan_code(text, filename=path.name):
            normalized = _norm_snippet(vuln.code_snippet)
            for antibody in antibodies:
                exact = normalized in set(antibody["signatures"])
                same_class = vuln.rule_id in set(antibody["rule_ids"])
                if not exact and not same_class:
                    continue
                key = (str(path), vuln.line_number, vuln.rule_id, antibody["antibody_id"])
                if key in seen:
                    continue
                seen.add(key)
                hits.append({
                    "file": str(path),
                    "line": vuln.line_number,
                    "rule_id": vuln.rule_id,
                    "severity": vuln.severity,
                    "snippet": vuln.code_snippet,
                    "match": "exact" if exact else "class",
                    "antibody_id": antibody["antibody_id"],
                    "vuln_class": antibody["vuln_class"],
                })
    hits.sort(key=lambda item: (item["file"], item["line"], item["rule_id"]))
    return hits


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def append_receipt(path: Path | str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Append a hash-chained receipt, refusing to extend a corrupt ledger."""
    target = Path(path)
    prev_hash = GENESIS_HASH
    if target.is_file():
        existing = verify_receipt_chain(target)
        if not existing["ok"]:
            raise ValueError(f"receipt ledger is corrupt: {existing['message']}")
        if existing["count"]:
            prev_hash = str(existing["last_hash"])
    body = {
        key: value for key, value in payload.items()
        if key not in ("prev_hash", "receipt_hash")
    }
    body.setdefault("format", RECEIPT_FORMAT)
    body.setdefault("created_at", time.time())
    canonical = _canonical_json(body)
    receipt_hash = hashlib.sha256(
        (prev_hash + "\n" + canonical).encode("utf-8")
    ).hexdigest()
    record = {**body, "prev_hash": prev_hash, "receipt_hash": receipt_hash}
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "a", encoding="utf-8") as fh:
        fh.write(_canonical_json(record) + "\n")
    return record


def verify_receipt_chain(path: Path | str) -> Dict[str, Any]:
    """Verify every link of a receipt ledger."""
    target = Path(path)
    if not target.is_file():
        return {
            "ok": True,
            "count": 0,
            "last_hash": GENESIS_HASH,
            "message": "no receipts yet",
        }
    expected_prev = GENESIS_HASH
    count = 0
    try:
        lines = target.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return {
            "ok": False,
            "count": 0,
            "last_hash": expected_prev,
            "message": f"could not read receipt ledger: {exc}",
        }
    for line_no, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            record = json.loads(stripped)
        except json.JSONDecodeError as exc:
            return {
                "ok": False,
                "count": count,
                "last_hash": expected_prev,
                "message": f"receipt line {line_no} is not valid JSON: {exc}",
            }
        if not isinstance(record, dict) or record.get("format") != RECEIPT_FORMAT:
            return {
                "ok": False,
                "count": count,
                "last_hash": expected_prev,
                "message": f"receipt line {line_no} has wrong format",
            }
        if record.get("prev_hash") != expected_prev:
            return {
                "ok": False,
                "count": count,
                "last_hash": expected_prev,
                "message": f"receipt chain is broken at line {line_no}",
            }
        stored_hash = record.get("receipt_hash")
        if not isinstance(stored_hash, str) or len(stored_hash) != 64:
            return {
                "ok": False,
                "count": count,
                "last_hash": expected_prev,
                "message": f"receipt line {line_no} has no valid receipt_hash",
            }
        body = {
            key: value for key, value in record.items()
            if key not in ("prev_hash", "receipt_hash")
        }
        canonical = _canonical_json(body)
        recomputed = hashlib.sha256(
            (expected_prev + "\n" + canonical).encode("utf-8")
        ).hexdigest()
        if not hmac.compare_digest(recomputed, stored_hash):
            return {
                "ok": False,
                "count": count,
                "last_hash": expected_prev,
                "message": f"receipt line {line_no} was modified after writing",
            }
        expected_prev = stored_hash
        count += 1
    return {
        "ok": True,
        "count": count,
        "last_hash": expected_prev,
        "message": f"all {count} receipt(s) verified",
    }


def _finalize_result(
    result: CyberProofResult,
    store_dir: Path,
    started: float,
) -> CyberProofResult:
    result.elapsed_s = round(time.time() - started, 4)
    payload = result.to_dict()
    for key in ("proven", "exit_code", "receipt", "receipt_hash", "ledger_ok"):
        payload.pop(key, None)
    receipt_path = store_dir / "receipts.jsonl"
    record = append_receipt(receipt_path, payload)
    result.receipt = record
    result.receipt_hash = record["receipt_hash"]
    verification = verify_receipt_chain(receipt_path)
    result.ledger_ok = bool(verification["ok"])
    return result


def prove_vulnerability(
    target: Path | str,
    patched: Path | str,
    exploits: Sequence[Path | str],
    *,
    regression_command: Optional[Sequence[str]] = None,
    aux_files: Sequence[Path | str] = (),
    vuln_class: Optional[str] = None,
    sweep_root: Optional[Path | str] = None,
    store_dir: Optional[Path | str] = None,
    config: Optional[ProofConfig] = None,
    create_antibody: bool = True,
) -> CyberProofResult:
    """Run the full exploit -> patch -> counterfactual -> antibody proof."""
    started = time.time()
    cfg = config or ProofConfig()
    target_path = _validate_python_file(Path(target), "target")
    patched_path = _validate_python_file(Path(patched), "patched")
    if not exploits:
        raise ValueError("at least one exploit script is required")
    exploit_paths = [
        _validate_python_file(Path(item), f"exploit[{index}]")
        for index, item in enumerate(exploits)
    ]
    aux_paths = _validate_aux_files(aux_files, len(exploit_paths))
    if vuln_class is not None and vuln_class not in VALID_CLASSES:
        raise ValueError(
            f"vuln_class must be one of {', '.join(VALID_CLASSES)}"
        )
    regression: Optional[List[str]] = None
    if regression_command is not None:
        regression = [str(part) for part in regression_command]
        if not regression or not all(part.strip() for part in regression):
            raise ValueError("regression_command must be a non-empty list of strings")

    target_text = target_path.read_text(encoding="utf-8")
    patched_text = patched_path.read_text(encoding="utf-8")
    for label, path, text in (
        ("target", target_path, target_text),
        ("patched", patched_path, patched_text),
    ):
        try:
            ast.parse(text, filename=str(path))
        except SyntaxError as exc:
            raise ValueError(f"{label} is not valid Python: {exc}") from exc
    exploit_scripts: List[Tuple[str, str]] = []
    for index, path in enumerate(exploit_paths):
        exploit_scripts.append((f"exploit_{index}.py", path.read_text(encoding="utf-8")))

    from saleha.core.verification.security_scanner import ASTSecurityScanner
    scanner = ASTSecurityScanner()
    original_vulns = scanner.scan_code(target_text, filename=target_path.name)
    patched_vulns = scanner.scan_code(patched_text, filename=patched_path.name)
    if vuln_class and vuln_class != "generic":
        target_rules = sorted(CLASS_RULES[vuln_class])
        resolved_class = vuln_class
    else:
        original_rules = sorted({v.rule_id for v in original_vulns})
        patched_rules = {v.rule_id for v in patched_vulns}
        fixed_rules = [rule for rule in original_rules if rule not in patched_rules]
        target_rules = fixed_rules or original_rules
        resolved_class = (
            vuln_class or _class_for_rules(target_rules) or "generic"
        )
    residual_findings = [
        _vuln_dict(v) for v in patched_vulns if v.rule_id in set(target_rules)
    ]

    store_path = (
        Path(store_dir) if store_dir is not None else default_cyber_store_dir()
    )
    result = CyberProofResult(
        verdict=INCONCLUSIVE,
        reason="proof did not complete",
        target=str(target_path),
        patched=str(patched_path),
        exploits=[str(path) for path in exploit_paths],
        target_sha256=_sha256_text(target_text),
        patched_sha256=_sha256_text(patched_text),
        exploit_sha256=[_sha256_text(code) for _, code in exploit_scripts],
        vuln_class=resolved_class,
        target_rules=target_rules,
        residual_findings=residual_findings,
    )

    baseline = _run_exploits_phase(
        target_text, exploit_scripts, aux_paths,
        cfg.timeout_sec, cfg.memory_limit_mb,
    )
    result.baseline = baseline
    if any(run["status"] == "error" for run in baseline):
        result.verdict = INCONCLUSIVE
        result.reason = "exploit run errored or timed out on the original target"
        return _finalize_result(result, store_path, started)
    if not all(run["status"] == "succeeded" for run in baseline):
        result.verdict = NOT_REPRODUCED
        result.reason = "exploit did not succeed on the original target"
        return _finalize_result(result, store_path, started)

    patched_runs = _run_exploits_phase(
        patched_text, exploit_scripts, aux_paths,
        cfg.timeout_sec, cfg.memory_limit_mb,
    )
    result.patched_runs = patched_runs
    if any(run["status"] == "succeeded" for run in patched_runs):
        result.verdict = BYPASSED
        result.reason = "at least one exploit still succeeds on the patched target"
        return _finalize_result(result, store_path, started)
    if any(run["status"] == "error" for run in patched_runs):
        result.verdict = INCONCLUSIVE
        result.reason = "patched exploit run errored or timed out"
        return _finalize_result(result, store_path, started)
    if not all(run["status"] == "failed" for run in patched_runs):
        result.verdict = INCONCLUSIVE
        result.reason = "patched exploit outcome was not a clean block"
        return _finalize_result(result, store_path, started)

    if regression is not None:
        regression_result = _run_regression_phase(
            patched_text, regression, aux_paths,
            cfg.timeout_sec, cfg.memory_limit_mb,
        )
        result.regression = regression_result
        if regression_result["status"] == "error":
            result.verdict = INCONCLUSIVE
            result.reason = "regression command errored or timed out"
            return _finalize_result(result, store_path, started)
        if regression_result["status"] != "succeeded":
            result.verdict = REGRESSION
            result.reason = "regression command failed on the patched target"
            return _finalize_result(result, store_path, started)

    original_lines = target_text.splitlines(keepends=True)
    patched_lines = patched_text.splitlines(keepends=True)
    raw_hunks = _change_hunks(target_text, patched_text)
    if not raw_hunks:
        result.verdict = WEAK_PROOF
        result.reason = "target and patched text are identical"
        result.mutation_status = "NO_MUTANTS"
        return _finalize_result(result, store_path, started)

    hunk_budget = raw_hunks[: cfg.mutation_budget]
    result.hunks_truncated = len(raw_hunks) > len(hunk_budget)
    for index, hunk in enumerate(hunk_budget):
        i1, i2 = hunk["i1"], hunk["i2"]
        j1, j2 = hunk["j1"], hunk["j2"]
        entry: Dict[str, Any] = {
            "index": index,
            "kind": hunk["tag"],
            "original_start": i1 + 1,
            "patched_start": j1 + 1,
            "original_lines": i2 - i1,
            "patched_lines": j2 - j1,
            "original_preview": _tail("".join(original_lines[i1:i2]), 200),
            "patched_preview": _tail("".join(patched_lines[j1:j2]), 200),
            "exploits": [],
        }
        reverted_text = _revert_hunk_text(original_lines, patched_lines, hunk)
        try:
            ast.parse(reverted_text, filename="reverted_target.py")
        except SyntaxError as exc:
            entry["status"] = "invalid"
            entry["error_tail"] = _tail(exc, 300)
            result.revert_hunks.append(entry)
            continue
        runs = _run_exploits_phase(
            reverted_text, exploit_scripts, aux_paths,
            cfg.timeout_sec, cfg.memory_limit_mb,
        )
        entry["exploits"] = runs
        entry["status"] = _mutant_status(runs)
        result.revert_hunks.append(entry)

    revert_errors = [
        hunk for hunk in result.revert_hunks if hunk["status"] == "error"
    ]
    runnable_hunks = [
        hunk for hunk in result.revert_hunks
        if hunk["status"] in ("reopened", "blocked")
    ]
    reopened_hunks = [
        hunk for hunk in result.revert_hunks if hunk["status"] == "reopened"
    ]
    if revert_errors:
        result.verdict = INCONCLUSIVE
        result.reason = "a reverted hunk run errored or timed out"
        return _finalize_result(result, store_path, started)
    if not runnable_hunks:
        result.verdict = INCONCLUSIVE
        result.reason = "no changed hunk could be reverted into valid Python"
        return _finalize_result(result, store_path, started)
    if not reopened_hunks:
        result.verdict = INCONCLUSIVE if result.hunks_truncated else WEAK_PROOF
        result.reason = (
            "revert mutation budget ended before any hunk reopened the exploit"
            if result.hunks_truncated
            else "no single changed hunk reopened the exploit; proof is not tied to the change"
        )
        return _finalize_result(result, store_path, started)

    changed_patched_lines: Set[int] = set()
    for hunk in raw_hunks:
        if hunk["tag"] in ("replace", "insert"):
            changed_patched_lines.update(
                range(hunk["j1"] + 1, hunk["j2"] + 1)
            )
    patched_bytes = patched_text.encode("utf-8")
    from saleha.core.verification.mutation_pin import mutants_for
    planned_mutants = mutants_for(patched_bytes, changed_patched_lines)
    result.mutants_truncated = len(planned_mutants) > cfg.mutation_budget
    for line_no, kind, new_line in planned_mutants[: cfg.mutation_budget]:
        rows = patched_bytes.split(b"\n")
        rows[line_no - 1] = new_line
        mutant_text = b"\n".join(rows).decode("utf-8")
        entry = {
            "line": line_no,
            "kind": kind,
            "mutated": new_line.decode("utf-8", "replace").strip(),
            "exploits": [],
        }
        try:
            ast.parse(mutant_text, filename="mutant_target.py")
        except SyntaxError as exc:
            entry["status"] = "invalid"
            entry["error_tail"] = _tail(exc, 300)
            result.mutants.append(entry)
            continue
        runs = _run_exploits_phase(
            mutant_text, exploit_scripts, aux_paths,
            cfg.timeout_sec, cfg.memory_limit_mb,
        )
        entry["exploits"] = runs
        entry["status"] = _mutant_status(runs)
        result.mutants.append(entry)

    mutant_errors = [
        mutant for mutant in result.mutants if mutant["status"] == "error"
    ]
    if mutant_errors:
        result.verdict = INCONCLUSIVE
        result.reason = "a code mutant run errored or timed out"
        result.mutation_status = "ERROR"
        return _finalize_result(result, store_path, started)
    result.mutation_status = "CHECKED" if result.mutants else "NO_MUTANTS"

    if residual_findings:
        result.verdict = PROVEN_WITH_RESIDUAL
        result.reason = (
            "exploit is blocked on the patch and the change is load-bearing, "
            "but the static scanner still flags the same rule"
        )
    else:
        result.verdict = PROVEN
        result.reason = (
            "all exploits reproduce on the original, are blocked on the patch, "
            "and a reverted hunk reopens the exploit"
        )

    if create_antibody:
        normalized_signatures = sorted({
            _norm_snippet(v.code_snippet)
            for v in original_vulns
            if v.rule_id in set(target_rules) and _norm_snippet(v.code_snippet)
        })
        if not normalized_signatures:
            normalized_signatures = sorted({
                _norm_snippet(line)
                for hunk in raw_hunks
                for line in original_lines[hunk["i1"]:hunk["i2"]]
                if _norm_snippet(line)
            })
        signature_blob = "\n".join(normalized_signatures)
        antibody_id = hashlib.sha256(
            f"{resolved_class}|{','.join(target_rules)}|{signature_blob}".encode("utf-8")
        ).hexdigest()[:24]
        antibody_record = {
            "format": ANTIBODY_FORMAT,
            "antibody_id": antibody_id,
            "vuln_class": resolved_class,
            "rule_ids": list(target_rules),
            "signatures": normalized_signatures,
            "source_file": str(target_path),
            "original_sha256": result.target_sha256,
            "patched_sha256": result.patched_sha256,
            "exploit_sha256": list(result.exploit_sha256),
            "residual_rules": sorted({item["rule_id"] for item in residual_findings}),
            "created_at": time.time(),
        }
        saved_antibody, created = _append_antibody_line(
            store_path / "antibodies.jsonl", antibody_record
        )
        result.antibody = saved_antibody
        result.antibody_created = created
        sweep_start = Path(sweep_root) if sweep_root is not None else target_path.parent
        result.sibling_hits = sweep_antibodies(
            sweep_start,
            [saved_antibody],
            exclude=[target_path.resolve(), patched_path.resolve()],
        )

    return _finalize_result(result, store_path, started)
