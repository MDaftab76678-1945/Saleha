"""Saleha Tools: Firecrawl-Grade Offline-Safe Web & HTML Markdown Ingest Tool.

Converts HTML strings, local HTML files, or live HTTP(S) pages (when
`SALEHA_LOCAL_ONLY!=1`) into clean LLM-ready Markdown with title, links,
fenced code blocks, and overlapping RAG chunks.
"""

from __future__ import annotations

import os
import re
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from saleha.tools.base import BaseTool, ToolResult

_IGNORED_TAGS = frozenset({"script", "style", "noscript", "svg", "nav", "footer"})
_BLOCK_TAGS = frozenset({"p", "div", "section", "article", "blockquote", "tr", "li"})
_HEADING_TAGS = {"h1": "#", "h2": "##", "h3": "###", "h4": "####", "h5": "#####", "h6": "######"}


class _HTMLToMarkdownParser(HTMLParser):
    """Deterministic HTML-to-Markdown parser extracting clean prose, code, and links."""

    def __init__(self, base_url: str = "") -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.title = ""
        self.description = ""
        self.links: List[Dict[str, str]] = []
        self._parts: List[str] = []
        self._ignore_depth = 0
        self._in_title = False
        self._title_buf: List[str] = []
        self._in_pre = False
        self._in_code = False
        self._code_lang = ""
        self._link_href: Optional[str] = None
        self._link_text: List[str] = []
        self._list_stack: List[Tuple[str, int]] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t in _IGNORED_TAGS:
            self._ignore_depth += 1
            return
        if self._ignore_depth > 0:
            return
        if t == "title":
            self._in_title = True
            return
        if t == "meta" and attr_map.get("name", "").lower() == "description":
            content = attr_map.get("content", "").strip()
            if content:
                self.description = content
            return
        if t in _HEADING_TAGS:
            self._parts.append(f"\n\n{_HEADING_TAGS[t]} ")
            return
        if t == "pre":
            self._in_pre = True
            self._parts.append("\n\n```")
            return
        if t == "code":
            self._in_code = True
            if self._in_pre:
                cls = attr_map.get("class", "")
                lang_m = re.search(r"language-([A-Za-z0-9_+-]+)", cls)
                self._code_lang = lang_m.group(1) if lang_m else ""
                self._parts.append(f"{self._code_lang}\n")
            else:
                self._parts.append("`")
            return
        if t == "a":
            raw_href = attr_map.get("href", "").strip()
            if raw_href and self.base_url:
                raw_href = urllib.parse.urljoin(self.base_url, raw_href)
            self._link_href = raw_href
            self._link_text = []
            return
        if t == "ul":
            self._list_stack.append(("ul", 0))
            return
        if t == "ol":
            self._list_stack.append(("ol", 0))
            return
        if t == "li":
            indent = "  " * max(0, len(self._list_stack) - 1)
            if self._list_stack and self._list_stack[-1][0] == "ol":
                kind, num = self._list_stack[-1]
                self._list_stack[-1] = (kind, num + 1)
                self._parts.append(f"\n{indent}{num + 1}. ")
            else:
                self._parts.append(f"\n{indent}- ")
            return
        if t == "br":
            self._parts.append("\n")
            return
        if t in ("td", "th"):
            self._parts.append(" | ")
            return
        if t == "tr":
            self._parts.append("\n|")
            return
        if t in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in _IGNORED_TAGS:
            if self._ignore_depth > 0:
                self._ignore_depth -= 1
            return
        if self._ignore_depth > 0:
            return
        if t == "title":
            self._in_title = False
            self.title = " ".join("".join(self._title_buf).split())
            self._title_buf.clear()
            return
        if t == "code":
            if self._in_pre:
                if self._parts and not self._parts[-1].endswith("\n"):
                    self._parts.append("\n")
            else:
                self._parts.append("`")
            self._in_code = False
            return
        if t == "pre":
            if self._parts and not self._parts[-1].endswith("\n"):
                self._parts.append("\n")
            self._parts.append("```\n\n")
            self._in_pre = False
            self._code_lang = ""
            return
        if t == "a" and self._link_href is not None:
            label = " ".join("".join(self._link_text).split()) or self._link_href
            href = self._link_href
            self._link_href = None
            self._link_text.clear()
            self._parts.append(f"[{label}]({href})")
            if href and not href.startswith("#"):
                self.links.append({"text": label[:120], "url": href})
            return
        if t in ("ul", "ol") and self._list_stack:
            self._list_stack.pop()
            self._parts.append("\n")
            return
        if t in _HEADING_TAGS or t in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._ignore_depth > 0:
            return
        if self._in_title:
            self._title_buf.append(data)
            return
        if self._link_href is not None:
            self._link_text.append(data)
            return
        if self._in_pre:
            self._parts.append(data)
            return
        collapsed = re.sub(r"[ \t\r\n]+", " ", data)
        if collapsed.strip():
            self._parts.append(collapsed)


