"""Keep Saleha's documents in step with its code, and version each of them.

Three mechanisms, none of which lets a model write a fact into the docs:

1. Generated regions. A doc marks a region with
   ``<!-- saleha:generated:NAME -->`` ... ``<!-- /saleha:generated:NAME -->``;
   ``sync`` re-renders it from the code (scanner rule catalog, governance
   controls, project version, repository counts, core public exports).
   ``docs/CLI_REFERENCE.md`` is generated whole.
2. Stale claims. Backticked ``saleha <command>`` mentions and repo paths are
   checked against the real CLI and filesystem, and reported with doc:line.
   They are reported, not rewritten: fixing prose needs judgment.
3. Document versions. ``docs/doc_versions.json`` records each managed doc's
   own SemVer and content hash; a doc whose content changed gets a patch bump
   and a ``doc-version`` stamp naming the Saleha version it describes.
"""

from __future__ import annotations

import ast
import datetime as _dt
import hashlib
import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[3]
MANIFEST_REL = "docs/doc_versions.json"
CLI_REFERENCE_REL = "docs/CLI_REFERENCE.md"

_REGION_RE = re.compile(
    r"(<!-- saleha:generated:(?P<name>[a-z0-9-]+) -->\n)(?P<body>.*?)(<!-- /saleha:generated:(?P=name) -->)",
    re.DOTALL,
)
_DOC_GLOBS = (
    "docs/*.md",
    "README.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "ARCHITECTURE.md",
    "PRODUCT_BRIEF.md",
    "SOUL.md",
)
_SKIP_WALK_DIRS = {
    ".git", ".venv", ".venv_train", ".venv_laya", "node_modules",
    "__pycache__", "target", "build", "dist", ".pytest_cache",
    ".ruff_cache", ".mypy_cache", ".next", ".turbo",
}


# ---------------------------------------------------------------- regions

def extract_region(text: str, name: str) -> Optional[str]:
    for m in _REGION_RE.finditer(text):
        if m.group("name") == name:
            return m.group("body")
    return None


def _render_security_rules(root: Path) -> str:
    from saleha.core.verification.security_scanner import RULE_CATALOG
    lines = ["| Rule ID | Severity | Language | Detects | Remediation |", "|---|---|---|---|---|"]
    for rid in sorted(RULE_CATALOG):
        r = RULE_CATALOG[rid]
        lines.append(f"| `{rid}` | {r.severity} | {r.language} | {r.title} | {r.remediation} |")
    return "\n".join(lines) + "\n"


def _render_controls(root: Path) -> str:
    from saleha.core.governance.controls import CONTROLS, load_baseline
    baseline = load_baseline()
    lines = ["| Control | What it checks | Ratchet baseline |", "|---|---|---|"]
    metric_of = {
        "GOV-SAST-TESTS": "untested_scanner_rules",
        "GOV-SUBPROCESS-TIMEOUT": "subprocess_without_timeout",
        "GOV-SUBPROCESS-ENCODING": "subprocess_text_without_encoding",
        "GOV-SAST-SELF": "high_sast_findings",
        "GOV-DOCS-STALE": "stale_doc_claims",
    }
    for c in CONTROLS:
        metric = metric_of.get(c.control_id)
        base = "-" if metric is None else (
            f"`{metric}` <= {baseline[metric]}" if metric in baseline else f"`{metric}` (not recorded)")
        lines.append(f"| `{c.control_id}` | {c.checks} | {base} |")
    return "\n".join(lines) + "\n"


def _render_version(root: Path) -> str:
    from saleha.core.governance.versioning import read_project_version
    return f"Saleha version: **{read_project_version(root) or 'unknown'}**\n"


def _walk_files(root: Path) -> List[str]:
    """Filesystem fallback for repositories without a git index."""
    found: List[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_WALK_DIRS]
        for name in filenames:
            rel = Path(dirpath, name).relative_to(root).as_posix()
            found.append(rel)
    return sorted(found)


def tracked_files(root: Path = REPO_ROOT) -> List[str]:
    """Repo-relative posix paths of tracked files (or files on disk without git).

    Uses ``git ls-files`` when the directory is a git worktree so generated
    counts describe the repository, not whichever virtualenv or build output
    happens to be lying around.
    """
    root = Path(root)
    if (root / ".git").exists():
        try:
            proc = subprocess.run(
                ["git", "-C", str(root), "ls-files", "-z"],
                capture_output=True,
                timeout=20,
            )
        except (OSError, subprocess.TimeoutExpired):
            proc = None
        if proc is not None and proc.returncode == 0:
            names = proc.stdout.decode("utf-8", errors="replace").split("\0")
            return sorted(name for name in names if name)
    return _walk_files(root)


