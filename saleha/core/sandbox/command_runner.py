"""Policy-guarded workspace shell command runner for the coding agent.

The agent needs a real shell tool -- builds, linters, git inspection, project
scripts -- the same way frontier coding agents do. Giving a small model raw
``shell=True`` is not acceptable, so this module puts a deterministic policy
screen, environment sanitizer, workspace-confined cwd, bounded process-tree
timeout and secret redaction in front of every command.

The policy is a best-effort static screen, not an OS security boundary.
Dangerous system commands, nested shells, inline interpreter code, command
substitution, path traversal and protected-path deletions are refused before
anything is spawned. Output is checked for common credential shapes before it
heads back into the model transcript.
"""

from __future__ import annotations

import hashlib
import os
import re
import shlex
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from saleha.core.sandbox.bounded_run import run_bounded
from saleha.core.sandbox.environment_sanitizer import sanitize_environment

_TRUTHY = frozenset({"1", "true", "yes", "on"})

_NESTED_SHELLS = frozenset({
    "sh", "bash", "zsh", "dash", "ksh", "fish", "csh", "tcsh", "cmd",
    "powershell", "pwsh", "wsl", "eval", "source", "exec", "call", "start",
})
_WRAPPERS = frozenset({
    "env", "xargs", "nohup", "timeout", "watch", "parallel", "stdbuf",
    "chrt", "nice",
})
_PRIVILEGED = frozenset({"sudo", "su", "runas", "doas"})
_SYSTEM_DESTRUCTIVE = frozenset({
    "shutdown", "reboot", "halt", "poweroff", "logoff", "format", "diskpart",
    "fdisk", "mkfs", "mkfs.ext4", "bcdedit", "vssadmin", "reg", "sc", "netsh",
    "wmic", "takeown", "icacls", "cipher", "dd", "shred", "wipe",
})
_NETWORK_COMMANDS = frozenset({
    "curl", "wget", "ssh", "scp", "sftp", "ftp", "telnet", "nc", "ncat",
    "netcat", "socat", "aria2c", "bitsadmin", "invoke-webrequest",
    "invoke-restmethod", "start-bitstransfer",
})
_GIT_NETWORK_SUBCOMMANDS = frozenset({
    "clone", "fetch", "pull", "push", "ls-remote", "submodule",
})
_GIT_READ_SUBCOMMANDS = frozenset({
    "status", "diff", "log", "show", "rev-parse", "ls-files", "ls-tree",
    "blame", "branch", "tag", "remote", "describe", "shortlog", "grep",
    "cat-file", "show-ref", "for-each-ref", "name-rev", "merge-base",
    "rev-list", "help",
})
_INSTALL_SUBCOMMANDS: Dict[str, frozenset[str]] = {
    "pip": frozenset({"install", "download", "wheel"}),
    "pip3": frozenset({"install", "download", "wheel"}),
    "npm": frozenset({"install", "ci", "add", "update", "upgrade"}),
    "pnpm": frozenset({"install", "add", "update"}),
    "yarn": frozenset({"install", "add", "upgrade"}),
    "cargo": frozenset({"install", "fetch", "update"}),
    "go": frozenset({"get", "mod"}),
    "apt": frozenset({"install", "update", "upgrade"}),
    "apt-get": frozenset({"install", "update", "upgrade"}),
    "brew": frozenset({"install", "update", "upgrade"}),
    "winget": frozenset({"install", "update", "upgrade"}),
    "choco": frozenset({"install", "update", "upgrade"}),
    "gem": frozenset({"install", "update"}),
    "poetry": frozenset({"add", "install", "update"}),
    "uv": frozenset({"add", "sync"}),
    "dotnet": frozenset({"restore"}),
    "composer": frozenset({"install", "update", "require"}),
}
_MUTATING_COMMANDS = frozenset({
    "rm", "del", "erase", "rmdir", "rd", "mkdir", "md", "touch", "cp", "copy",
    "mv", "move", "ren", "rename", "ln", "mklink", "chmod", "chown",
    "truncate", "tee",
})
_CWD_COMMANDS = frozenset({"cd", "pushd", "popd", "chdir"})
_INLINE_FLAGS: Dict[str, frozenset[str]] = {
    "node": frozenset({"-e", "--eval", "-p", "--print"}),
    "deno": frozenset({"eval"}),
    "bun": frozenset({"-e", "--eval"}),
    "ruby": frozenset({"-e"}),
    "perl": frozenset({"-e"}),
    "php": frozenset({"-r"}),
}
_DELETION_COMMANDS = frozenset({
    "rm", "del", "erase", "rmdir", "rd", "remove-item", "ri",
})
_PROTECTED_EXACT = frozenset({
    "/", "/*", "~", "~/", ".", "..", "./", "../", "*", ".*", "$home",
    "%userprofile%", "%homepath%", "%systemroot%", "%windir%",
})
_PROTECTED_PREFIXES = (
    "/etc", "/usr", "/bin", "/sbin", "/boot", "/dev", "/proc", "/sys",
    "/var", "/lib", "/lib64", "/root", "/opt",
    "c:/windows", "c:/program files", "c:/program files (x86)",
    "c:/programdata",
)
_PROTECTED_WINDOWS_EXACT = frozenset({"c:", "c:/", "c:/users", "c:/users/"})

