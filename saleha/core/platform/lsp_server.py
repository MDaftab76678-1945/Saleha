"""
Saleha Core: Standard JSON-RPC Language Server Protocol (LSP) Daemon

Implements official Language Server Protocol (LSP v3.17) over standard I/O (stdio),
providing live compiler diagnostics, jump-to-definition, find-references,
document symbols, workspace symbols, hover documentation, and symbol autocompletions
to VS Code, Cursor, Neovim, Emacs, and JetBrains IDEs.
"""

from __future__ import annotations

import ast
import os
from typing import Any, Dict, List, Optional

from saleha.core.graph.dependency_graph import dependency_graph
from saleha.core.platform.lsp_navigation import LSPNavigationEngine, lsp_engine


class SalehaLSPServer:
    """LSP v3.17 Language Server Daemon handling JSON-RPC requests."""

    def __init__(self, root_dir: str = "."):
        self.root_dir = os.path.abspath(root_dir)
        self.open_documents: Dict[str, str] = {}  # uri -> text content
        self.is_initialized = False
        self.engine: LSPNavigationEngine = LSPNavigationEngine(root_dir=self.root_dir)

    def handle_request(self, req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Dispatches incoming JSON-RPC LSP request to appropriate method handler."""
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params", {})

        if method == "initialize":
            self.is_initialized = True
            root_uri = params.get("rootUri") or params.get("rootPath") or self.root_dir
            if root_uri and root_uri.startswith("file:///"):
                root_uri = root_uri[8:] if os.name == "nt" and root_uri[9:11] == ":/" else root_uri[7:]
            elif root_uri and root_uri.startswith("file://"):
                root_uri = root_uri[7:]
            if root_uri and os.path.isdir(root_uri):
                self.root_dir = os.path.abspath(root_uri)
                self.engine.root_dir = self.root_dir
                self.engine.index_workspace()

            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "capabilities": {
                        "textDocumentSync": 1,  # Full text sync
                        "definitionProvider": True,
                        "referencesProvider": True,
                        "documentSymbolProvider": True,
                        "workspaceSymbolProvider": True,
                        "hoverProvider": True,
                        "completionProvider": {
                            "resolveProvider": False,
                            "triggerCharacters": [".", "::", "(", " "]
                        },
                    },
                    "serverInfo": {
                        "name": "Saleha-LSP",
                        "version": "2.0.0"
                    }
                }
            }

        elif method == "shutdown":
            return {"jsonrpc": "2.0", "id": req_id, "result": None}

        elif method == "textDocument/didOpen":
            doc = params.get("textDocument", {})
            uri = doc.get("uri", "")
            text = doc.get("text", "")
            self.open_documents[uri] = text
            rel_p = self._uri_to_rel_path(uri)
            if rel_p:
                self.engine.invalidate_file(rel_p)
            return self._create_diagnostics_notification(uri, text)

        elif method == "textDocument/didChange":
            doc = params.get("textDocument", {})
            uri = doc.get("uri", "")
            changes = params.get("contentChanges", [])
            if changes:
                text = changes[-1].get("text", "")
                self.open_documents[uri] = text
                rel_p = self._uri_to_rel_path(uri)
                if rel_p:
                    self.engine.invalidate_file(rel_p)
                return self._create_diagnostics_notification(uri, text)
            return None

        elif method == "textDocument/definition":
            uri = params.get("textDocument", {}).get("uri", "")
            pos = params.get("position", {})
            line = pos.get("line", 0) + 1
            col = pos.get("character", 0)

            text = self.open_documents.get(uri, "")
            symbol = self._extract_word_at_pos(text, line, col)
            if not symbol:
                return {"jsonrpc": "2.0", "id": req_id, "result": None}

            rel_p = self._uri_to_rel_path(uri)
            defs = self.engine.goto_definition(symbol, context_file=rel_p)
            if defs:
                results = []
                for loc in defs:
                    abs_p = os.path.join(self.root_dir, loc.file_path)
                    target_uri = f"file:///{abs_p.replace(os.sep, '/')}"
                    results.append({
                        "uri": target_uri,
                        "range": {
                            "start": {"line": loc.line - 1, "character": 0},
                            "end": {"line": loc.end_line - 1, "character": len(symbol)}
                        }
                    })
                return {"jsonrpc": "2.0", "id": req_id, "result": results}

            return {"jsonrpc": "2.0", "id": req_id, "result": None}

        elif method == "textDocument/references":
            uri = params.get("textDocument", {}).get("uri", "")
            pos = params.get("position", {})
            line = pos.get("line", 0) + 1
            col = pos.get("character", 0)

            text = self.open_documents.get(uri, "")
            symbol = self._extract_word_at_pos(text, line, col)
            if not symbol:
                return {"jsonrpc": "2.0", "id": req_id, "result": []}

            refs = self.engine.find_references(symbol)
            results = []
            for ref in refs:
                abs_p = os.path.join(self.root_dir, ref.caller_file)
                target_uri = f"file:///{abs_p.replace(os.sep, '/')}"
                results.append({
                    "uri": target_uri,
                    "range": {
                        "start": {"line": ref.caller_line - 1, "character": 0},
                        "end": {"line": ref.caller_line - 1, "character": len(ref.source_line)}
                    }
                })
            return {"jsonrpc": "2.0", "id": req_id, "result": results}

        elif method == "textDocument/documentSymbol":
            uri = params.get("textDocument", {}).get("uri", "")
            rel_p = self._uri_to_rel_path(uri)
            if not rel_p:
                return {"jsonrpc": "2.0", "id": req_id, "result": []}

            syms = self.engine.get_document_symbols(rel_p)
            def _convert_symbol(s: Any) -> Dict[str, Any]:
                kind_map = {"class": 5, "function": 12, "method": 6}
                return {
                    "name": s.name,
                    "kind": kind_map.get(s.kind, 12),
                    "range": {
                        "start": {"line": s.start_line - 1, "character": 0},
                        "end": {"line": s.end_line - 1, "character": 0}
                    },
                    "selectionRange": {
                        "start": {"line": s.start_line - 1, "character": 0},
                        "end": {"line": s.start_line - 1, "character": len(s.name)}
                    },
                    "children": [_convert_symbol(c) for c in s.children]
                }
            return {"jsonrpc": "2.0", "id": req_id, "result": [_convert_symbol(s) for s in syms]}

        elif method == "workspace/symbol":
            query = params.get("query", "")
            locs = self.engine.search_workspace_symbols(query)
            results = []
            for loc in locs:
                abs_p = os.path.join(self.root_dir, loc.file_path)
                target_uri = f"file:///{abs_p.replace(os.sep, '/')}"
                results.append({
                    "name": loc.symbol_name,
                    "kind": 5 if loc.kind == "class" else (6 if loc.kind == "method" else 12),
                    "location": {
                        "uri": target_uri,
                        "range": {
                            "start": {"line": loc.line - 1, "character": 0},
                            "end": {"line": loc.end_line - 1, "character": 0}
                        }
                    }
                })
            return {"jsonrpc": "2.0", "id": req_id, "result": results}

        elif method == "textDocument/hover":
            uri = params.get("textDocument", {}).get("uri", "")
            pos = params.get("position", {})
            line = pos.get("line", 0) + 1
            col = pos.get("character", 0)

            text = self.open_documents.get(uri, "")
            symbol = self._extract_word_at_pos(text, line, col)
            if not symbol:
                return {"jsonrpc": "2.0", "id": req_id, "result": None}

            rel_p = self._uri_to_rel_path(uri)
            detail = self.engine.inspect_symbol(symbol, file_path=rel_p)
            if detail:
                md_content = f"```python\n{detail.signature}\n```\n"
                if detail.docstring:
                    md_content += f"\n{detail.docstring}\n"
                md_content += f"\n*Defined at `{detail.file_path}:{detail.start_line}`*"
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "contents": {
                            "kind": "markdown",
                            "value": md_content
                        }
                    }
                }
            return {"jsonrpc": "2.0", "id": req_id, "result": None}

        elif method == "textDocument/completion":
            items = []
            self.engine.ensure_indexed()
            count = 0
            for sym_name, locs in self.engine._def_index.items():
                if count >= 50:
                    break
                kind_val = 5 if locs and locs[0].kind == "class" else 3
                items.append({
                    "label": sym_name,
                    "kind": kind_val,
                    "detail": f"Saleha LSP: {locs[0].file_path}:{locs[0].line}" if locs else ""
                })
                count += 1
            return {"jsonrpc": "2.0", "id": req_id, "result": {"isIncomplete": False, "items": items}}

        return None

    def _uri_to_rel_path(self, uri: str) -> Optional[str]:
        """Converts a file:// URI to a workspace-relative path."""
        if not uri:
            return None
        path = uri
        if path.startswith("file:///"):
            path = path[8:] if os.name == "nt" and len(path) > 9 and path[9] == ":" else path[7:]
        elif path.startswith("file://"):
            path = path[7:]
        path = os.path.abspath(path)
        try:
            rel = os.path.relpath(path, self.root_dir).replace("\\", "/")
            return None if rel.startswith("..") else rel
        except Exception:
            return None

    def _extract_word_at_pos(self, text: str, line: int, col: int) -> str:
        """Extracts the identifier token under the cursor."""
        lines = text.splitlines()
        if line - 1 < 0 or line - 1 >= len(lines):
            return ""
        cur_line = lines[line - 1]
        if col < 0 or col >= len(cur_line):
            return ""

        # Scan left
        start = col
        while start > 0 and (cur_line[start - 1].isalnum() or cur_line[start - 1] == '_'):
            start -= 1
        # Scan right
        end = col
        while end < len(cur_line) and (cur_line[end].isalnum() or cur_line[end] == '_'):
            end += 1

        return cur_line[start:end]

    def _create_diagnostics_notification(self, uri: str, text: str) -> Dict[str, Any]:
        """Runs Python AST verification to emit standard LSP diagnostics."""
        diagnostics = []
        try:
            ast.parse(text)
        except SyntaxError as e:
            diagnostics.append({
                "range": {
                    "start": {"line": (e.lineno or 1) - 1, "character": (e.offset or 1) - 1},
                    "end": {"line": (e.lineno or 1) - 1, "character": (e.offset or 1) + 10}
                },
                "severity": 1,  # Error
                "message": f"Syntax Error: {e.msg}",
                "source": "saleha-lsp"
            })

        return {
            "jsonrpc": "2.0",
            "method": "textDocument/publishDiagnostics",
            "params": {
                "uri": uri,
                "diagnostics": diagnostics
            }
        }


# Global instance
lsp_server = SalehaLSPServer()
