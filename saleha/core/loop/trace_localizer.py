"""
Saleha Core: stack-trace localization -- the source lines a failing test run
names, for any language whose test output prints file:line frames.

Coverage-based ranking (fault_localizer) needs pytest. Every other runner --
Jest, Vitest, node:test, go test, cargo test, JUnit -- still prints where it
failed. The frames that point into the repo's own source (not its tests, not
node_modules or the standard library) are where to look first; the nearest
one to the failure ranks highest.
"""

from __future__ import annotations

import os
import re
from typing import List, Optional, Tuple

from saleha.core.loop.fault_localizer import Suspect

_SKIP_DIRS = ("node_modules/", "site-packages/", "dist-packages/", "/usr/lib/", ".venv/", "venv/",
              "vendor/", "target/", "build/", "dist/", ".git/", "internal/")
_SOURCE_EXT = (".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts", ".go", ".rs",
               ".java", ".kt", ".rb", ".php", ".cs", ".c", ".cc", ".cpp", ".h", ".hpp", ".swift")
_FRAMES = [
    # Python traceback: most recent call last
    (re.compile(r'File "(?P<path>[^"]+)", line (?P<line>\d+)'), True),
    # pytest short traceback "path.py:12: in func" / "path.py:12: AssertionError"
    (re.compile(r"^(?P<path>[\w./\\:-]+\.py):(?P<line>\d+): "), True),
    # JS/TS: "at fn (path:12:5)", "at path:12:5", vitest "❯ path:12:5"
    (re.compile(r"(?:\bat\s+(?:[^\s(]+\s+)?\(?|❯\s+)(?:file://)?"
                r"(?P<path>/?[A-Za-z]:[\\/][^\s():]+?|[^\s():]+?):(?P<line>\d+):\d+\)?"), False),
    # Rust: "--> src/lib.rs:12:5", "panicked at src/lib.rs:12:5"
    (re.compile(r"(?:-->|panicked at)\s+(?P<path>(?:[A-Za-z]:(?=[\\/]))?[^\s:]+\.rs):(?P<line>\d+):\d+"), False),
    # Go: "\t/abs/path/x.go:12 +0x1d" and "x_test.go:12: message". The optional
    # drive keeps "C:" on Windows: without it the frame read as "\Users\...",
    # which Python 3.12 resolves against the current drive (D: on CI).
    (re.compile(r"(?P<path>(?:[A-Za-z]:(?=[\\/]))?[^\s:]+\.go):(?P<line>\d+)"), False),
    # Java/Kotlin/C#: "at pkg.Cls.method(Cls.java:12)", C# "at NS.Cls.M(Cls.cs:12)"
    (re.compile(r"\bat\s+[\w.$<>]+\((?P<path>[\w$]+\.(?:java|kt|cs)):(?P<line>\d+)\)"), False),
]


def _is_test_file(rel: str) -> bool:
    from saleha.core.loop.agentic_loop import _is_test_path
    name = rel.rsplit("/", 1)[-1]
    return (_is_test_path(rel) or re.search(r"(\.|_)(test|spec)\.[a-z]+$", name) is not None
            or name.endswith("_test.go") or "/__tests__/" in f"/{rel}"
            or name.lower().endswith(("tests.cs", "test.cs")))


def _resolve(root: str, raw: str) -> Optional[str]:
    """The repo-relative path a frame names, if it is a real file inside the repo."""
    path = raw.replace("\\", "/")
    if path.startswith("file://"):
        path = path[len("file://"):]
    if re.match(r"^/[A-Za-z]:/", path):          # file:///C:/x -> C:/x
        path = path[1:]
    root_n = os.path.normcase(os.path.realpath(root))
    cand = path if os.path.isabs(path) else os.path.join(root, path)
    try:
        full = os.path.realpath(cand)
    except (OSError, ValueError):
        return None
    if os.path.isfile(full) and os.path.normcase(full).startswith(root_n + os.sep):
        return os.path.relpath(full, os.path.realpath(root)).replace("\\", "/")
    if "/" not in path:            # Java frames name only the file: find it once in the repo
        needle = os.path.normcase(path)
        for dirpath, dirnames, files in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in ("node_modules", ".git", "build", "target")]
            hit = next((name for name in files if os.path.normcase(name) == needle), None)
            if hit is not None:
                return os.path.relpath(os.path.join(dirpath, hit), root).replace("\\", "/")
    return None