_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")
_FORK_BOMB_RE = re.compile(r":\s*\(\s*\)\s*\{")
_CMD_SUB_RE = re.compile(r"\$\(|`")
_ENV_EXPANSION_RE = re.compile(
    r"%[A-Za-z_][A-Za-z0-9_]*%"
    r"|\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})"
)
_RAW_DISK_RE = re.compile(
    r">\s*/dev/(?:sd|nvme|hd|mmcblk|disk)", re.IGNORECASE)
_PIPE_SHELL_RE = re.compile(
    r"\b(?:curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod|bitsadmin)"
    r"\b[^|]*\|\s*(?:sh|bash|zsh|dash|cmd|powershell|pwsh)\b",
    re.IGNORECASE,
)
_SYSTEM_WRITE_RE = re.compile(
    r">\s*(?:/(?:etc|usr|bin|sbin|boot|dev|proc|sys)/|[A-Za-z]:[\\/]Windows[\\/])",
    re.IGNORECASE,
)
_TRAVERSAL_RE = re.compile(
    r"(?:^|[\s/\\\"'=;|&])\.\.(?:[/\\]|$|[\s;&|])")

_SECRET_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}"), r"\1[REDACTED]"),
    (re.compile(r"\b(?:sk|rk)-[A-Za-z0-9_\-]{12,}\b"), "[REDACTED]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b"), "[REDACTED]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED]"),
    (re.compile(
        r"(?i)((?:api[_-]?key|secret|token|password|passwd)\s*[=:]\s*)"
        r"([^\s'\"]{4,})"), r"\1[REDACTED]"),
)


def is_local_only() -> bool:
    """Whether SALEHA_LOCAL_ONLY currently enforces offline execution."""
    return (os.getenv("SALEHA_LOCAL_ONLY") or "").strip().lower() in _TRUTHY


@dataclass(frozen=True)
class CommandPolicy:
    """Deterministic guard rails for shell execution."""

    allow_destructive: bool = False
    allow_network: Optional[bool] = None
    allow_git_write: bool = False
    max_command_chars: int = 2000
    max_timeout_sec: float = 300.0
    max_output_chars: int = 4000

    def __post_init__(self) -> None:
        if (not isinstance(self.max_command_chars, int)
                or isinstance(self.max_command_chars, bool)
                or self.max_command_chars < 32):
            raise ValueError("max_command_chars must be an int >= 32")
        if (not isinstance(self.max_timeout_sec, (int, float))
                or isinstance(self.max_timeout_sec, bool)
                or self.max_timeout_sec <= 0):
            raise ValueError("max_timeout_sec must be > 0")
        if (not isinstance(self.max_output_chars, int)
                or isinstance(self.max_output_chars, bool)
                or self.max_output_chars < 64):
            raise ValueError("max_output_chars must be an int >= 64")


@dataclass
class PolicyDecision:
    """Result of screening one command before spawning it."""

    allowed: bool
    risk: str
    reason: str = ""
    segments: List[str] = field(default_factory=list)