def _child_counts(files: List[str], prefix: str) -> Dict[str, int]:
    """Count files grouped by the entry directly below ``prefix``."""
    counts: Dict[str, int] = {}
    for rel in files:
        if not rel.startswith(prefix):
            continue
        rest = rel[len(prefix):]
        if not rest:
            continue
        child = rest.split("/", 1)[0]
        counts[child] = counts.get(child, 0) + 1
    return counts


def _ordered_names(counts: Dict[str, int], preferred: tuple) -> List[str]:
    """Preferred order first, then unknown entries alphabetically."""
    known = [name for name in preferred if name in counts]
    extras = sorted(name for name in counts if name not in preferred)
    return known + extras


def _core_subpackages(files: List[str]) -> List[str]:
    """Names of directories directly under saleha/core/."""
    names = set()
    prefix = "saleha/core/"
    for rel in files:
        if not rel.startswith(prefix):
            continue
        parts = rel[len(prefix):].split("/")
        if len(parts) >= 2:
            names.add(parts[0])
    return sorted(names)


def _rust_members(root: Path) -> Optional[int]:
    cargo = root / "rust" / "Cargo.toml"
    if not cargo.is_file():
        return None
    try:
        import tomllib

        data = tomllib.loads(cargo.read_text(encoding="utf-8"))
        members = data.get("workspace", {}).get("members", [])
        return len(members) if isinstance(members, list) else None
    except (OSError, ValueError):
        return None


_TOP_LEVEL_ORDER = (
    "saleha", "apps", "rust", "souls", "scripts", ".agents", "packages",
    "contracts", "docs", ".claude", "templates", "examples", ".github",
    "editors", "bench", "generative-art", "notebooks", "saleha_projects", "tools",
)
_TOP_LEVEL_DESCRIPTIONS = {
    "saleha": "Python package -- the product",
    "apps": "TypeScript clients",
    "rust": "Rust workspace",
    "souls": "SoulSpec persona packages",
    "scripts": "Training, build and CI scripts",
    ".agents": "Agent rules, skills and the pre-commit gate",
    "packages": "Shared TypeScript libraries",
    "contracts": "Smart contracts -- CosmWasm + Solidity, see below",
    "docs": "Reference docs and a generated doc site",
    ".claude": "Claude Code rules (a pointer to AGENTS.md)",
    "templates": "`saleha new` project templates",
    "examples": "Runnable examples",
    ".github": "CI workflows",
    "editors": "VS Code extension",
    "bench": "Benchmark harness",
    "generative-art": "Generative-art assets",
    "notebooks": "Jupyter notebooks",
    "saleha_projects": "Sample generated projects",
    "tools": "Standalone maintenance scripts",
}


def _render_top_level(root: Path) -> str:
    files = tracked_files(root)
    top: Dict[str, int] = {}
    for rel in files:
        if "/" not in rel:
            continue
        top_name = rel.split("/", 1)[0]
        top[top_name] = top.get(top_name, 0) + 1
    app_count = len(_child_counts(files, "apps/"))
    rust_members = _rust_members(root)
    lines = []
    for name in _ordered_names(top, _TOP_LEVEL_ORDER):
        desc = _TOP_LEVEL_DESCRIPTIONS.get(name, "Top-level directory")
        if name == "apps":
            desc = f"TypeScript clients ({app_count} apps)"
        elif name == "rust" and rust_members is not None:
            desc = f"Rust workspace, {rust_members} members"
        lines.append(f"    {name + '/':<13}{top[name]:>5}   {desc}")
    return "\n".join(lines) + "\n"