def suspects_from_output(root: str, output: str, top: int = 5) -> List[Suspect]:
    """Source frames from a failing run's output, nearest to the failure first."""
    found: List[Tuple[int, str, int]] = []      # (order key, rel path, line)
    go_test_files: List[str] = []
    for idx, raw_line in enumerate(output.splitlines()):
        for rx, last_is_nearest in _FRAMES:
            for m in rx.finditer(raw_line):
                raw = m.group("path")
                if not raw.lower().endswith(_SOURCE_EXT):
                    continue
                if any(s in raw.replace("\\", "/") for s in _SKIP_DIRS):
                    continue
                rel = _resolve(root, raw)
                if rel is None:
                    continue
                if _is_test_file(rel):
                    # go test prints only the _test.go frame, so the location of
                    # the real defect is missing; remember it for the fallback.
                    if rel.endswith("_test.go") and rel not in go_test_files:
                        go_test_files.append(rel)
                    continue
                # Python prints the failing frame last; JS/Go/Rust/Java first.
                found.append((-idx if last_is_nearest else idx, rel, int(m.group("line"))))
    if not found and go_test_files:
        return _go_package_suspects(root, go_test_files, top)
    found.sort(key=lambda f: f[0])
    out: List[Suspect] = []
    seen = set()
    for _key, rel, line in found:
        if (rel, line) in seen:
            continue
        seen.add((rel, line))
        code, span, func = _context(root, rel, line)
        out.append(Suspect(rel, line, round(1.0 / (len(out) + 1), 3), code, func, span))
        if len(out) >= top:
            break
    return out


_GO_FUNC = re.compile(r"(?m)^func\s+(?:\([^)]*\)\s*)?(?P<name>[A-Za-z_]\w*)\s*[\(\[]")


def _go_package_suspects(root: str, test_files: List[str], top: int = 5) -> List[Suspect]:
    """Declarations a Go test calls, when the trace names only the test.

    A Go assertion failure prints `add_test.go:7` and nothing else, so frame
    parsing correctly rejects it as a test file and is left with no suspect at
    all -- measured on a real one-line bug: `fix` reported "no suspect lines
    to search". The honest link left is the identifier the test uses, so the
    non-test declarations in the same package that the test names are the
    suspects, ranked by how many times the test mentions them.
    """
    ranked: List[Tuple[int, str, int]] = []
    seen_decls: set = set()
    for test_rel in test_files:
        pkg_dir = os.path.dirname(test_rel)
        try:
            with open(os.path.join(root, test_rel), "r", encoding="utf-8-sig",
                      errors="replace") as handle:
                test_src = handle.read()
            siblings = sorted(os.listdir(os.path.join(root, pkg_dir) if pkg_dir else root))
        except OSError:
            continue
        identifiers = re.findall(r"\b([A-Za-z_]\w*)\b", test_src)
        for name in siblings:
            if not name.endswith(".go") or name.endswith("_test.go"):
                continue
            rel = f"{pkg_dir}/{name}" if pkg_dir else name
            try:
                with open(os.path.join(root, rel), "r", encoding="utf-8-sig",
                          errors="replace") as handle:
                    src = handle.read()
            except OSError:
                continue
            for match in _GO_FUNC.finditer(src):
                decl = match.group("name")
                if (rel, decl) in seen_decls:
                    continue
                uses = identifiers.count(decl)
                if uses == 0:
                    continue
                seen_decls.add((rel, decl))
                line = src.count("\n", 0, match.start()) + 1
                ranked.append((-uses, rel, line))
    ranked.sort()
    out: List[Suspect] = []
    for _uses, rel, line in ranked[:top]:
        code, _span, _func = _context(root, rel, line)
        span = _go_func_span(root, rel, line)
        out.append(Suspect(rel, line, round(1.0 / (len(out) + 1), 3), code,
                           _go_decl_name(code), span))
    return out


def _go_decl_name(decl_code: str) -> str:
    match = _GO_FUNC.search(decl_code)
    return match.group("name") if match else ""


def _go_func_span(root: str, rel: str, decl_line: int) -> Tuple[int, int]:
    """(first, last) line of the function whose declaration is at decl_line.

    Brace counting ignores comments and string literals, which is honest about
    what it can do: in Go a stray brace in a string is possible, so this is a
    window, not a parse. It still beats a fixed +/-15 line box, which misses
    the body of any function longer than that.
    """
    try:
        with open(os.path.join(root, rel), "r", encoding="utf-8-sig",
                  errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return (decl_line, decl_line)
    depth = 0
    opened = False
    for index in range(decl_line - 1, min(len(lines), decl_line + 400)):
        for char in lines[index]:
            if char == "{":
                depth += 1
                opened = True
            elif char == "}":
                depth -= 1
        if opened and depth <= 0:
            return (decl_line, index + 1)
    return (decl_line, min(len(lines), decl_line + 40))



def _context(root: str, rel: str, line: int) -> Tuple[str, Tuple[int, int], str]:
    try:
        with open(os.path.join(root, rel), "r", encoding="utf-8-sig", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return "", (line, line), ""
    code = lines[line - 1].strip() if 0 < line <= len(lines) else ""
    if rel.endswith(".py"):
        from saleha.core.loop.fault_localizer import _enclosing_def
        func, span = _enclosing_def(os.path.join(root, rel), line)
        if func:
            return code, span, func
    return code, (max(1, line - 15), min(len(lines), line + 15)), ""