@dataclass
class CommandResult:
    """Physical outcome of one shell command attempt."""

    command: str
    allowed: bool
    risk: str
    reason: str = ""
    exit_code: Optional[int] = None
    timed_out: bool = False
    started: bool = False
    stdout: str = ""
    stderr: str = ""
    cwd: str = ""
    timeout_sec: float = 0.0
    duration_s: float = 0.0
    truncated: bool = False
    redacted: bool = False
    command_sha256: str = ""
    output_sha256: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "command": self.command,
            "allowed": self.allowed,
            "risk": self.risk,
            "reason": self.reason,
            "exit_code": self.exit_code,
            "timed_out": self.timed_out,
            "started": self.started,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "cwd": self.cwd,
            "timeout_sec": self.timeout_sec,
            "duration_s": round(self.duration_s, 4),
            "truncated": self.truncated,
            "redacted": self.redacted,
            "command_sha256": self.command_sha256,
            "output_sha256": self.output_sha256,
        }

    def observation(self) -> str:
        """Compact text handed to the agent model."""
        if not self.allowed:
            return (
                f"BLOCKED: command rejected by policy: {self.reason}\n"
                f"command: {self.command}"
            )
        exit_text = "none" if self.exit_code is None else str(self.exit_code)
        lines = [
            f"exit_code: {exit_text}",
            f"timed_out: {'true' if self.timed_out else 'false'}",
            f"started: {'true' if self.started else 'false'}",
            f"risk: {self.risk}",
            f"cwd: {self.cwd}",
            f"timeout_sec: {self.timeout_sec:g}",
            f"duration_s: {self.duration_s:.3f}",
        ]
        if self.redacted:
            lines.append("redacted: true")
        if not self.started and self.stderr:
            lines.append(f"error: {self.stderr}")
        lines.append("stdout:\n" + (self.stdout or "<empty>"))
        lines.append("stderr:\n" + (self.stderr or "<empty>"))
        return "\n".join(lines)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def _split_segments(command: str) -> List[str]:
    """Split on unquoted ; newline | & && || into command segments."""
    segments: List[str] = []
    buf: List[str] = []
    quote: Optional[str] = None
    # cmd.exe only treats double quotes as quoting; a single quote is an
    # ordinary character there, so treating it as a quote would let a
    # separator hide inside '...' from the screen but still run in cmd.
    quote_chars = ('"',) if os.name == "nt" else ("'", '"')
    index = 0
    while index < len(command):
        char = command[index]
        if quote is not None:
            buf.append(char)
            if char == quote:
                quote = None
            index += 1
            continue
        if char in quote_chars:
            quote = char
            buf.append(char)
            index += 1
            continue
        if char in (";", "\n"):
            segments.append("".join(buf))
            buf = []
            index += 1
            continue
        if char == "&":
            if index > 0 and command[index - 1] == ">":
                buf.append(char)
                index += 1
                continue
            segments.append("".join(buf))
            buf = []
            index += 2 if command[index:index + 2] == "&&" else 1
            continue
        if char == "|":
            segments.append("".join(buf))
            buf = []
            index += 2 if command[index:index + 2] == "||" else 1
            continue
        buf.append(char)
        index += 1
    if quote is not None:
        raise ValueError("unterminated quote in command")
    segments.append("".join(buf))
    return [segment.strip() for segment in segments if segment.strip()]


def _split_tokens(segment: str) -> List[str]:
    if os.name == "nt":
        try:
            raw = shlex.split(segment, posix=False)
        except ValueError:
            raw = segment.split()
        tokens: List[str] = []
        for token in raw:
            if len(token) >= 2 and token[0] == token[-1] == '"':
                token = token[1:-1]
            tokens.append(token)
        return tokens
    try:
        return shlex.split(segment, posix=True)
    except ValueError:
        return segment.split()


def _strip_assignments(tokens: Sequence[str]) -> List[str]:
    index = 0
    while index < len(tokens) and _ASSIGN_RE.match(tokens[index]):
        index += 1
    return list(tokens[index:])


def _command_name(token: str) -> str:
    base = token.strip().strip("'\"").replace("/", "\\").rsplit("\\", 1)[-1]
    base = base.lower()
    if base.endswith(".exe"):
        base = base[:-4]
    return base


def _protected_target(token: str) -> bool:
    target = token.strip().strip("'\"").replace("\\", "/").lower()
    if not target:
        return False
    if target in _PROTECTED_EXACT or target in _PROTECTED_WINDOWS_EXACT:
        return True
    if re.fullmatch(r"[a-z]:/?", target):
        return True
    for prefix in _PROTECTED_PREFIXES:
        if target == prefix or target.startswith(prefix + "/"):
            return True
    return False


