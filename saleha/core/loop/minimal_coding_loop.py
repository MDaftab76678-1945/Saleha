"""Lean, shell-first autonomous coding loop.

Why this exists alongside ``agentic_loop.py``:
Benchmarks such as SWE-bench and Terminal-Bench consistently show that a small,
high-signal, linear-history coding loop beats bloated multi-agent scaffolding
and giant tool tables -- especially on small local models where every extra
tool schema wastes attention and causes tool-selection errors.

Design invariants:
- Five core coding actions only: ``read_file``, ``patch_file``, ``write_file``,
  ``run_command``, and ``finish``.
- Shell commands execute through ``saleha.core.sandbox.command_runner``
  (policy-screened, sanitized env, workspace-confined cwd, bounded timeout,
  credential redaction).
- ``patch_file`` requires an exact unique match and rejects Python edits that
  introduce syntax errors without touching the file on disk.
- ``finish`` is rejected whenever files changed and the verification command
  did not return exit code ``0``.
- ``verified=True`` is ONLY set from an actual exit code ``0`` verification run.
- Duplicate calls and repeated identical errors trigger an explicit pivot hint
  so loops do not stall burning tokens.
"""

from __future__ import annotations

import ast
import contextlib
import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple

from saleha.core.loop.lenient_json import extract_call_object
from saleha.core.sandbox.command_runner import CommandPolicy, execute_command

SYSTEM_PROMPT = """You are a focused software engineer working inside a repository.
Reply with ONE action per turn using a single ```tool_call JSON block:

```tool_call
{"tool": "<name>", "args": {...}}
```

Available tools (use exact argument names):
- read_file: {"path": "<rel path>", "start_line": 1, "end_line": 200}
- patch_file: {"path": "<rel path>", "search": "<exact unique existing text>", "replace": "<new text>"}
- write_file: {"path": "<rel path>", "content": "<full file text>"}
- run_command: {"command": "<single-line command>", "cwd": "<optional rel dir>", "timeout_sec": 30}
- finish: {"summary": "<concise factual summary>"}

Rules:
1. Inspect the relevant file or failing test before editing.
2. Make the smallest surgical edit that fixes the root cause.
3. Run tests/checks before calling finish; never guess or invent outputs.
4. Never call the same tool with identical arguments twice in a row.
"""

_JSON_FINISH_RE = re.compile(r"```(?:json)?\s*(\{.*?\"finish\".*?\})\s*```", re.DOTALL)

# Constrained decoding schema for providers that support it (e.g. Ollama's
# `format` parameter). Eliminates malformed JSON / prose chatter on 3B-8B models.
TOOL_CALL_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "tool": {
            "type": "string",
            "enum": ["read_file", "patch_file", "write_file", "run_command", "finish"],
        },
        "args": {"type": "object"},
    },
    "required": ["tool", "args"],
}

_PY_FRAME_RE = re.compile(r'File "([^"]+\.py)", line (\d+)')
_PYTEST_LOC_RE = re.compile(r'([A-Za-z0-9_./\\-]+\.py):(\d+):')


def _is_test_rel(rel_posix: str) -> bool:
    name = rel_posix.rsplit("/", 1)[-1].lower()
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or "/tests/" in rel_posix.lower()
        or rel_posix.lower().startswith("tests/")
    )


class LoopModel(Protocol):
    """Minimal protocol satisfied by BaseAgent and lightweight test doubles."""

    def think(
        self,
        prompt: str,
        previous_error_reflexion: Optional[str] = None,
        complexity_score: float = 0.0,
        disable_reasoning: bool = False,
        **kwargs: Any,
    ) -> Any:
        ...


@dataclass
class MinimalStep:
    step: int
    tool: str
    args: Dict[str, Any]
    observation: str
    failed: bool = False


@dataclass
class MinimalLoopResult:
    verified: bool = False
    finished: bool = False
    summary: str = ""
    stop_reason: str = ""
    steps: List[MinimalStep] = field(default_factory=list)
    files_changed: List[str] = field(default_factory=list)
    verify_exit_code: Optional[int] = None
    verify_output: str = ""
    seconds: float = 0.0