_SALEHA_ORDER = (
    "tests", "core", "cli", "skills", "specs", "server", "tools", "harness",
    "sandbox", "experimental", "ci", "desktop", "agents", "services",
)
_SALEHA_ROOT_FILES = ("orchestrator.py", "main.py", "STRUCTURE.md", "__init__.py", "__main__.py")
_SALEHA_DESCRIPTIONS = {
    "tests": "The suite",
    "core": "subpackages, the bulk of the system (generated count below)",
    "cli": "Click CLI, TUI, REPL, dashboards",
    "skills": "`agent_*.md` persona specs + a few .py skills",
    "specs": "Markdown specs PAIRED with skills/ (one per persona)",
    "server": "REST/SSE HTTP API",
    "tools": "ToolForge output registry (see note below)",
    "harness": "Thin re-export layer over core/harness/",
    "sandbox": "Thin re-export layer over core/sandbox/",
    "services": "Task broker service",
    "experimental": "aionx/ and jarvis/ -- unwired experimental engines",
    "ci": "CI bot",
    "desktop": "Python side of the desktop integration",
    "agents": "Executable agent classes",
    "orchestrator.py": "The plan -> code -> test -> review pipeline",
    "main.py": "Entry point",
    "STRUCTURE.md": "Older structure doc, partly superseded by this one",
    "__init__.py": "Package init; version and lazy exports",
    "__main__.py": "`python -m saleha` entry point",
}


def _render_saleha_layout(root: Path) -> str:
    files = tracked_files(root)
    counts = _child_counts(files, "saleha/")
    dirs = {name: count for name, count in counts.items() if name not in _SALEHA_ROOT_FILES}
    lines = []
    for name in _ordered_names(dirs, _SALEHA_ORDER):
        desc = _SALEHA_DESCRIPTIONS.get(name, "Subdirectory")
        lines.append(f"    {name + '/':<13}{dirs[name]:>5}   {desc}")
    for name in _SALEHA_ROOT_FILES:
        if name in counts:
            desc = _SALEHA_DESCRIPTIONS.get(name, "Package file")
            lines.append(f"    {name:<13}{counts[name]:>5}   {desc}")
    return "\n".join(lines) + "\n"


_APPS_ORDER = ("marketplace", "desktop", "web", "landing")
_PACKAGES_ORDER = ("ui", "api", "core", "db", "auth", "cli")
_APPS_DESCRIPTIONS = {
    "marketplace": "Agent marketplace: browse, checkout, dashboard, evals",
    "desktop": "Tauri shell; launches the Python backend as a sidecar",
    "web": "Next.js app, calls the Python backend over HTTP",
    "landing": "Astro marketing site",
}
_PACKAGES_DESCRIPTIONS = {
    "ui": "Shared React/Tailwind components",
    "api": "tRPC routers for the web app's own endpoints",
    "core": "Shared TypeScript utilities",
    "db": "Prisma schema, for the web app's own data",
    "auth": "Session helpers",
    "cli": "TS CLI",
}


def _render_ts_layout(root: Path) -> str:
    files = tracked_files(root)
    lines = []
    for prefix, order, descriptions, fallback in (
        ("apps/", _APPS_ORDER, _APPS_DESCRIPTIONS, "Client app"),
        ("packages/", _PACKAGES_ORDER, _PACKAGES_DESCRIPTIONS, "Shared package"),
    ):
        counts = _child_counts(files, prefix)
        for name in _ordered_names(counts, order):
            desc = descriptions.get(name, fallback)
            lines.append(f"    {prefix + name:<18}{counts[name]:>5}   {desc}")
        if prefix == "apps/":
            lines.append("")
    return "\n".join(lines) + "\n"


def _render_core_subpackages(root: Path) -> str:
    subpackages = _core_subpackages(tracked_files(root))
    return f"{len(subpackages)} subpackages under `saleha/core/` (counted from `git ls-files`).\n"


def _all_entries(node: ast.AST) -> List[str]:
    """String entries from a literal ``__all__`` value expression."""
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return [elt.value for elt in node.elts
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str)]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _all_entries(node.left) + _all_entries(node.right)
    return []