def _git_parts(tokens: Sequence[str]) -> Tuple[str, List[str]]:
    index = 1
    while index < len(tokens):
        token = tokens[index]
        if token in ("-C", "--git-dir", "--work-tree"):
            index += 2
            continue
        if token.startswith("-"):
            index += 1
            continue
        break
    if index >= len(tokens):
        return "", []
    return tokens[index].lower(), list(tokens[index + 1:])


def _git_is_read(subcommand: str, rest: Sequence[str]) -> bool:
    if not subcommand:
        return True
    if subcommand in ("branch", "tag", "remote"):
        positional = [token for token in rest if not token.startswith("-")]
        if subcommand == "remote" and positional and positional[0].lower() in (
                "show", "get-url"):
            return True
        return not positional
    if subcommand == "config":
        return any(token in ("--get", "--get-all", "--list", "-l") for token in rest)
    return subcommand in _GIT_READ_SUBCOMMANDS


def _install_command(name: str, tokens: Sequence[str]) -> bool:
    if name in _INSTALL_SUBCOMMANDS:
        sub = tokens[1].lower() if len(tokens) > 1 else ""
        return sub in _INSTALL_SUBCOMMANDS[name]
    if name in ("python", "python3", "py") or name.startswith("python3."):
        for index, token in enumerate(tokens):
            if token == "-m" and index + 2 < len(tokens):
                module = tokens[index + 1].lower()
                sub = tokens[index + 2].lower()
                return (
                    module in _INSTALL_SUBCOMMANDS
                    and sub in _INSTALL_SUBCOMMANDS[module]
                )
    return False


def _inline_code_requested(name: str, tokens: Sequence[str]) -> bool:
    rest = list(tokens[1:])
    if name in ("python", "python3", "py") or name.startswith("python3."):
        for token in rest:
            if token == "--":
                break
            if token.startswith("-") and not token.startswith("--"):
                if "c" in token[1:].lower():
                    return True
        return False
    flags = _INLINE_FLAGS.get(name)
    if not flags:
        return False
    return any(token.lower() in flags for token in rest)


def _destructive_reason(
    name: str,
    tokens: Sequence[str],
    policy: CommandPolicy,
) -> str:
    args = list(tokens[1:])
    lowered = [token.lower() for token in args]
    if name in ("del", "erase"):
        slash_flags = {"/s", "/q", "/f", "/a", "/p", "/d", "/h", "/r"}
        targets = [
            token for token in args
            if not token.startswith("-") and token.lower() not in slash_flags
        ]
    else:
        targets = [token for token in args if not token.startswith("-")]
    if name == "find":
        if "-exec" in lowered or "-execdir" in lowered or "-ok" in lowered:
            return "find -exec is blocked by policy"
        if "-delete" in lowered and not policy.allow_destructive:
            return "find -delete is blocked by policy (allow_destructive=False)"
        return ""
    if name not in _DELETION_COMMANDS:
        return ""
    if any(_protected_target(target) for target in targets):
        return "deletion targets a protected path"
    if name == "rm":
        recursive = any(
            (token.startswith("-") and not token.startswith("--")
             and "r" in token[1:].lower())
            or token.lower() == "--recursive"
            for token in args
        )
        if recursive and not policy.allow_destructive:
            return "recursive delete is blocked by policy (allow_destructive=False)"
        return ""
    if name in ("rmdir", "rd"):
        recursive = any(
            token.lower() in ("/s", "-r", "-rf", "--recursive")
            for token in args
        )
        if recursive and not policy.allow_destructive:
            return "recursive directory delete is blocked by policy (allow_destructive=False)"
        return ""
    if name in ("del", "erase"):
        recursive = "/s" in lowered
        force_quiet = "/f" in lowered and "/q" in lowered
        if (recursive or force_quiet) and not policy.allow_destructive:
            return "force/recursive delete is blocked by policy (allow_destructive=False)"
        return ""
    if name in ("remove-item", "ri"):
        if any(token.lower() in ("-recurse", "-force", "-r", "-fo") for token in args):
            if not policy.allow_destructive:
                return "force/recursive delete is blocked by policy (allow_destructive=False)"
    return ""


_RISK_ORDER = {"safe": 0, "mutating": 1, "network": 2, "install": 3}


