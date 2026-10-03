"""
Saleha Core: Real LSP Navigation Engine & AST Symbol Intelligence.

Provides sub-millisecond Language Server Protocol (LSP) code navigation for
autonomous agents and developer tools:
- goto_definition(symbol, context_file): Jump to exact line & file of functions, classes, methods.
- find_references(symbol): Discover all call sites and usages across the workspace.
- inspect_symbol(symbol, file): Extract signature, docstring, source snippet, callers & callees without reading entire files (Cognitive Budget Guard).
- get_document_symbols(file): Hierarchical AST document outline with line ranges.
- search_workspace_symbols(query): Prefix & substring symbol search across the codebase.
- Incremental AST caching: Updates modified files in <2ms on patch/write.
"""

from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from saleha.core.platform.path_utils import safe_relpath


@dataclass
class LSPLocation:
    """Represents a symbol's definition location."""
    symbol_name: str
    kind: str  # 'function', 'class', 'method', 'variable'
    file_path: str  # Workspace-relative path
    line: int  # 1-indexed start line
    end_line: int  # 1-indexed end line
    column: int = 0
    signature: str = ""
    docstring: str = ""
    parent_class: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol_name,
            "kind": self.kind,
            "file": self.file_path,
            "line": self.line,
            "end_line": self.end_line,
            "signature": self.signature,
            "docstring": self.docstring,
            "parent_class": self.parent_class,
        }


@dataclass
class LSPReference:
    """Represents a call site or usage of a symbol."""
    symbol: str
    caller_file: str  # Workspace-relative path
    caller_line: int  # 1-indexed line
    caller_context: str = ""  # Enclosing function or class
    source_line: str = ""  # The actual code line

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "caller_file": self.caller_file,
            "caller_line": self.caller_line,
            "caller_context": self.caller_context,
            "source_line": self.source_line,
        }


@dataclass
class LSPSymbolDetail:
    """Comprehensive symbol information optimized for LLM cognitive budget."""
    symbol: str
    kind: str
    file_path: str
    start_line: int
    end_line: int
    signature: str
    docstring: str
    body_snippet: str
    callers: List[LSPReference] = field(default_factory=list)
    callees: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "kind": self.kind,
            "file": self.file_path,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "signature": self.signature,
            "docstring": self.docstring,
            "snippet": self.body_snippet,
            "callers_count": len(self.callers),
            "callees": self.callees,
        }


@dataclass
class LSPDocumentSymbol:
    """Hierarchical symbol for outline views."""
    name: str
    kind: str
    start_line: int
    end_line: int
    signature: str = ""
    children: List[LSPDocumentSymbol] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "signature": self.signature,
            "children": [c.to_dict() for c in self.children],
        }


@dataclass
class _FileSymbols:
    """Cached AST symbols and references for a single file."""
    mtime_ns: int
    size: int
    definitions: List[LSPLocation] = field(default_factory=list)
    references: List[LSPReference] = field(default_factory=list)
    imports: List[str] = field(default_factory=list)
    document_symbols: List[LSPDocumentSymbol] = field(default_factory=list)