def _truncate_middle(text: str, max_chars: int) -> str:
    """Keep head and tail of long outputs (tracebacks live at the tail)."""
    if len(text) <= max_chars:
        return text
    head = max_chars // 2 - 40
    tail = max_chars - head - 60
    dropped = len(text) - head - tail
    return (
        text[:head]
        + f"\n... [{dropped} chars trimmed from middle] ...\n"
        + text[-tail:]
    )


def _drop_pyc(path: Path) -> None:
    if path.suffix != ".py":
        return
    cache_dir = path.parent / "__pycache__"
    if not cache_dir.is_dir():
        return
    prefix = f"{path.stem}."
    for entry in cache_dir.iterdir():
        if entry.name.startswith(prefix) and entry.suffix == ".pyc":
            with contextlib.suppress(OSError):
                entry.unlink()


def _parse_action(response: Any) -> Optional[Tuple[str, Dict[str, Any]]]:
    """Extract (tool_name, args) from native tool_calls or fenced text."""
    native_calls = getattr(response, "tool_calls", None)
    if native_calls and isinstance(native_calls, list):
        first = native_calls[0]
        if isinstance(first, dict):
            name = str(first.get("name") or first.get("tool") or "").strip()
            args = first.get("arguments")
            if args is None:
                args = first.get("args", {})
            if isinstance(args, str):
                with contextlib.suppress(json.JSONDecodeError):
                    args = json.loads(args)
            if name and isinstance(args, dict):
                return name, args

    raw = str(getattr(response, "content", response) or "")
    parsed = extract_call_object(raw)
    if parsed is not None:
        tool, args = parsed
        if isinstance(tool, str) and isinstance(args, dict):
            return tool.strip(), args

    match = _JSON_FINISH_RE.search(raw)
    if match:
        with contextlib.suppress(json.JSONDecodeError):
            obj = json.loads(match.group(1))
            if isinstance(obj, dict) and "finish" in obj:
                return "finish", {"summary": str(obj["finish"])}
    return None