def evaluate_command(
    command: str,
    *,
    policy: Optional[CommandPolicy] = None,
) -> PolicyDecision:
    """Screen one shell command string without executing anything."""
    pol = policy or CommandPolicy()
    if not isinstance(command, str):
        return PolicyDecision(False, "blocked", "command must be a string")
    raw = command.strip()
    if not raw:
        return PolicyDecision(False, "blocked", "empty command")
    if len(raw) > pol.max_command_chars:
        return PolicyDecision(
            False, "blocked",
            f"command exceeds {pol.max_command_chars} characters",
        )
    if "\x00" in raw:
        return PolicyDecision(False, "blocked", "NUL byte in command")
    if _FORK_BOMB_RE.search(raw):
        return PolicyDecision(False, "blocked", "fork bomb pattern is blocked")
    if _CMD_SUB_RE.search(raw):
        return PolicyDecision(
            False, "blocked",
            "command substitution ($(...) or backticks) is not allowed",
        )
    if _ENV_EXPANSION_RE.search(raw):
        return PolicyDecision(
            False, "blocked",
            "environment variable expansion (%VAR% or $VAR) is not allowed; "
            "pass explicit values",
        )
    if _RAW_DISK_RE.search(raw):
        return PolicyDecision(False, "blocked", "raw disk redirection is blocked")
    if _SYSTEM_WRITE_RE.search(raw):
        return PolicyDecision(False, "blocked", "redirection into a system path is blocked")
    if _PIPE_SHELL_RE.search(raw):
        return PolicyDecision(False, "blocked", "downloaded content piped to a shell is blocked")
    if _TRAVERSAL_RE.search(raw):
        return PolicyDecision(False, "blocked", "path traversal ('../' or '..\\') in command is not allowed")
    try:
        segments = _split_segments(raw)
    except ValueError as exc:
        return PolicyDecision(False, "blocked", str(exc))
    if not segments:
        return PolicyDecision(False, "blocked", "empty command")

    local_only = is_local_only()
    network_denied = local_only or pol.allow_network is False
    denials: List[str] = []
    risks = ["safe"]

    for segment in segments:
        tokens = _strip_assignments(_split_tokens(segment))
        if not tokens:
            continue
        name = _command_name(tokens[0])
        if name in _CWD_COMMANDS:
            denials.append("cd/pushd/popd are not allowed; pass the cwd argument instead")
            continue
        if name in _NESTED_SHELLS:
            denials.append(f"nested shell command '{name}' is not allowed")
            continue
        if name in _WRAPPERS:
            denials.append(f"wrapper command '{name}' is not allowed")
            continue
        if name in _PRIVILEGED:
            denials.append(f"privileged command '{name}' is not allowed")
            continue
        if name in _SYSTEM_DESTRUCTIVE:
            denials.append(f"system destructive command '{name}' is blocked")
            continue
        if _inline_code_requested(name, tokens):
            denials.append(
                f"inline code via '{name}' is not allowed; use run_code or a script file"
            )
            continue
        if name in _NETWORK_COMMANDS:
            if network_denied:
                denials.append(f"network command '{name}' is disabled")
                continue
            risks.append("network")
        is_install = _install_command(name, tokens)
        if is_install:
            if network_denied:
                denials.append(f"package install command '{name}' requires network access")
                continue
            risks.append("install")
        if name == "git":
            subcommand, rest = _git_parts(tokens)
            if subcommand in _GIT_NETWORK_SUBCOMMANDS and network_denied:
                denials.append(f"network git command 'git {subcommand}' is disabled")
                continue
            if not _git_is_read(subcommand, rest) and not pol.allow_git_write:
                denials.append(
                    f"mutating git command 'git {subcommand}' is blocked; "
                    "read-only git commands only"
                )
                continue
            if not _git_is_read(subcommand, rest):
                risks.append("mutating")
            continue
        destructive = _destructive_reason(name, tokens, pol)
        if destructive:
            denials.append(destructive)
            continue
        if name in _MUTATING_COMMANDS or ">" in segment:
            risks.append("mutating")

    if denials:
        return PolicyDecision(
            False, "blocked", "; ".join(dict.fromkeys(denials)), segments)
    risk = max(risks, key=lambda value: _RISK_ORDER.get(value, 0))
    return PolicyDecision(True, risk, "", segments)


def redact_secrets(text: str) -> Tuple[str, int]:
    """Redact common credential shapes from output; returns (text, count)."""
    count = 0
    result = text
    for pattern, replacement in _SECRET_PATTERNS:
        result, found = pattern.subn(replacement, result)
        count += found
    return result, count