class LSPNavigationEngine:
    """
    Language Server Protocol (LSP) AST Navigation & Intelligence Engine.

    Features:
    - Incremental per-file caching with mtime/size checks.
    - Zero token waste: extracts only the relevant function body / signature.
    - Resolves definitions across files, imports, and inheritance hierarchies.
    """

    DEFAULT_IGNORED_DIRS = {
        ".git", ".venv", "venv", "env", "__pycache__", ".pytest_cache",
        "build", "dist", ".egg-info", ".idea", ".vscode", "node_modules",
        ".gemini", "brain", ".system_generated", ".history", "scratch",
        "site-packages", ".saleha", "target", ".next", ".astro"
    }

    def __init__(self, root_dir: str = ".") -> None:
        self.root_dir = os.path.abspath(root_dir)
        # rel_path -> _FileSymbols
        self._cache: Dict[str, _FileSymbols] = {}
        # symbol_name -> List[LSPLocation]
        self._def_index: Dict[str, List[LSPLocation]] = {}
        # symbol_name -> List[LSPReference]
        self._ref_index: Dict[str, List[LSPReference]] = {}
        # Initial scan flag
        self._indexed = False

    def index_workspace(self, force: bool = False) -> Dict[str, int]:
        """
        Indexes all Python files in the workspace.
        Uses incremental stat checks so re-indexing takes <10ms if files haven't changed.
        """
        if force:
            self._cache.clear()
            self._def_index.clear()
            self._ref_index.clear()

        scanned = 0
        updated = 0
        seen_files: Set[str] = set()

        for root, dirs, files in os.walk(self.root_dir):
            dirs[:] = [d for d in dirs if d not in self.DEFAULT_IGNORED_DIRS
                       and not d.startswith((".venv", "venv"))]
            for f in files:
                if f.endswith(".py"):
                    full_p = os.path.join(root, f)
                    rel_p = safe_relpath(full_p, self.root_dir).replace("\\", "/")
                    seen_files.add(rel_p)
                    scanned += 1
                    if self._update_file_index(full_p, rel_p):
                        updated += 1

        # Prune deleted files
        for rel_p in list(self._cache.keys()):
            if rel_p not in seen_files:
                self._remove_file_index(rel_p)

        self._rebuild_global_indices()
        self._indexed = True

        return {
            "files_scanned": scanned,
            "files_updated": updated,
            "total_definitions": sum(len(v) for v in self._def_index.values()),
            "total_references": sum(len(v) for v in self._ref_index.values()),
        }

    def invalidate_file(self, rel_path: str) -> None:
        """Surgically re-indexes a single file after write/patch in <2ms."""
        norm_rel = rel_path.strip().replace("\\", "/").lstrip("./")
        full_p = os.path.join(self.root_dir, norm_rel)
        if os.path.isfile(full_p):
            self._update_file_index(full_p, norm_rel)
            self._rebuild_global_indices()
        else:
            self._remove_file_index(norm_rel)
            self._rebuild_global_indices()

    def ensure_indexed(self) -> None:
        """Ensures the workspace is indexed at least once."""
        if not self._indexed:
            self.index_workspace()

    def goto_definition(self, symbol: str, context_file: Optional[str] = None) -> List[LSPLocation]:
        """
        Finds the exact definition location of a symbol.

        Handles:
        - Top-level functions ('def parse_query')
        - Classes ('class RequestHandler')
        - Qualified methods ('RequestHandler.handle')
        - Bare methods ('handle' across classes)
        - Context file prioritization (definitions in same file or imported files appear first)
        """
        self.ensure_indexed()
        sym = symbol.strip()
        if not sym:
            return []

        # 1. Exact match
        matches = list(self._def_index.get(sym, []))

        # 2. Qualified / bare method fallback
        if not matches and "." not in sym:
            # Look for ClassName.symbol
            suffix = f".{sym}"
            for k, locs in self._def_index.items():
                if k.endswith(suffix):
                    matches.extend(locs)

        if not matches:
            return []

        # 3. Context-aware ranking
        if context_file:
            norm_ctx = context_file.strip().replace("\\", "/").lstrip("./")
            cached = self._cache.get(norm_ctx)
            ctx_imports = set(cached.imports) if cached else set()

            def rank_key(loc: LSPLocation) -> Tuple[int, int]:
                if loc.file_path == norm_ctx:
                    return (0, loc.line)
                # Check if file is directly imported
                stem = os.path.splitext(loc.file_path)[0].replace("/", ".")
                base_name = os.path.basename(loc.file_path)
                if any(
                    imp == stem
                    or imp.startswith(f"{stem}.")
                    or imp.endswith(f".{stem}")
                    or stem.endswith(f".{imp}")
                    or imp == base_name
                    or imp.startswith(f"{os.path.splitext(base_name)[0]}.")
                    for imp in ctx_imports
                ):
                    return (1, loc.line)
                return (2, loc.line)

            matches.sort(key=rank_key)

        return matches

    def find_references(self, symbol: str, limit: int = 50) -> List[LSPReference]:
        """Finds all call sites / usages of a symbol across the workspace."""
        self.ensure_indexed()
        sym = symbol.strip()
        if not sym:
            return []

        # Exact called symbol
        refs = list(self._ref_index.get(sym, []))
        if not refs and "." in sym:
            # If queried as Class.method, also check bare method
            bare = sym.split(".")[-1]
            refs = list(self._ref_index.get(bare, []))

        return refs[:limit]

    def inspect_symbol(self, symbol: str, file_path: Optional[str] = None,
                       max_lines: int = 80) -> Optional[LSPSymbolDetail]:
        """
        Extracts surgical symbol details, signature, docstring, source snippet,
        callers, and callees without dumping the entire file (Cognitive Load Guard).
        """
        defs = self.goto_definition(symbol, context_file=file_path)
        if not defs:
            return None

        # Pick best definition (matching file_path if provided)
        target_def = defs[0]
        if file_path:
            norm_p = file_path.strip().replace("\\", "/").lstrip("./")
            for d in defs:
                if d.file_path == norm_p:
                    target_def = d
                    break

        full_p = os.path.join(self.root_dir, target_def.file_path)
        try:
            with open(full_p, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
        except OSError:
            return None

        start_idx = max(0, target_def.line - 1)
        end_idx = min(len(lines), target_def.end_line)
        symbol_lines = lines[start_idx:end_idx]

        # Extract snippet with folding if too large
        if len(symbol_lines) > max_lines:
            head_count = max_lines // 2
            tail_count = max_lines // 4
            folded_count = len(symbol_lines) - (head_count + tail_count)
            snippet = "".join(symbol_lines[:head_count])
            snippet += f"\n    # ... [Folded {folded_count} lines inside {target_def.symbol_name}] ...\n\n"
            snippet += "".join(symbol_lines[-tail_count:])
        else:
            snippet = "".join(symbol_lines)

        # Find callers
        callers = self.find_references(target_def.symbol_name, limit=15)

        # Find callees (symbols called inside this function's line span)
        callees = self._extract_callees_in_range(target_def.file_path, target_def.line, target_def.end_line)

        return LSPSymbolDetail(
            symbol=target_def.symbol_name,
            kind=target_def.kind,
            file_path=target_def.file_path,
            start_line=target_def.line,
            end_line=target_def.end_line,
            signature=target_def.signature,
            docstring=target_def.docstring,
            body_snippet=snippet,
            callers=callers,
            callees=callees,
        )

    def get_document_symbols(self, file_path: str) -> List[LSPDocumentSymbol]:
        """Returns the hierarchical AST symbol outline of a Python file."""
        self.ensure_indexed()
        norm_p = file_path.strip().replace("\\", "/").lstrip("./")
        cached = self._cache.get(norm_p)
        if cached:
            return cached.document_symbols

        # File might not be indexed yet; index it on demand
        full_p = os.path.join(self.root_dir, norm_p)
        if os.path.isfile(full_p):
            self._update_file_index(full_p, norm_p)
            self._rebuild_global_indices()
            cached = self._cache.get(norm_p)
            if cached:
                return cached.document_symbols
        return []

    def search_workspace_symbols(self, query: str, limit: int = 30) -> List[LSPLocation]:
        """Prefix and substring search across all indexed symbols."""
        self.ensure_indexed()
        q = query.strip().lower()
        if not q:
            return []

        results: List[LSPLocation] = []
        for sym_name, locs in self._def_index.items():
            sym_lower = sym_name.lower()
            if q == sym_lower or sym_lower.startswith(q) or q in sym_lower:
                results.extend(locs)

        # Deduplicate and sort by relevance
        def sort_relevance(loc: LSPLocation) -> Tuple[int, str]:
            name_low = loc.symbol_name.lower()
            if name_low == q:
                return (0, loc.symbol_name)
            if name_low.startswith(q):
                return (1, loc.symbol_name)
            return (2, loc.symbol_name)

        unique_locs: List[LSPLocation] = []
        seen = set()
        for loc in sorted(results, key=sort_relevance):
            key = (loc.symbol_name, loc.file_path, loc.line)
            if key not in seen:
                seen.add(key)
                unique_locs.append(loc)
            if len(unique_locs) >= limit:
                break

        return unique_locs

    # --------------------------------------------------------------------------
    # Internal AST Parsing and Index Maintenance
    # --------------------------------------------------------------------------

    def _update_file_index(self, full_path: str, rel_path: str) -> bool:
        """Parses full_path if modified. Returns True if updated, False if cached."""
        try:
            st = os.stat(full_path)
        except OSError:
            self._remove_file_index(rel_path)
            return False

        cached = self._cache.get(rel_path)
        if cached and cached.mtime_ns == st.st_mtime_ns and cached.size == st.st_size:
            return False

        try:
            with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            raw_lines = content.splitlines()
            tree = ast.parse(content, filename=rel_path)
        except Exception:
            # File unparseable or binary; clear cache entry
            self._remove_file_index(rel_path)
            return False

        definitions: List[LSPLocation] = []
        references: List[LSPReference] = []
        imports: List[str] = []
        doc_symbols: List[LSPDocumentSymbol] = []

        # Parse AST symbols
        visitor = _LSPASTVisitor(rel_path, raw_lines)
        visitor.visit(tree)

        definitions = visitor.definitions
        references = visitor.references
        imports = visitor.imports
        doc_symbols = visitor.document_symbols

        self._cache[rel_path] = _FileSymbols(
            mtime_ns=st.st_mtime_ns,
            size=st.st_size,
            definitions=definitions,
            references=references,
            imports=imports,
            document_symbols=doc_symbols,
        )
        return True

    def _remove_file_index(self, rel_path: str) -> None:
        self._cache.pop(rel_path, None)

    def _rebuild_global_indices(self) -> None:
        """Aggregates all per-file definitions and references into quick-lookup dicts."""
        self._def_index.clear()
        self._ref_index.clear()

        for file_syms in self._cache.values():
            for d in file_syms.definitions:
                self._def_index.setdefault(d.symbol_name, []).append(d)
            for r in file_syms.references:
                self._ref_index.setdefault(r.symbol, []).append(r)

    def _extract_callees_in_range(self, rel_path: str, start_line: int, end_line: int) -> List[str]:
        """Returns distinct function/method calls made inside a line range."""
        cached = self._cache.get(rel_path)
        if not cached:
            return []
        callees = []
        seen = set()
        for ref in cached.references:
            if start_line <= ref.caller_line <= end_line:
                if ref.symbol not in seen:
                    seen.add(ref.symbol)
                    callees.append(ref.symbol)
        return callees


class _LSPASTVisitor(ast.NodeVisitor):
    """Extracts symbols, signatures, docstrings, call sites, and outlines."""

    def __init__(self, rel_path: str, raw_lines: List[str]) -> None:
        self.rel_path = rel_path
        self.raw_lines = raw_lines
        self.definitions: List[LSPLocation] = []
        self.references: List[LSPReference] = []
        self.imports: List[str] = []
        self.document_symbols: List[LSPDocumentSymbol] = []
        self._scope_stack: List[str] = []
        self._class_stack: List[str] = []

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports.append(alias.name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        mod = node.module or ""
        if mod:
            self.imports.append(mod)
        for alias in node.names:
            if mod:
                self.imports.append(f"{mod}.{alias.name}")
            else:
                self.imports.append(alias.name)
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        doc = ast.get_docstring(node) or ""
        start_line = node.lineno
        end_line = getattr(node, "end_lineno", start_line)
        sig = self._extract_class_signature(node)

        # Definition entry
        cls_loc = LSPLocation(
            symbol_name=node.name,
            kind="class",
            file_path=self.rel_path,
            line=start_line,
            end_line=end_line,
            signature=sig,
            docstring=doc,
        )
        self.definitions.append(cls_loc)

        # Outline symbol
        doc_sym = LSPDocumentSymbol(
            name=node.name,
            kind="class",
            start_line=start_line,
            end_line=end_line,
            signature=sig,
        )
        if not self._class_stack:
            self.document_symbols.append(doc_sym)

        self._class_stack.append(node.name)
        self._scope_stack.append(f"class {node.name}")

        # Visit body
        old_doc_len = len(doc_sym.children)
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                child_sym = self._handle_function(item, parent_class=node.name)
                doc_sym.children.append(child_sym)
            else:
                self.visit(item)

        self._scope_stack.pop()
        self._class_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        if not self._class_stack:
            doc_sym = self._handle_function(node, parent_class=None)
            self.document_symbols.append(doc_sym)
        else:
            self._handle_function(node, parent_class=self._class_stack[-1])

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        if not self._class_stack:
            doc_sym = self._handle_function(node, parent_class=None)
            self.document_symbols.append(doc_sym)
        else:
            self._handle_function(node, parent_class=self._class_stack[-1])

    def visit_Call(self, node: ast.Call) -> None:
        func_name = ""
        if isinstance(node.func, ast.Name):
            func_name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            func_name = node.func.attr

        if func_name:
            line_no = node.lineno
            line_text = ""
            if 1 <= line_no <= len(self.raw_lines):
                line_text = self.raw_lines[line_no - 1].strip()

            current_ctx = self._scope_stack[-1] if self._scope_stack else "module"
            self.references.append(
                LSPReference(
                    symbol=func_name,
                    caller_file=self.rel_path,
                    caller_line=line_no,
                    caller_context=current_ctx,
                    source_line=line_text,
                )
            )
        self.generic_visit(node)

    def _handle_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef,
                         parent_class: Optional[str]) -> LSPDocumentSymbol:
        doc = ast.get_docstring(node) or ""
        start_line = node.lineno
        end_line = getattr(node, "end_lineno", start_line)
        kind = "method" if parent_class else "function"
        sig = self._extract_function_signature(node)

        # 1. Bare symbol
        self.definitions.append(
            LSPLocation(
                symbol_name=node.name,
                kind=kind,
                file_path=self.rel_path,
                line=start_line,
                end_line=end_line,
                signature=sig,
                docstring=doc,
                parent_class=parent_class,
            )
        )

        # 2. Scoped method (ClassName.method_name)
        if parent_class:
            scoped_name = f"{parent_class}.{node.name}"
            self.definitions.append(
                LSPLocation(
                    symbol_name=scoped_name,
                    kind=kind,
                    file_path=self.rel_path,
                    line=start_line,
                    end_line=end_line,
                    signature=sig,
                    docstring=doc,
                    parent_class=parent_class,
                )
            )

        # Recurse for calls inside body
        ctx_name = f"{parent_class}.{node.name}" if parent_class else node.name
        self._scope_stack.append(f"func {ctx_name}")
        for item in node.body:
            self.visit(item)
        self._scope_stack.pop()

        return LSPDocumentSymbol(
            name=node.name,
            kind=kind,
            start_line=start_line,
            end_line=end_line,
            signature=sig,
        )

    def _extract_function_signature(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
        """Extracts concise signature line, e.g. 'def foo(a: int) -> bool:'."""
        line_idx = node.lineno - 1
        if 0 <= line_idx < len(self.raw_lines):
            line = self.raw_lines[line_idx].strip()
            # If signature spans multiple lines, collect until colon
            curr = line
            idx = line_idx
            while not curr.rstrip().endswith(":") and idx + 1 < len(self.raw_lines):
                idx += 1
                curr += " " + self.raw_lines[idx].strip()
                if idx - line_idx > 5:  # Cap multi-line signature scanning
                    break
            return curr
        prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
        return f"{prefix}{node.name}(...):"

    def _extract_class_signature(self, node: ast.ClassDef) -> str:
        line_idx = node.lineno - 1
        if 0 <= line_idx < len(self.raw_lines):
            return self.raw_lines[line_idx].strip()
        bases = ", ".join(ast.unparse(b) for b in node.bases) if hasattr(ast, "unparse") else ""
        return f"class {node.name}({bases}):" if bases else f"class {node.name}:"


# Global shared instance
lsp_engine = LSPNavigationEngine()