def html_to_markdown(html: str, base_url: str = "") -> Dict[str, Any]:
    """Convert raw HTML into clean Markdown plus extracted metadata and links."""
    parser = _HTMLToMarkdownParser(base_url=base_url)
    parser.feed(html or "")
    parser.close()
    raw_md = "".join(parser._parts)
    cleaned = re.sub(r"[ \t]+\n", "\n", raw_md)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return {
        "title": parser.title,
        "description": parser.description,
        "markdown": cleaned,
        "links": parser.links,
    }


def chunk_markdown(markdown: str, chunk_size: int = 1000, overlap: int = 120) -> List[str]:
    """Split Markdown into overlapping RAG-ready chunks."""
    text = (markdown or "").strip()
    if not text:
        return []
    size = max(100, chunk_size)
    step = max(50, size - min(overlap, size // 2))
    chunks: List[str] = []
    pos = 0
    while pos < len(text):
        chunks.append(text[pos:pos + size].strip())
        if pos + size >= len(text):
            break
        pos += step
    return [c for c in chunks if c]


class WebMarkdownIngestTool(BaseTool):
    """Firecrawl-style HTML/URL to clean LLM-ready Markdown and RAG chunk extractor."""

    name = "web_markdown_ingest"
    description = (
        "Convert raw HTML, a local HTML file, or an HTTP(S) URL (when not offline) "
        "into clean Markdown, links, and RAG chunks."
    )
    tags = ["rag", "markdown", "web", "firecrawl"]
    parameters = {
        "type": "object",
        "properties": {
            "source": {
                "type": "string",
                "description": "Local HTML file path, http(s) URL, or raw HTML snippet.",
            },
            "chunk_size": {
                "type": "integer",
                "description": "RAG chunk size in chars (default 1000).",
            },
            "timeout_sec": {
                "type": "number",
                "description": "Network timeout for HTTP(S) URLs (default 15).",
            },
        },
        "required": ["source"],
    }

    def execute(self, **kwargs: Any) -> ToolResult:
        source = str(kwargs.get("source", "")).strip()
        if not source:
            return ToolResult(success=False, error="Parameter 'source' cannot be empty.")

        chunk_size = int(kwargs.get("chunk_size", 1000))
        timeout_sec = float(kwargs.get("timeout_sec", 15.0))
        base_url = ""
        html = ""

        parsed = urllib.parse.urlparse(source)
        scheme = parsed.scheme.lower()
        if scheme in ("http", "https"):
            if os.environ.get("SALEHA_LOCAL_ONLY", "").strip() == "1":
                return ToolResult(
                    success=False,
                    error="Blocked external HTTP fetch because SALEHA_LOCAL_ONLY=1.",
                )
            base_url = source
            try:
                req = urllib.request.Request(source, headers={"User-Agent": "Saleha-Ingest/1.0"})
                with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                    html = resp.read().decode("utf-8", errors="replace")
            except (urllib.error.URLError, OSError, ValueError) as exc:
                return ToolResult(success=False, error=f"Failed to fetch URL '{source}': {exc}")
        elif scheme == "file":
            return ToolResult(success=False, error="Refused file:// URI; pass a local workspace file path.")
        elif "<" in source and ">" in source:
            html = source
        else:
            ws_root = Path(os.getcwd()).resolve()
            path = Path(source).resolve() if Path(source).is_absolute() else (ws_root / source).resolve()
            try:
                path.relative_to(ws_root)
            except ValueError:
                return ToolResult(success=False, error=f"HTML file escapes workspace: {path}")
            if not path.is_file():
                return ToolResult(success=False, error=f"HTML file does not exist: {path}")
            html = path.read_text(encoding="utf-8", errors="replace")

        out = html_to_markdown(html, base_url=base_url)
        chunks = chunk_markdown(out["markdown"], chunk_size=chunk_size)
        return ToolResult(
            success=True,
            data={
                "title": out["title"],
                "description": out["description"],
                "markdown": out["markdown"],
                "links": out["links"],
                "chunks": chunks,
                "chunk_count": len(chunks),
            },
        )