def _decode_partial(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _clip(text: str, limit: int) -> Tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    marker = f"\n...[truncated {len(text) - limit} chars]...\n"
    if limit <= len(marker) + 16:
        return text[:limit], True
    head = max(1, (limit - len(marker)) * 6 // 10)
    tail = max(1, limit - len(marker) - head)
    clipped = text[:head] + marker + text[-tail:]
    if len(clipped) > limit:
        clipped = clipped[:limit]
    return clipped, True


def _is_within(root: Path, path: Path) -> bool:
    try:
        root_text = os.path.normcase(str(root))
        path_text = os.path.normcase(str(path))
        return os.path.commonpath([root_text, path_text]) == root_text
    except ValueError:
        return False


def _resolve_cwd(root: Path, cwd: str) -> Path:
    text = str(cwd or "").strip()
    if not text:
        return root
    candidate = Path(text)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    if not resolved.is_dir():
        raise ValueError(f"cwd is not a directory: {resolved}")
    if not _is_within(root, resolved):
        raise ValueError(f"cwd escapes workspace root: {resolved}")
    return resolved


def execute_command(
    command: str,
    *,
    root_dir: Path | str,
    cwd: str = "",
    timeout_sec: float = 30.0,
    policy: Optional[CommandPolicy] = None,
    env: Optional[Mapping[str, str]] = None,
) -> CommandResult:
    """Run a screened command inside the workspace with a bounded timeout."""
    pol = policy or CommandPolicy()
    if (not isinstance(timeout_sec, (int, float))
            or isinstance(timeout_sec, bool)
            or timeout_sec <= 0):
        raise ValueError("timeout_sec must be > 0")
    root = Path(root_dir).resolve()
    if not root.is_dir():
        raise ValueError(f"root_dir is not a directory: {root}")
    if not isinstance(command, str):
        raise ValueError("command must be a string")
    resolved_cwd = _resolve_cwd(root, cwd)
    decision = evaluate_command(command, policy=pol)
    command_hash = _sha256_text(command)
    if not decision.allowed:
        return CommandResult(
            command=command,
            allowed=False,
            risk="blocked",
            reason=decision.reason,
            cwd=str(resolved_cwd),
            timeout_sec=min(float(timeout_sec), float(pol.max_timeout_sec)),
            command_sha256=command_hash,
        )
    effective_timeout = min(float(timeout_sec), float(pol.max_timeout_sec))
    allow_vars = {"PATHEXT"}
    clean_env = sanitize_environment(
        base_env=dict(env) if env is not None else None,
        allow_vars=allow_vars,
    )
    started_at = time.perf_counter()
    stdout = ""
    stderr = ""
    exit_code: Optional[int] = None
    timed_out = False
    started = False
    try:
        completed = run_bounded(
            command,
            cwd=str(resolved_cwd),
            timeout=effective_timeout,
            env=clean_env,
            shell=True,
        )
        started = True
        exit_code = int(completed.returncode)
        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
    except subprocess.TimeoutExpired as exc:
        started = True
        timed_out = True
        stdout = _decode_partial(exc.output)
        stderr = _decode_partial(exc.stderr)
        note = f"command timed out after {effective_timeout:g}s"
        stderr = f"{stderr}\n{note}" if stderr else note
    except OSError as exc:
        started = False
        stderr = str(exc)
    duration = time.perf_counter() - started_at
    redacted_stdout, redacted_count_a = redact_secrets(stdout)
    redacted_stderr, redacted_count_b = redact_secrets(stderr)
    stdout = redacted_stdout
    stderr = redacted_stderr
    stdout_clipped, truncated_a = _clip(stdout, pol.max_output_chars)
    stderr_clipped, truncated_b = _clip(stderr, pol.max_output_chars)
    return CommandResult(
        command=command,
        allowed=True,
        risk=decision.risk,
        exit_code=exit_code,
        timed_out=timed_out,
        started=started,
        stdout=stdout_clipped,
        stderr=stderr_clipped,
        cwd=str(resolved_cwd),
        timeout_sec=effective_timeout,
        duration_s=duration,
        truncated=truncated_a or truncated_b,
        redacted=bool(redacted_count_a or redacted_count_b),
        command_sha256=command_hash,
        output_sha256=_sha256_text(stdout_clipped + stderr_clipped),
    )
