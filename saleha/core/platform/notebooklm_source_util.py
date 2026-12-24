"""
Saleha Core: NotebookLM Source Utilization & Research Connector

Provides a unified interface for Saleha autonomous agents, deliberation
pipelines, and CLI tools to query Google NotebookLM notebooks, extract raw
indexed source contents, and ingest external documentation and knowledge.

Supports dual-mode execution:
1. MCP Protocol: Interacting with the FastMCP server via
   `saleha.core.platform.mcp_runtime.mcp_manager` and
   `saleha.core.skills.tool_calling.global_tool_registry`.
2. CLI Subprocess: Direct fallback execution via `nlm` / `notebooklm-mcp`
   with JSON output parsing.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from saleha.core.platform.path_utils import get_saleha_home

logger = logging.getLogger(__name__)


class NotebookLMError(Exception):
    """Raised when an operation with NotebookLM fails."""


@dataclass
class NotebookInfo:
    id: str
    title: str
    source_count: int = 0
    updated_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SourceInfo:
    id: str
    title: str
    source_type: str = ""
    char_count: int = 0
    url: Optional[str] = None
    content: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class QueryResult:
    answer: str
    citations: List[Dict[str, Any]] = field(default_factory=list)
    conversation_id: str = ""
    notebook_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class NotebookLMClient:
    """Unified client for interacting with Google NotebookLM via MCP or CLI."""

    def __init__(self, mode: str = "auto", timeout: float = 120.0):
        """
        Initialize the NotebookLM client.

        Args:
            mode: "auto" (MCP first, CLI fallback), "mcp" (MCP only), or "cli" (CLI only).
            timeout: Default timeout in seconds for operations.
        """
        self.mode = mode.lower().strip()
        self.timeout = timeout
        self._nlm_binary: Optional[str] = None
        self._mcp_server_name = "notebooklm"

    def _resolve_binary(self, name: str) -> Optional[str]:
        path = shutil.which(name)
        if path:
            return path
        # Common local installation path on Windows
        local_bin = Path.home() / ".local" / "bin" / f"{name}.exe"
        if local_bin.exists():
            return str(local_bin)
        local_bin_plain = Path.home() / ".local" / "bin" / name
        if local_bin_plain.exists():
            return str(local_bin_plain)
        return None

    def get_nlm_binary(self) -> Optional[str]:
        if self._nlm_binary is None:
            self._nlm_binary = self._resolve_binary("nlm") or self._resolve_binary("notebooklm-mcp")
        return self._nlm_binary

    def is_available(self) -> bool:
        """Check if NotebookLM is available via MCP server configuration or CLI binary."""
        # Check MCP availability
        try:
            from saleha.core.platform.mcp_hub import mcp_hub
            if mcp_hub.get_server(self._mcp_server_name) is not None:
                return True
        except ImportError:
            pass

        # Check binary availability
        return self.get_nlm_binary() is not None

    def _get_subprocess_env(self) -> Dict[str, str]:
        env = os.environ.copy()
        if "NOTEBOOKLM_MCP_CLI_PATH" not in env:
            # Fall back to a dedicated local directory to avoid Windows sandbox permission issues
            workspace_dir = get_saleha_home() / "notebooklm"
            workspace_dir.mkdir(parents=True, exist_ok=True)
            env["NOTEBOOKLM_MCP_CLI_PATH"] = str(workspace_dir)
        return env

    def _call_cli(self, args: Sequence[str], timeout: Optional[float] = None) -> Any:
        binary = self.get_nlm_binary()
        if not binary:
            raise NotebookLMError("Neither 'nlm' nor 'notebooklm-mcp' executable was found on PATH.")

        cmd = [binary] + list(args)
        t = timeout if timeout is not None else self.timeout
        try:
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True, encoding="utf-8", errors="replace",
                timeout=t,
                env=self._get_subprocess_env(),
                check=False
            )
        except subprocess.TimeoutExpired as exc:
            raise NotebookLMError(f"Command '{' '.join(cmd)}' timed out after {t} seconds.") from exc
        except OSError as exc:
            raise NotebookLMError(f"Failed to execute '{binary}': {exc}") from exc

        if res.returncode != 0:
            err_msg = res.stderr.strip() or res.stdout.strip() or f"Exit code {res.returncode}"
            raise NotebookLMError(f"NotebookLM CLI error ({res.returncode}): {err_msg}")

        out = res.stdout.strip()
        if not out:
            return {}

        try:
            return json.loads(out)
        except json.JSONDecodeError:
            return out

    def _call_mcp(self, tool_name: str, arguments: Dict[str, Any], timeout: Optional[float] = None) -> Any:
        from saleha.core.platform.mcp_runtime import MCPError, mcp_manager, result_text

        # Start server if not running
        status_list = mcp_manager.status()
        is_running = any(s.get("name") == self._mcp_server_name and s.get("running") for s in status_list)
        if not is_running:
            try:
                mcp_manager.start(self._mcp_server_name)
            except Exception as exc:
                raise NotebookLMError(f"Could not start MCP server '{self._mcp_server_name}': {exc}") from exc

        try:
            raw_res = mcp_manager.call(self._mcp_server_name, tool_name, arguments)
        except MCPError as exc:
            raise NotebookLMError(f"MCP tool call '{tool_name}' failed: {exc}") from exc

        text = result_text(raw_res)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text

    def list_notebooks(self, max_results: int = 100) -> List[Dict[str, Any]]:
        """List user notebooks with metadata."""
        if self.mode in ("auto", "mcp"):
            try:
                res = self._call_mcp("notebook_list", {"max_results": max_results})
                if isinstance(res, list):
                    return res
                if isinstance(res, dict) and "notebooks" in res:
                    return res["notebooks"]
            except Exception as exc:
                if self.mode == "mcp":
                    raise
                logger.debug("MCP notebook_list failed, falling back to CLI: %s", exc)

        # Fallback to CLI
        res = self._call_cli(["notebook", "list", "--json"])
        if isinstance(res, list):
            return res
        return []

    def get_notebook(self, notebook_id: str) -> Dict[str, Any]:
        """Get notebook details and list of sources."""
        if self.mode in ("auto", "mcp"):
            try:
                res = self._call_mcp("notebook_get", {"notebook_id": notebook_id})
                if isinstance(res, dict):
                    return res
            except Exception as exc:
                if self.mode == "mcp":
                    raise
                logger.debug("MCP notebook_get failed, falling back to CLI: %s", exc)

        sources = self.list_sources(notebook_id)
        return {
            "id": notebook_id,
            "sources": sources,
            "source_count": len(sources)
        }

    def list_sources(self, notebook_id: str) -> List[Dict[str, Any]]:
        """List all indexed sources inside a given notebook."""
        if self.mode in ("auto", "mcp"):
            try:
                nb = self._call_mcp("notebook_get", {"notebook_id": notebook_id})
                if isinstance(nb, dict) and "sources" in nb:
                    return nb["sources"]
            except Exception as exc:
                if self.mode == "mcp":
                    raise
                logger.debug("MCP notebook_get sources failed, falling back to CLI: %s", exc)

        res = self._call_cli(["source", "list", notebook_id, "--json"])
        if isinstance(res, list):
            return res
        return []

    def get_source_content(
        self,
        source_id: str,
        wait: bool = True,
        wait_timeout: float = 60.0
    ) -> Dict[str, Any]:
        """
        Retrieve raw extracted text content from an indexed source.

        Returns a dictionary with 'content', 'title', 'source_type', 'char_count'.
        """
        if self.mode in ("auto", "mcp"):
            try:
                res = self._call_mcp("source_get_content", {
                    "source_id": source_id,
                    "wait": wait,
                    "wait_timeout": wait_timeout
                })
                if isinstance(res, dict):
                    return res
                if isinstance(res, str):
                    return {"content": res, "source_id": source_id, "char_count": len(res)}
            except Exception as exc:
                if self.mode == "mcp":
                    raise
                logger.debug("MCP source_get_content failed, falling back to CLI: %s", exc)

        res = self._call_cli(["source", "content", source_id, "--json"], timeout=wait_timeout)
        if isinstance(res, dict):
            return res
        return {"content": str(res), "source_id": source_id, "char_count": len(str(res))}

    def query_notebook(
        self,
        notebook_id: str,
        query: str,
        source_ids: Optional[List[str]] = None,
        conversation_id: Optional[str] = None,
        timeout: Optional[float] = None,
        new_conversation: bool = False
    ) -> Dict[str, Any]:
        """
        Execute a grounded conversational query against notebook sources with citations.
        """
        effective_timeout = timeout if timeout is not None else self.timeout

        if self.mode in ("auto", "mcp"):
            try:
                args: Dict[str, Any] = {
                    "notebook_id": notebook_id,
                    "query": query,
                    "timeout": effective_timeout,
                    "new_conversation": new_conversation
                }
                if source_ids:
                    args["source_ids"] = source_ids
                if conversation_id:
                    args["conversation_id"] = conversation_id

                res = self._call_mcp("notebook_query", args, timeout=effective_timeout)
                if isinstance(res, dict):
                    return res
                if isinstance(res, str):
                    return {"answer": res, "citations": [], "notebook_id": notebook_id}
            except Exception as exc:
                if self.mode == "mcp":
                    raise
                logger.debug("MCP notebook_query failed, falling back to CLI: %s", exc)

        cli_args = ["query", "notebook", notebook_id, query, "--json", "--timeout", str(effective_timeout)]
        if source_ids:
            cli_args.extend(["--source-ids", ",".join(source_ids)])
        if conversation_id:
            cli_args.extend(["--conversation-id", conversation_id])
        if new_conversation:
            cli_args.append("--new-conversation")

        res = self._call_cli(cli_args, timeout=effective_timeout + 10.0)
        if isinstance(res, dict):
            return res
        return {"answer": str(res), "citations": [], "notebook_id": notebook_id}

    def add_source(
        self,
        notebook_id: str,
        source_type: str = "url",
        url: Optional[str] = None,
        text: Optional[str] = None,
        file_path: Optional[str] = None,
        title: Optional[str] = None,
        wait: bool = True,
        wait_timeout: float = 600.0
    ) -> Dict[str, Any]:
        """
        Add a new source to a notebook (URL, raw text, or file).
        """
        if self.mode in ("auto", "mcp"):
            try:
                args: Dict[str, Any] = {
                    "notebook_id": notebook_id,
                    "source_type": source_type,
                    "wait": wait,
                    "wait_timeout": wait_timeout
                }
                if url:
                    args["url"] = url
                if text:
                    args["text"] = text
                if file_path:
                    args["file_path"] = file_path
                if title:
                    args["title"] = title

                res = self._call_mcp("source_add", args, timeout=wait_timeout + 15.0)
                if isinstance(res, dict):
                    return res
            except Exception as exc:
                if self.mode == "mcp":
                    raise
                logger.debug("MCP source_add failed, falling back to CLI: %s", exc)

        cli_args = ["source", "add", notebook_id, "--json"]
        if url:
            cli_args.extend(["--url", url])
        if text:
            cli_args.extend(["--text", text])
        if file_path:
            cli_args.extend(["--file", file_path])
        if title:
            cli_args.extend(["--title", title])
        if wait:
            cli_args.extend(["--wait", "--wait-timeout", str(wait_timeout)])

        res = self._call_cli(cli_args, timeout=wait_timeout + 15.0)
        if isinstance(res, dict):
            return res
        return {"status": "success", "result": res}

    def ingest_sources_to_context(
        self,
        notebook_id: str,
        max_chars_per_source: int = 8000,
        source_ids: Optional[List[str]] = None
    ) -> str:
        """
        Extract content from all or selected sources and format into a structured markdown context string.
        """
        sources = self.list_sources(notebook_id)
        if source_ids:
            allowed = set(source_ids)
            sources = [s for s in sources if s.get("id") in allowed]

        if not sources:
            return f"No sources available in notebook '{notebook_id}'."

        sections: List[str] = [
            f"# Ingested Context from Notebook: {notebook_id}",
            f"Total Sources Ingested: {len(sources)}\n"
        ]

        for s in sources:
            sid = s.get("id", "")
            stitle = s.get("title", "Untitled Source")
            try:
                data = self.get_source_content(sid)
                raw_text = data.get("content", "")
                if max_chars_per_source and len(raw_text) > max_chars_per_source:
                    raw_text = raw_text[:max_chars_per_source] + "\n... [Content Truncated]"
                sections.append(f"## Source: {stitle} (ID: {sid})\n\n{raw_text}\n")
            except Exception as exc:
                sections.append(f"## Source: {stitle} (ID: {sid})\n\n[Failed to fetch content: {exc}]\n")

        return "\n".join(sections)


class NotebookLMSourceReader:
    """Convenience reader class for Saleha RAG and Agentic Loop workflows."""

    def __init__(self, client: Optional[NotebookLMClient] = None):
        self.client = client or NotebookLMClient()

    def read_source(self, source_id: str) -> Dict[str, Any]:
        """Read text and metadata for a single source."""
        return self.client.get_source_content(source_id)

    def get_notebook_context(self, notebook_id: str, max_chars_per_source: int = 8000) -> str:
        """Fetch and assemble markdown context for all sources in a notebook."""
        return self.client.ingest_sources_to_context(notebook_id, max_chars_per_source=max_chars_per_source)

    def query_grounded(self, notebook_id: str, question: str) -> str:
        """Ask a grounded question and return the answer string."""
        res = self.client.query_notebook(notebook_id, question)
        if isinstance(res, dict):
            return str(res.get("answer", ""))
        return str(res)


# Default module instances
notebooklm_client = NotebookLMClient()
notebooklm_reader = NotebookLMSourceReader(notebooklm_client)
