"""Honest Python-to-Rust Workspace Bridge for AIEP / AOR-CK.

Probes physical crate sources, Cargo/rustc/linker availability, and schema parity
between Python `AIEP`/`AORCKLiveBridge` and the native Rust crates. Executes
`cargo test` only when a linker is physically available; otherwise returns an
explicit failure report (never a fabricated pass).
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

CORE_AIEP_CRATES: tuple[str, ...] = (
    "aor-ck",
    "agent-memory-dag",
    "agent-runtime",
    "agent-inference-router",
    "agent-pcc-verifier",
)

EXPECTED_AOR_CK_SYMBOLS: tuple[str, ...] = (
    "PermissionKernel",
    "DependencyScheduler",
    "EventJournal",
    "VersionedStateStore",
    "CognitiveTransactionEngine",
    "CheckpointManager",
    "AgentLifecycleRecord",
    "Invariant I-05",
)


@dataclass
class ToolchainProbe:
    cargo_path: Optional[str]
    rustc_path: Optional[str]
    linker_path: Optional[str]
    can_link: bool
    detail: str


@dataclass
class CrateStatus:
    crate_name: str
    exists: bool
    cargo_toml_present: bool
    source_files: List[str] = field(default_factory=list)


@dataclass
class RustTestRunResult:
    crate_name: str
    executed: bool
    passed: bool
    exit_code: int
    reason: str
    stdout_tail: str = ""
    stderr_tail: str = ""


def _find_msvc_vcvars64() -> Optional[Path]:
    """Locates Visual Studio Build Tools vcvars64.bat when not already on PATH."""
    base = Path(r"C:\Program Files (x86)\Microsoft Visual Studio")
    if not base.exists():
        return None
    matches = sorted(base.glob(r"*\*\VC\Auxiliary\Build\vcvars64.bat"), reverse=True)
    return matches[0] if matches else None


def _find_msvc_link_exe() -> Optional[Path]:
    base = Path(r"C:\Program Files (x86)\Microsoft Visual Studio")
    if not base.exists():
        return None
    matches = sorted(base.glob(r"*\*\VC\Tools\MSVC\*\bin\Hostx64\x64\link.exe"), reverse=True)
    return matches[0] if matches else None


class AIEPRustWorkspaceBridge:
    """Connects Python AIEP orchestration checks to the physical Rust workspace."""

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = Path(repo_root)
        self.rust_root = self.repo_root / "rust"
        self.manifest_path = self.rust_root / "Cargo.toml"

    def probe_toolchain(self) -> ToolchainProbe:
        cargo = shutil.which("cargo")
        rustc = shutil.which("rustc")
        linker = (
            shutil.which("link")
            or shutil.which("lld-link")
            or shutil.which("gcc")
            or shutil.which("clang")
        )
        vcvars = _find_msvc_vcvars64()
        if not linker and vcvars is not None:
            found_link = _find_msvc_link_exe()
            linker = str(found_link) if found_link is not None else str(vcvars)
        can_link = bool(cargo and rustc and linker)
        if not cargo or not rustc:
            detail = "cargo or rustc missing from PATH"
        elif not linker:
            detail = "MSVC link.exe / gcc / clang / lld-link not found"
        else:
            detail = f"Toolchain ready ({linker})"
        return ToolchainProbe(
            cargo_path=cargo,
            rustc_path=rustc,
            linker_path=linker,
            can_link=can_link,
            detail=detail,
        )

    def inspect_crates(self, crate_names: Optional[List[str]] = None) -> Dict[str, CrateStatus]:
        targets = crate_names if crate_names is not None else list(CORE_AIEP_CRATES)
        results: Dict[str, CrateStatus] = {}
        for name in targets:
            crate_dir = self.rust_root / "crates" / name
            toml = crate_dir / "Cargo.toml"
            src_dir = crate_dir / "src"
            rs_files = (
                sorted(str(p.relative_to(self.repo_root)).replace("\\", "/") for p in src_dir.rglob("*.rs"))
                if src_dir.exists()
                else []
            )
            results[name] = CrateStatus(
                crate_name=name,
                exists=crate_dir.exists(),
                cargo_toml_present=toml.exists(),
                source_files=rs_files,
            )
        return results

    def verify_aor_ck_parity(self) -> Dict[str, bool]:
        """Checks physical Rust source files in `aor-ck` for expected runtime symbols."""
        src_dir = self.rust_root / "crates" / "aor-ck" / "src"
        if not src_dir.exists():
            return {sym: False for sym in EXPECTED_AOR_CK_SYMBOLS}
        combined = "\n".join(
            p.read_text(encoding="utf-8", errors="replace") for p in sorted(src_dir.glob("*.rs"))
        )
        return {sym: (sym in combined) for sym in EXPECTED_AOR_CK_SYMBOLS}

    def run_crate_tests(self, crate_name: str, timeout_s: float = 120.0) -> RustTestRunResult:
        """Runs `cargo test -p <crate_name>` only when linker is physically present."""
        if not self.manifest_path.exists():
            return RustTestRunResult(crate_name, False, False, 1, "rust/Cargo.toml not found")
        probe = self.probe_toolchain()
        if not probe.can_link:
            return RustTestRunResult(
                crate_name=crate_name,
                executed=False,
                passed=False,
                exit_code=1,
                reason=f"Cannot run cargo test: {probe.detail}",
            )
        path_linker = (
            shutil.which("link")
            or shutil.which("lld-link")
            or shutil.which("gcc")
            or shutil.which("clang")
        )
        vcvars = _find_msvc_vcvars64()
        if not path_linker and vcvars is not None:
            with tempfile.TemporaryDirectory(prefix="saleha_cargo_") as tmp_dir:
                runner = Path(tmp_dir) / "run_cargo_test.cmd"
                runner.write_text(
                    "@echo off\r\n"
                    f'call "{vcvars}" >nul\r\n'
                    f'"{probe.cargo_path}" test --manifest-path "{self.manifest_path}" -p {crate_name}\r\n',
                    encoding="utf-8",
                )
                proc = subprocess.run(
                    ["cmd.exe", "/c", str(runner)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    shell=False,
                    timeout=timeout_s,
                )
        else:
            proc = subprocess.run(
                [
                    str(probe.cargo_path),
                    "test",
                    "--manifest-path",
                    str(self.manifest_path),
                    "-p",
                    crate_name,
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                shell=False,
                timeout=timeout_s,
            )
        return RustTestRunResult(
            crate_name=crate_name,
            executed=True,
            passed=(proc.returncode == 0),
            exit_code=proc.returncode,
            reason="cargo test passed" if proc.returncode == 0 else "cargo test failed",
            stdout_tail=proc.stdout[-800:],
            stderr_tail=proc.stderr[-800:],
        )