class MinimalCodingLoop:
    """Minimal, honest, shell-first autonomous coding loop."""

    def __init__(
        self,
        agent: LoopModel,
        root_dir: str | Path = ".",
        *,
        max_steps: int = 16,
        max_observation_chars: int = 2400,
        max_history_turns: int = 8,
        verify_command: Optional[str] = None,
        allow_write: bool = True,
        allow_shell: bool = True,
        command_policy: Optional[CommandPolicy] = None,
        timeout_sec: float = 300.0,
        verify_timeout_sec: float = 120.0,
        temperature: Optional[float] = None,
        strategy_hint: str = "",
        use_json_schema: bool = True,
        auto_localize: bool = True,
    ) -> None:
        self.agent = agent
        self.root_dir = Path(root_dir).resolve()
        self.max_steps = max(1, int(max_steps))
        self.max_observation_chars = max(200, int(max_observation_chars))
        self.max_history_turns = max(2, int(max_history_turns))
        self.verify_command = verify_command
        self.allow_write = bool(allow_write)
        self.allow_shell = bool(allow_shell)
        self.command_policy = command_policy or CommandPolicy()
        self.timeout_sec = max(1.0, float(timeout_sec))
        self.verify_timeout_sec = max(1.0, float(verify_timeout_sec))
        self.temperature = temperature
        self.strategy_hint = strategy_hint.strip()
        self.use_json_schema = bool(use_json_schema)
        self.auto_localize = bool(auto_localize)

    def _resolve_workspace_path(self, rel_path: str) -> Path:
        if not rel_path or not isinstance(rel_path, str):
            raise ValueError("path must be a non-empty string")
        cleaned = rel_path.strip().replace("\\", "/")
        candidate = (self.root_dir / cleaned).resolve()
        try:
            candidate.relative_to(self.root_dir)
        except ValueError as exc:
            raise ValueError(f"path escapes workspace root: {rel_path}") from exc
        return candidate

    def _list_repo_files(self, limit: int = 60) -> List[str]:
        """Return compact sorted workspace-relative file paths for orientation."""
        ignore = {
            ".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
            ".venv", ".venv_train", ".venv_laya", "venv", "node_modules",
            "target", "build", "dist", ".turbo", ".next",
        }
        files: List[str] = []
        for dirpath, dirnames, filenames in os.walk(self.root_dir):
            dirnames[:] = sorted(d for d in dirnames if d not in ignore)
            for name in sorted(filenames):
                full = Path(dirpath) / name
                rel = full.relative_to(self.root_dir).as_posix()
                files.append(rel)
                if len(files) >= limit:
                    return files
        return files

    def _read_file(self, args: Dict[str, Any]) -> Tuple[str, bool]:
        try:
            target = self._resolve_workspace_path(str(args.get("path", "")))
        except ValueError as exc:
            return f"ERROR: {exc}", True
        if not target.is_file():
            known = self._list_repo_files(limit=25)
            hint = f" Existing files: {', '.join(known)}" if known else ""
            return f"ERROR: file not found: {args.get('path')}.{hint}", True

        start_raw = args.get("start_line", 1)
        end_raw = args.get("end_line", 200)
        try:
            start_line = max(1, int(start_raw))
            end_line = max(start_line, int(end_raw))
        except (TypeError, ValueError):
            return "ERROR: start_line and end_line must be integers", True

        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        total = len(lines)
        sliced = lines[start_line - 1 : end_line]
        numbered = "\n".join(
            f"{idx:4d}: {line}" for idx, line in enumerate(sliced, start=start_line)
        )
        rel = target.relative_to(self.root_dir).as_posix()
        header = f"[{rel} lines {start_line}-{min(end_line, total)} of {total}]\n"
        return header + numbered, False

    def _validate_python_syntax(self, path: Path, content: str) -> Optional[str]:
        if path.suffix != ".py":
            return None
        try:
            ast.parse(content, filename=str(path))
        except SyntaxError as exc:
            return f"SyntaxError at line {exc.lineno}: {exc.msg}"
        return None

    def _closest_match_hint(self, text_lf: str, search_lf: str) -> str:
        """Show the closest real lines from the file when a patch search misses."""
        import difflib

        needle = next((ln.strip() for ln in search_lf.splitlines() if ln.strip()), "")
        if not needle:
            return ""
        lines = text_lf.splitlines()
        best_idx = -1
        best_ratio = 0.0
        for idx, line in enumerate(lines):
            stripped = line.strip()
            if not stripped:
                continue
            ratio = difflib.SequenceMatcher(None, needle, stripped).ratio()
            if ratio > best_ratio:
                best_ratio = ratio
                best_idx = idx
        if best_idx < 0 or best_ratio < 0.45:
            return ""
        start = max(0, best_idx - 2)
        end = min(len(lines), best_idx + 3)
        snippet = "\n".join(
            f"{i + 1:4d}: {lines[i]}" for i in range(start, end)
        )
        return f"\nClosest lines in file (lines {start + 1}-{end}):\n{snippet}"

    def _match_indentation_forgiving(
        self, original_lf: str, search_lf: str, replace_lf: str
    ) -> Optional[str]:
        """Try unique line-stripped match while preserving original base indentation."""
        orig_lines = original_lf.splitlines()
        search_lines = search_lf.splitlines()
        if not search_lines:
            return None
        search_stripped = [ln.strip() for ln in search_lines]
        if not any(search_stripped):
            return None

        n_s = len(search_stripped)
        hits: List[int] = []
        for i in range(len(orig_lines) - n_s + 1):
            window = [orig_lines[i + j].strip() for j in range(n_s)]
            if window == search_stripped:
                hits.append(i)
        if len(hits) != 1:
            return None

        idx = hits[0]
        # Compute indentation delta between first non-empty matched file line
        # and first non-empty search line.
        orig_anchor = next(
            (orig_lines[idx + j] for j in range(n_s) if orig_lines[idx + j].strip()),
            "",
        )
        search_anchor = next((ln for ln in search_lines if ln.strip()), "")
        orig_indent = len(orig_anchor) - len(orig_anchor.lstrip(" "))
        search_indent = len(search_anchor) - len(search_anchor.lstrip(" "))
        delta = orig_indent - search_indent

        reindented: List[str] = []
        for rln in replace_lf.splitlines():
            if not rln.strip():
                reindented.append("")
            elif delta >= 0:
                reindented.append((" " * delta) + rln)
            else:
                cur_lead = len(rln) - len(rln.lstrip(" "))
                drop = min(cur_lead, -delta)
                reindented.append(rln[drop:])

        trailing = "\n" if original_lf.endswith("\n") else ""
        merged = orig_lines[:idx] + reindented + orig_lines[idx + n_s :]
        return "\n".join(merged) + trailing

    def _patch_file(
        self, args: Dict[str, Any], changed: set[str]
    ) -> Tuple[str, bool]:
        if not self.allow_write:
            return "ERROR: write access is disabled", True
        try:
            target = self._resolve_workspace_path(str(args.get("path", "")))
        except ValueError as exc:
            return f"ERROR: {exc}", True
        if not target.is_file():
            return f"ERROR: file not found: {args.get('path')}", True

        search = args.get("search")
        replace = args.get("replace")
        if not isinstance(search, str) or not search:
            return "ERROR: search must be a non-empty string", True
        if not isinstance(replace, str):
            return "ERROR: replace must be a string", True

        raw_bytes = target.read_bytes()
        newline = "\r\n" if b"\r\n" in raw_bytes else "\n"
        original_lf = raw_bytes.decode("utf-8", errors="replace").replace("\r\n", "\n")
        search_lf = search.replace("\r\n", "\n")
        replace_lf = replace.replace("\r\n", "\n")

        updated_lf: Optional[str] = None
        count = original_lf.count(search_lf)
        if count == 1:
            updated_lf = original_lf.replace(search_lf, replace_lf, 1)
        elif count > 1:
            return f"ERROR: search block matched {count} times; provide more context", True
        else:
            updated_lf = self._match_indentation_forgiving(original_lf, search_lf, replace_lf)
            if updated_lf is None:
                hint = self._closest_match_hint(original_lf, search_lf)
                return f"ERROR: search block not found in file.{hint}", True

        syntax_err = self._validate_python_syntax(target, updated_lf)
        if syntax_err is not None:
            return f"ERROR: patch rejected (file untouched): {syntax_err}", True

        with target.open("w", encoding="utf-8", newline=newline) as fh:
            fh.write(updated_lf)
        _drop_pyc(target)
        rel = target.relative_to(self.root_dir).as_posix()
        changed.add(rel)
        return f"OK: patched {rel}", False

    def _write_file(
        self, args: Dict[str, Any], changed: set[str]
    ) -> Tuple[str, bool]:
        if not self.allow_write:
            return "ERROR: write access is disabled", True
        try:
            target = self._resolve_workspace_path(str(args.get("path", "")))
        except ValueError as exc:
            return f"ERROR: {exc}", True
        content = args.get("content")
        if not isinstance(content, str):
            return "ERROR: content must be a string", True

        syntax_err = self._validate_python_syntax(target, content)
        if syntax_err is not None:
            return f"ERROR: write rejected (file untouched): {syntax_err}", True

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        _drop_pyc(target)
        rel = target.relative_to(self.root_dir).as_posix()
        changed.add(rel)
        return f"OK: wrote {rel} ({len(content)} chars)", False

    def _run_command(self, args: Dict[str, Any]) -> Tuple[str, bool, Optional[int]]:
        if not self.allow_shell:
            return "ERROR: shell execution is disabled", True, None
        command = str(args.get("command", "")).strip()
        if not command:
            return "ERROR: command must be a non-empty string", True, None
        cwd = str(args.get("cwd", "") or "")
        try:
            timeout_sec = float(args.get("timeout_sec", 30.0))
        except (TypeError, ValueError):
            timeout_sec = 30.0

        res = execute_command(
            command,
            root_dir=self.root_dir,
            cwd=cwd,
            timeout_sec=timeout_sec,
            policy=self.command_policy,
        )
        if not res.started:
            reason = res.reason or res.stderr or "command refused by policy"
            return f"ERROR: command denied: {reason}", True, None
        parts = [f"exit_code: {res.exit_code}"]
        if res.timed_out:
            parts.append("timed_out: True")
        if res.stdout:
            parts.append(f"stdout:\n{res.stdout}")
        if res.stderr:
            parts.append(f"stderr:\n{res.stderr}")
        failed = bool(res.timed_out or res.exit_code != 0)
        return "\n".join(parts), failed, res.exit_code

    def _run_verifier(self) -> Tuple[bool, Optional[int], str]:
        if not self.verify_command:
            return False, None, "no verify_command configured"
        res = execute_command(
            self.verify_command,
            root_dir=self.root_dir,
            timeout_sec=self.verify_timeout_sec,
            policy=self.command_policy,
        )
        if not res.started:
            msg = res.reason or res.stderr or "verifier denied by policy"
            return False, None, msg
        combined = "\n".join(p for p in (res.stdout, res.stderr) if p).strip()
        passed = bool(not res.timed_out and res.exit_code == 0)
        return passed, res.exit_code, _truncate_middle(combined, self.max_observation_chars)

    def _localize_failure_context(self) -> Tuple[str, Optional[Tuple[bool, Optional[int], str]]]:
        """Run verify_command once (0 LLM tokens) and slice the failing source lines."""
        if not self.verify_command or not self.auto_localize:
            return "", None
        v_passed, v_code, v_out = self._run_verifier()
        if v_passed:
            return "", (v_passed, v_code, v_out)

        raw_hits: List[Tuple[str, int]] = []
        for match in _PY_FRAME_RE.finditer(v_out):
            raw_hits.append((match.group(1), int(match.group(2))))
        for match in _PYTEST_LOC_RE.finditer(v_out):
            raw_hits.append((match.group(1), int(match.group(2))))

        src_slices: List[str] = []
        seen_files: set[str] = set()
        resolved_hits: List[Tuple[Path, str, int]] = []
        for raw_path, lineno in raw_hits:
            cand = Path(raw_path)
            if not cand.is_absolute():
                cand = (self.root_dir / raw_path.replace("\\", "/")).resolve()
            else:
                cand = cand.resolve()
            try:
                rel = cand.relative_to(self.root_dir).as_posix()
            except ValueError:
                continue
            if cand.is_file():
                resolved_hits.append((cand, rel, lineno))

        # Follow local imports (BFS up to 2 hops, capped) starting from any
        # failing test file AND localized source files. An AssertionError only
        # names test_cart.py; the real bug often sits in billing/cart.py ->
        # billing/discount.py (2 hops away).
        test_files = [cand for cand, rel, _ in resolved_hits if _is_test_rel(rel)]
        known_src = {rel for _, rel, _ in resolved_hits if not _is_test_rel(rel)}
        frontier: List[Tuple[Path, int]] = [(tf, 0) for tf in test_files]
        for cand, rel, _ in list(resolved_hits):
            if not _is_test_rel(rel):
                frontier.append((cand, 1))
        visited_ast: set[Path] = set()
        while frontier and len(known_src) < 4:
            cur_file, depth = frontier.pop(0)
            if cur_file in visited_ast or depth >= 2:
                continue
            visited_ast.add(cur_file)
            try:
                tree = ast.parse(cur_file.read_text(encoding="utf-8", errors="replace"))
            except (OSError, SyntaxError):
                continue
            mod_names: List[str] = []
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    mod_names.append(node.module)
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        mod_names.append(alias.name)
            for mod in mod_names:
                rel_py = Path(*mod.split(".")).with_suffix(".py")
                for candidate in (
                    (self.root_dir / rel_py).resolve(),
                    (cur_file.parent / rel_py).resolve(),
                ):
                    try:
                        rel_cand = candidate.relative_to(self.root_dir).as_posix()
                    except ValueError:
                        continue
                    if (
                        candidate.is_file()
                        and not _is_test_rel(rel_cand)
                        and rel_cand not in known_src
                    ):
                        resolved_hits.append((candidate, rel_cand, 1))
                        known_src.add(rel_cand)
                        frontier.append((candidate, depth + 1))
                        break

        # Prefer non-test source files first; include small source files in full
        # (<=80 lines) so the model never has to burn steps discovering context.
        ordered = sorted(resolved_hits, key=lambda item: (1 if _is_test_rel(item[1]) else 0))
        for cand, rel, lineno in ordered:
            if rel in seen_files or len(src_slices) >= 3:
                continue
            seen_files.add(rel)
            lines = cand.read_text(encoding="utf-8", errors="replace").splitlines()
            if not lines:
                continue
            if len(lines) <= 80:
                start, end = 1, len(lines)
            else:
                start = max(1, lineno - 20)
                end = min(len(lines), lineno + 20)
            numbered = "\n".join(
                f"{idx:4d}: {lines[idx - 1]}" for idx in range(start, end + 1)
            )
            src_slices.append(f"[{rel} lines {start}-{end} of {len(lines)}]\n{numbered}")

        parts = [f"Initial failing verification (exit_code={v_code}):\n{v_out[:1200]}"]
        if src_slices:
            parts.append("Localized code:\n" + "\n\n".join(src_slices))
        return "\n\n".join(parts), (v_passed, v_code, v_out)

    def _build_prompt(
        self,
        goal: str,
        history: List[str],
        extra_hint: str,
        localized_context: str = "",
    ) -> str:
        recent = history[-self.max_history_turns :]
        blocks = [SYSTEM_PROMPT]
        repo_files = self._list_repo_files(limit=50)
        if repo_files:
            blocks.append("Repository files:\n" + "\n".join(f"- {f}" for f in repo_files))
        blocks.append(f"Goal:\n{goal}")
        if self.strategy_hint:
            blocks.append(f"Approach:\n{self.strategy_hint}")
        if localized_context:
            blocks.append(localized_context)
        if recent:
            blocks.append("History:\n" + "\n\n".join(recent))
        if extra_hint:
            blocks.append(extra_hint)
        blocks.append("Respond with exactly one tool call JSON object now.")
        return "\n\n".join(blocks)

    def run(
        self,
        goal: str,
        on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> MinimalLoopResult:
        started = time.monotonic()
        result = MinimalLoopResult()
        changed: set[str] = set()
        history: List[str] = []
        seen_calls: Dict[str, int] = {}
        last_error_hash = ""
        same_error_count = 0
        parse_failures = 0
        verify_cache: Optional[Tuple[bool, Optional[int], str]] = None
        extra_hint = ""
        localized_context = ""
        if self.verify_command and self.auto_localize:
            localized_context, verify_cache = self._localize_failure_context()

        def emit(event: Dict[str, Any]) -> None:
            if on_event is not None:
                with contextlib.suppress(Exception):
                    on_event(event)

        for step_no in range(1, self.max_steps + 1):
            if time.monotonic() - started >= self.timeout_sec:
                result.stop_reason = "timeout"
                break

            prompt = self._build_prompt(goal, history, extra_hint, localized_context)
            extra_hint = ""
            think_kwargs: Dict[str, Any] = {"disable_reasoning": True}
            if self.temperature is not None:
                think_kwargs["temperature"] = self.temperature
            if self.use_json_schema:
                think_kwargs["response_format"] = TOOL_CALL_JSON_SCHEMA
            response = self.agent.think(prompt, **think_kwargs)
            if (
                getattr(response, "success", True) is False
                and not getattr(response, "tool_calls", None)
                and not str(getattr(response, "content", "") or "").strip()
            ):
                err = str(getattr(response, "error_message", "") or "provider call failed").strip()
                obs = f"ERROR: model call failed: {err}"
                result.steps.append(MinimalStep(step_no, "model_error", {}, obs, failed=True))
                result.stop_reason = "model_error"
                emit({"step": step_no, "tool": "model_error", "failed": True, "error": err[:200]})
                break

            parsed = _parse_action(response)
            if parsed is None:
                parse_failures += 1
                note = (
                    "ERROR: could not parse a valid ```tool_call JSON block. "
                    "Reply with exactly one fenced tool_call JSON object."
                )
                result.steps.append(MinimalStep(step_no, "parse_error", {}, note, failed=True))
                history.append(f"Step {step_no}: invalid format -> {note}")
                if parse_failures >= 3:
                    result.stop_reason = "repeated_parse_errors"
                    break
                continue
            parse_failures = 0

            tool_name, args = parsed
            call_key = hashlib.sha256(
                json.dumps([tool_name, args], sort_keys=True, default=str).encode("utf-8")
            ).hexdigest()[:16]

            if tool_name == "finish":
                if not result.steps:
                    obs = "REJECTED: run at least one inspection or test step before finish."
                    result.steps.append(MinimalStep(step_no, tool_name, args, obs, failed=True))
                    history.append(f"Step {step_no}: finish rejected -> {obs}")
                    continue

                if self.verify_command:
                    if verify_cache is None:
                        verify_cache = self._run_verifier()
                    v_passed, v_code, v_out = verify_cache
                    result.verify_exit_code = v_code
                    result.verify_output = v_out
                    if not v_passed:
                        obs = (
                            f"REJECTED: verification failed (exit_code={v_code}). "
                            f"Fix the failure before finishing:\n{v_out}"
                        )
                        result.steps.append(MinimalStep(step_no, tool_name, args, obs, failed=True))
                        history.append(f"Step {step_no}: finish rejected -> {obs}")
                        continue
                    result.verified = True

                result.finished = True
                result.summary = str(args.get("summary", "")).strip()
                result.stop_reason = "finished"
                result.steps.append(MinimalStep(step_no, tool_name, args, "OK: finished"))
                emit({"step": step_no, "tool": "finish", "verified": result.verified})
                break

            if tool_name in ("read_file", "patch_file", "write_file", "run_command"):
                if call_key in seen_calls and tool_name != "run_command":
                    obs = (
                        f"SKIPPED: duplicate call already executed at step {seen_calls[call_key]}. "
                        "Use the earlier output or take a different action."
                    )
                    result.steps.append(MinimalStep(step_no, tool_name, args, obs, failed=True))
                    history.append(f"Step {step_no}: {tool_name} -> {obs}")
                    extra_hint = "Pivot: try a different file, line range, or patch."
                    continue
                seen_calls[call_key] = step_no

            if tool_name == "read_file":
                obs, failed = self._read_file(args)
            elif tool_name == "patch_file":
                obs, failed = self._patch_file(args, changed)
                if not failed:
                    verify_cache = None
            elif tool_name == "write_file":
                obs, failed = self._write_file(args, changed)
                if not failed:
                    verify_cache = None
            elif tool_name == "run_command":
                obs, failed, _ = self._run_command(args)
            else:
                obs = f"ERROR: unknown tool '{tool_name}'. Allowed: read_file, patch_file, write_file, run_command, finish."
                failed = True

            obs = _truncate_middle(obs, self.max_observation_chars)
            result.steps.append(MinimalStep(step_no, tool_name, args, obs, failed=failed))
            history.append(f"Step {step_no}: {tool_name}({json.dumps(args, default=str)[:300]})\n{obs}")
            emit({"step": step_no, "tool": tool_name, "failed": failed})

            if failed:
                err_hash = hashlib.sha256(obs.encode("utf-8", errors="replace")).hexdigest()[:12]
                if err_hash == last_error_hash:
                    same_error_count += 1
                    if same_error_count >= 2:
                        extra_hint = (
                            "PIVOT REQUIRED: the exact same error repeated. "
                            "Re-read the target lines and change your approach."
                        )
                else:
                    last_error_hash = err_hash
                    same_error_count = 1
            else:
                last_error_hash = ""
                same_error_count = 0
        else:
            result.stop_reason = "max_steps"

        result.files_changed = sorted(changed)
        result.seconds = round(time.monotonic() - started, 3)
        return result