def _public_names_in_init(path: Path) -> int:
    """Deterministic public-name count from a subpackage's ``__init__.py``.

    Imports populate ``dir(module)`` in process-order-dependent ways, so
    counting by importing is not stable enough for a freshness gate. This
    reads ``__all__`` when declared, otherwise public top-level bindings.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    exports: List[str] = []
    names: set = set()
    for node in tree.body:
        if isinstance(node, ast.Assign):
            is_all = any(isinstance(target, ast.Name) and target.id == "__all__"
                         for target in node.targets)
            if is_all:
                exports.extend(_all_entries(node.value))
                continue
            for target in node.targets:
                if isinstance(target, ast.Name) and not target.id.startswith("_"):
                    names.add(target.id)
                elif isinstance(target, (ast.Tuple, ast.List)):
                    for elt in target.elts:
                        if isinstance(elt, ast.Name) and not elt.id.startswith("_"):
                            names.add(elt.id)
        elif isinstance(node, ast.AnnAssign):
            if (isinstance(node.target, ast.Name)
                    and not node.target.id.startswith("_")
                    and node.value is not None):
                names.add(node.target.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not node.name.startswith("_"):
                names.add(node.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                if not bound.startswith("_"):
                    names.add(bound)
        elif isinstance(node, ast.ImportFrom):
            if node.module == "__future__":
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name
                if not bound.startswith("_"):
                    names.add(bound)
    if exports:
        return len({name for name in exports if not name.startswith("_")})
    return len(names)


def _render_core_public_counts(root: Path) -> str:
    lines = ["| Package | Public names |", "|---|---|"]
    core = root / "saleha" / "core"
    for name in _core_subpackages(tracked_files(root)):
        init = core / name / "__init__.py"
        if not init.is_file():
            value = "no `__init__.py`"
        else:
            try:
                value = str(_public_names_in_init(init))
            except (OSError, SyntaxError, UnicodeDecodeError) as exc:
                value = f"parse failed: {type(exc).__name__}"
        lines.append(f"| `{name}/` | {value} |")
    return "\n".join(lines) + "\n"


_RENDERERS = {
    "security-rules": _render_security_rules,
    "governance-controls": _render_controls,
    "project-version": _render_version,
    "architecture-top-level": _render_top_level,
    "architecture-saleha": _render_saleha_layout,
    "architecture-ts-packages": _render_ts_layout,
    "core-subpackages": _render_core_subpackages,
    "core-public-counts": _render_core_public_counts,
}


def render_region(name: str, root: Path = REPO_ROOT) -> str:
    return _RENDERERS[name](root)


def render_cli_reference() -> str:
    """Full text of docs/CLI_REFERENCE.md, from the live Click command tree."""
    import click

    from saleha.cli.commands import cli

    def params(cmd: click.Command) -> str:
        parts = []
        for p in cmd.params:
            if isinstance(p, click.Argument):
                parts.append(f"`<{(p.name or '').upper()}>`")
            elif isinstance(p, click.Option):
                parts.append(f"`{'/'.join(p.opts)}`")
                if not p.is_flag:
                    parts.append(f"`{(p.name or '').upper()}`")
        return " ".join(parts) if parts else "-"

    def describe(cmd: click.Command) -> str:
        line = (cmd.help or "").strip().splitlines()[0] if cmd.help else ""
        return line.replace("|", "\\|")

    out = ["# Saleha CLI Reference", "",
           "> Auto-generated by `python scripts/gen_cli_docs.py`; regenerate instead of editing.", "",
           "## Commands\n", "### All Commands\n",
           "| Command | Description | Options |", "|---|---|---|"]
    for name in sorted(cli.commands):
        c = cli.commands[name]
        if not isinstance(c, click.Group):
            out.append(f"| `saleha {name}` | {describe(c)} | {params(c)} |")
    out.append("")
    for gname in sorted(cli.commands):
        sub = cli.commands[gname]
        if isinstance(sub, click.Group):
            out += [f"#### `saleha {gname}` group\n", "| Sub-command | Description | Options |", "|---|---|---|"]
            for sname in sorted(sub.commands):
                sc = sub.commands[sname]
                out.append(f"| `saleha {gname} {sname}` | {describe(sc)} | {params(sc)} |")
            out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


# ---------------------------------------------------------------- versions

def _content_hash(text: str) -> str:
    """Hash of a doc without its own version stamp, so stamping is not a change."""
    stripped = _REGION_RE.sub(
        lambda m: "" if m.group("name") == "doc-version" else m.group(0), text)
    return hashlib.sha256(stripped.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def _bump_patch(version: str) -> str:
    major, minor, patch = (int(x) for x in version.split("."))
    return f"{major}.{minor}.{patch + 1}"


def load_manifest(root: Path = REPO_ROOT) -> Dict[str, dict]:
    path = root / MANIFEST_REL
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("documents", {})


# ---------------------------------------------------------------- sync

@dataclass
class DocChange:
    path: str
    regions_changed: List[str] = field(default_factory=list)
    unknown_regions: List[str] = field(default_factory=list)
    old_version: Optional[str] = None
    new_version: Optional[str] = None
    content_changed: bool = False
    new_text: str = ""


def managed_docs(root: Path = REPO_ROOT) -> List[Path]:
    """Docs with at least one generated region, plus the CLI reference."""
    seen: Dict[str, Path] = {}
    for pattern in _DOC_GLOBS:
        for p in sorted(root.glob(pattern)):
            text = p.read_text(encoding="utf-8", errors="replace")
            if _REGION_RE.search(text) or p.as_posix().endswith(CLI_REFERENCE_REL):
                seen[p.relative_to(root).as_posix()] = p
    return [seen[k] for k in sorted(seen)]


def _render_regions(text: str, root: Path, change: DocChange) -> str:
    """Re-render every known region except the version stamp."""
    def _sub(m: "re.Match[str]") -> str:
        name = m.group("name")
        if name == "doc-version":
            return m.group(0)  # stamped once the new version is known
        if name not in _RENDERERS:
            change.unknown_regions.append(name)
            return m.group(0)
        body = render_region(name, root)
        if body != m.group("body"):
            change.regions_changed.append(name)
        return m.group(1) + body + m.group(4)
    return _REGION_RE.sub(_sub, text)


def _stamp(text: str, stamp: str) -> str:
    return _REGION_RE.sub(
        lambda m: (m.group(1) + stamp + m.group(4)) if m.group("name") == "doc-version" else m.group(0),
        text)


def plan_sync(root: Path = REPO_ROOT, today: Optional[str] = None) -> List[DocChange]:
    """What `sync --apply` would change. Pure: writes nothing."""
    from saleha.core.governance.versioning import read_project_version

    today = today or _dt.date.today().isoformat()
    project_version = read_project_version(root) or "unknown"
    manifest = load_manifest(root)
    changes: List[DocChange] = []
    for path in managed_docs(root):
        rel = path.relative_to(root).as_posix()
        old_text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        change = DocChange(path=rel)

        if rel == CLI_REFERENCE_REL:
            new_text = render_cli_reference()
            if new_text != old_text:
                change.regions_changed.append("(whole file)")
        else:
            new_text = _render_regions(old_text, root, change)

        entry = manifest.get(rel)
        new_hash = _content_hash(new_text)
        if entry is None:
            change.content_changed, change.new_version, updated = True, "1.0.0", today
        else:
            change.old_version = entry.get("version")
            change.content_changed = entry.get("sha256") != new_hash
            if change.content_changed:
                change.new_version, updated = _bump_patch(entry["version"]), today
            else:
                change.new_version, updated = entry["version"], entry.get("updated", today)

        change.new_text = _stamp(new_text, f"Document version {change.new_version} -- describes "
                                           f"Saleha {project_version} -- updated {updated}\n")
        changes.append(change)
    return changes

def apply_sync(changes: List[DocChange], root: Path = REPO_ROOT,
               today: Optional[str] = None) -> List[str]:
    """Write changed docs and the manifest. Returns the paths written."""
    from saleha.core.governance.versioning import read_project_version, write_preserving_eol

    today = today or _dt.date.today().isoformat()
    manifest = load_manifest(root)
    written: List[str] = []
    for ch in changes:
        path = root / ch.path
        if path.read_text(encoding="utf-8").replace("\r\n", "\n") != ch.new_text:
            write_preserving_eol(path, ch.new_text)
            written.append(ch.path)
        if ch.content_changed:
            manifest[ch.path] = {"version": ch.new_version, "sha256": _content_hash(ch.new_text),
                                 "saleha_version": read_project_version(root), "updated": today}
    manifest_path = root / MANIFEST_REL
    payload = json.dumps({"_comment": "Written by `saleha governance docs --apply`.",
                          "documents": dict(sorted(manifest.items()))}, indent=2) + "\n"
    old = manifest_path.read_text(encoding="utf-8").replace("\r\n", "\n") if manifest_path.is_file() else None
    if payload != old:
        write_preserving_eol(manifest_path, payload)
        written.append(MANIFEST_REL)
    return written


# ---------------------------------------------------------------- stale claims

@dataclass
class StaleClaim:
    doc: str
    line: int
    claim: str
    reason: str


_BACKTICK_RE = re.compile(r"`([^`\n]+)`")
_DATED_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_PATH_RE = re.compile(r"^[A-Za-z0-9_.\-]+(/[A-Za-z0-9_.\-]+)+/?$")
_EXTS = (".py", ".md", ".toml", ".json", ".yml", ".yaml", ".rs", ".ts", ".tsx", ".js", ".sh", ".txt", ".html")


def _cli_names() -> Dict[str, Optional[set]]:
    import click

    from saleha.cli.commands import cli
    names: Dict[str, Optional[set]] = {}
    for name, cmd in cli.commands.items():
        names[name] = set(cmd.commands) if isinstance(cmd, click.Group) else None
    return names


def find_stale_claims(root: Path = REPO_ROOT) -> List[StaleClaim]:
    """Backticked `saleha <cmd>` and repo paths in docs that do not exist."""
    commands = _cli_names()
    claims: List[StaleClaim] = []
    for pattern in _DOC_GLOBS:
        for doc in sorted(root.glob(pattern)):
            rel = doc.relative_to(root).as_posix()
            if _DATED_RE.search(doc.name):
                continue  # a dated review records the tree as it was that day
            in_fence = False
            for lineno, line in enumerate(doc.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if line.lstrip().startswith("```"):
                    in_fence = not in_fence
                    continue
                if in_fence:
                    continue
                for token in _BACKTICK_RE.findall(line):
                    token = token.strip()
                    reason = _check_command(token, commands) or _check_path(token, root, doc.parent)
                    if reason:
                        claims.append(StaleClaim(rel, lineno, token, reason))
    return claims


def _check_command(token: str, commands: Dict[str, Optional[set]]) -> Optional[str]:
    words = token.split()
    if len(words) < 2 or words[0] != "saleha" or words[1].startswith("-"):
        return None
    name = words[1]
    if not re.fullmatch(r"[a-z][a-z0-9-]*", name):
        return None  # placeholder such as <command>
    if name not in commands:
        return "no such CLI command"
    subs = commands[name]
    if (subs is not None and len(words) > 2 and re.fullmatch(r"[a-z][a-z0-9-]*", words[2])
            and words[2] not in subs):
        return f"no such `saleha {name}` sub-command"
    return None


def _check_path(token: str, root: Path, doc_dir: Path) -> Optional[str]:
    if not _PATH_RE.match(token) or "://" in token:
        return None
    if not (token.endswith("/") or token.endswith(_EXTS)):
        return None  # module paths, versions and the like
    if token.startswith(("~", "/")) or token.startswith(".saleha") or token.startswith(".ik"):
        return None  # user-home or runtime paths
    # Repo-relative, relative to the doc, or the saleha/core shorthand the
    # README uses ("rag/graph_rag.py").
    for base in (root, doc_dir, root / "saleha", root / "saleha" / "core"):
        if (base / token).exists():
            return None
    return "path does not exist"


# ---------------------------------------------------------------- freshness

@dataclass
class StaleRegion:
    doc: str
    region: str
    reason: str


def stale_generated_regions(root: Path = REPO_ROOT) -> List[StaleRegion]:
    """Generated regions (and the CLI reference) that differ from a fresh render.

    Unlike ``find_stale_claims``, these can be fixed mechanically: run
    ``saleha governance docs --apply``. A renderer that raises is reported as
    stale rather than hiding the failure.
    """
    root = Path(root)
    issues: List[StaleRegion] = []
    for path in managed_docs(root):
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        if rel == CLI_REFERENCE_REL:
            try:
                fresh = render_cli_reference()
            except Exception as exc:
                issues.append(StaleRegion(rel, "(whole file)",
                                          f"could not render: {type(exc).__name__}: {exc}"))
                continue
            if fresh != text:
                issues.append(StaleRegion(rel, "(whole file)", "CLI reference is stale"))
            continue
        for match in _REGION_RE.finditer(text):
            name = match.group("name")
            if name == "doc-version":
                continue  # version manifest, not a generated body
            if name not in _RENDERERS:
                issues.append(StaleRegion(rel, name, "unknown generated region"))
                continue
            try:
                fresh = render_region(name, root)
            except Exception as exc:
                issues.append(StaleRegion(rel, name,
                                          f"render failed: {type(exc).__name__}: {exc}"))
                continue
            if match.group("body") != fresh:
                issues.append(StaleRegion(rel, name, "generated region is stale"))
    return issues
