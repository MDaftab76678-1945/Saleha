"""Honest Python-to-Rust workspace bridges for AIEP.

`AIEPRustWorkspaceBridge` probes the shared `rust/` workspace (`aor-ck` and
related crates). `AIEPNativeWorkspaceBridge` probes the standalone `aiep/`
workspace that implements the native AIEP execution core.

Both probe physical crate sources and Cargo/rustc/linker availability and run
`cargo test` only when a linker is physically available; otherwise they return
an explicit failure report (never a fabricated pass).
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import tomllib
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

AIEP_NATIVE_CRATES: tuple[str, ...] = (
    "aiep-core",
    "aiep-protocol",
    "aiep-genome",
    "aiep-ledger",
    "aiep-harness",
    "aiep-verifier",
    "aiep-experiment",
    "aiep-runtime",
    "aiep-server",
)

EXPECTED_NATIVE_HTTP_ROUTES: tuple[str, ...] = (
    "/health",
    "/tasks",
    "/tasks/:id",
    "/tasks/:id/formalize",
    "/tasks/:id/plan",
    "/tasks/:id/authorize",
    "/tasks/:id/schedule",
    "/tasks/:id/execute",
    "/tasks/:id/verify",
    "/tasks/:id/cancel",
    "/tasks/:id/suspend",
    "/tasks/:id/resume",
    "/tasks/:id/retry",
    "/tasks/:id/events",
    "/schedule/next",
    "/agents",
    "/agents/:id",
    "/agents/:id/health",
    "/agents/:id/shutdown",
    "/leases",
    "/leases/expire",
    "/audit",
)

EXPECTED_NATIVE_RUNTIME_SYMBOLS: tuple[str, ...] = (
    "pub async fn suspend_task",
    "pub async fn resume_task",
    "pub async fn schedule_task",
    "pub async fn execute_scheduled",
    "pub async fn apply_verification",
    "pub async fn expire_leases",
    "AttemptStatus::Suspended",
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


def _path_linker() -> Optional[str]:
    return (
        shutil.which("link")
        or shutil.which("lld-link")
        or shutil.which("gcc")
        or shutil.which("clang")
    )


def _run_cargo_test(
    subject: str,
    probe: ToolchainProbe,
    args: List[str],
    timeout_s: float,
) -> RustTestRunResult:
    """Runs one cargo test command, converting timeouts/start failures honestly."""
    vcvars = _find_msvc_vcvars64()
    try:
        if not _path_linker() and vcvars is not None:
            with tempfile.TemporaryDirectory(prefix="saleha_cargo_") as tmp_dir:
                runner = Path(tmp_dir) / "run_cargo_test.cmd"
                command_line = " ".join(f'"{arg}"' for arg in args)
                runner.write_text(
                    "@echo off\r\n"
                    f'call "{vcvars}" >nul\r\n'
                    f'"{probe.cargo_path}" {command_line}\r\n',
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
                [str(probe.cargo_path), *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                shell=False,
                timeout=timeout_s,
            )
    except subprocess.TimeoutExpired:
        return RustTestRunResult(
            crate_name=subject,
            executed=True,
            passed=False,
            exit_code=124,
            reason=f"cargo test timed out after {timeout_s:g}s",
        )
    except OSError as exc:
        return RustTestRunResult(
            crate_name=subject,
            executed=False,
            passed=False,
            exit_code=1,
            reason=f"cargo test could not start: {exc}",
        )
    return RustTestRunResult(
        crate_name=subject,
        executed=True,
        passed=(proc.returncode == 0),
        exit_code=proc.returncode,
        reason="cargo test passed" if proc.returncode == 0 else "cargo test failed",
        stdout_tail=proc.stdout[-800:],
        stderr_tail=proc.stderr[-800:],
    )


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
        args = ["test", "--manifest-path", str(self.manifest_path), "-p", crate_name]
        return _run_cargo_test(crate_name, probe, args, timeout_s)


class AIEPNativeWorkspaceBridge:
    """Inspects the standalone Rust `aiep/` workspace and runs its real tests."""

    def __init__(self, repo_root: Path, workspace_dir: str = "aiep") -> None:
        self.repo_root = Path(repo_root)
        self.workspace_root = self.repo_root / workspace_dir
        self.manifest_path = self.workspace_root / "Cargo.toml"
        self._toolchain = AIEPRustWorkspaceBridge(self.repo_root)

    def probe_toolchain(self) -> ToolchainProbe:
        return self._toolchain.probe_toolchain()

    def declared_members(self) -> List[str]:
        """Reads `[workspace].members` from the physical Cargo.toml."""
        if not self.manifest_path.exists():
            return []
        try:
            manifest = tomllib.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            return []
        members = manifest.get("workspace", {}).get("members", [])
        if not isinstance(members, list):
            return []
        return [member for member in members if isinstance(member, str)]

    @staticmethod
    def _package_name(member_dir: Path, toml_path: Path) -> str:
        if toml_path.exists():
            try:
                manifest = tomllib.loads(toml_path.read_text(encoding="utf-8"))
            except (OSError, tomllib.TOMLDecodeError):
                manifest = {}
            name = manifest.get("package", {}).get("name")
            if isinstance(name, str) and name:
                return name
        return member_dir.name

    def inspect_crates(self) -> Dict[str, CrateStatus]:
        """Returns manifest-backed workspace members with their physical `.rs` files."""
        results: Dict[str, CrateStatus] = {}
        for member in self.declared_members():
            member_dir = self.workspace_root / member
            toml_path = member_dir / "Cargo.toml"
            crate_name = self._package_name(member_dir, toml_path)
            rs_files: List[str] = []
            for base in (member_dir / "src", member_dir / "tests"):
                if not base.exists():
                    continue
                rs_files.extend(
                    sorted(str(p.relative_to(self.repo_root)).replace("\\", "/") for p in base.rglob("*.rs"))
                )
            results[crate_name] = CrateStatus(
                crate_name=crate_name,
                exists=member_dir.exists(),
                cargo_toml_present=toml_path.exists(),
                source_files=rs_files,
            )
        return results

    def verify_native_surfaces(self) -> Dict[str, bool]:
        """Checks declared crates, HTTP routes, runtime symbols, and migration file."""
        crates = self.inspect_crates()
        checks: Dict[str, bool] = {}
        for name in AIEP_NATIVE_CRATES:
            status = crates.get(name)
            checks[f"crate:{name}"] = bool(
                status is not None and status.exists and status.cargo_toml_present and status.source_files
            )
        server_src = self.workspace_root / "services" / "aiep-server" / "src" / "lib.rs"
        runtime_src = self.workspace_root / "crates" / "aiep-runtime" / "src" / "lib.rs"
        server_text = server_src.read_text(encoding="utf-8", errors="replace") if server_src.exists() else ""
        runtime_text = runtime_src.read_text(encoding="utf-8", errors="replace") if runtime_src.exists() else ""
        checks["routes:all"] = all(f'.route("{route}"' in server_text for route in EXPECTED_NATIVE_HTTP_ROUTES)
        checks["runtime:all_symbols"] = all(symbol in runtime_text for symbol in EXPECTED_NATIVE_RUNTIME_SYMBOLS)
        checks["migration:0001_init"] = (self.workspace_root / "migrations" / "0001_init.sql").exists()
        return checks

    def run_workspace_tests(
        self, package: Optional[str] = None, timeout_s: float = 300.0
    ) -> RustTestRunResult:
        """Runs `cargo test --workspace` (or `-p <package>`) when a linker exists."""
        subject = package or "aiep-workspace"
        if not self.manifest_path.exists():
            return RustTestRunResult(subject, False, False, 1, "aiep/Cargo.toml not found")
        probe = self.probe_toolchain()
        if not probe.can_link:
            return RustTestRunResult(
                crate_name=subject,
                executed=False,
                passed=False,
                exit_code=1,
                reason=f"Cannot run cargo test: {probe.detail}",
            )
        args = ["test", "--manifest-path", str(self.manifest_path)]
        if package:
            args.extend(["-p", package])
        else:
            args.append("--workspace")
        return _run_cargo_test(subject, probe, args, timeout_s)
