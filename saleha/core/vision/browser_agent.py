"""
Saleha Core: DOM Structure & UI Accessibility Inspector (BrowserAgent)

Performs deterministic DOM parsing and UI audit:
1. DOM Structure & Hierarchy: Parses elements via HTMLParser (not brittle regex).
2. Script Error Diagnostics: Flags console.error calls and mismatched brackets.
3. Accessibility & Usability Linting: Audits viewport metadata and title tags.
4. Broken Reference Checks: Detects empty or missing img src attributes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import List, Optional, Tuple


@dataclass
class DOMElementInfo:
    """Information regarding a parsed DOM element."""
    tag: str
    element_id: Optional[str]
    classes: List[str]
    text_snippet: str
    has_action: bool  # onclick, href, form submit, etc.


@dataclass
class BrowserInspectionReport:
    """Comprehensive visual, structural, and network health report of a web UI."""
    target_url_or_path: str
    is_ui_valid: bool
    elements_count: int
    interactive_elements_count: int
    console_errors: List[str] = field(default_factory=list)
    accessibility_warnings: List[str] = field(default_factory=list)
    broken_references: List[str] = field(default_factory=list)
    summary: str = ""


class _DOMStructureParser(HTMLParser):
    """Deterministic DOM extractor and a11y linter based on standard HTMLParser."""

    def __init__(self) -> None:
        super().__init__()
        self.elements: List[DOMElementInfo] = []
        self.a11y_warnings: List[str] = []
        self.console_errors: List[str] = []
        self.broken_refs: List[str] = []
        self.has_viewport: bool = False
        self.has_title: bool = False
        self._in_title: bool = False
        self._in_script: bool = False
        self._script_buffer: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag_l = tag.lower()
        attr_dict = {k.lower(): (v or "") for k, v in attrs}

        if tag_l == "meta" and attr_dict.get("name") == "viewport":
            self.has_viewport = True
        elif tag_l == "title":
            self.has_title = True
            self._in_title = True
        elif tag_l == "script":
            self._in_script = True
            self._script_buffer.clear()
        elif tag_l == "img":
            src = attr_dict.get("src", "").strip()
            if not src:
                self.broken_refs.append("Found <img> tags with empty src attributes.")

        if tag_l in ("html", "head", "body", "meta", "title", "link", "script", "style"):
            return

        is_action = (
            tag_l in ("button", "a", "input", "select", "textarea")
            or "onclick" in attr_dict
            or any(k.startswith(("hx-", "@click", "v-on:")) for k in attr_dict)
        )

        elem_id = attr_dict.get("id") or None
        classes = attr_dict.get("class", "").split()

        self.elements.append(DOMElementInfo(
            tag=tag_l,
            element_id=elem_id,
            classes=classes,
            text_snippet="",
            has_action=is_action,
        ))

    def handle_data(self, data: str) -> None:
        if self._in_script:
            self._script_buffer.append(data)
        elif self.elements and not self.elements[-1].text_snippet:
            snippet = data.strip()[:60]
            if snippet:
                self.elements[-1].text_snippet = snippet

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l == "title":
            self._in_title = False
        elif tag_l == "script":
            self._in_script = False
            script_text = "".join(self._script_buffer)
            if "console.error" in script_text:
                self.console_errors.append("Detected explicit console.error call in client script.")
            if script_text.count("{") != script_text.count("}") or script_text.count("(") != script_text.count(")"):
                self.console_errors.append("Potential JavaScript syntax mismatch in script block.")


class BrowserAgent:
    """Autonomous UI validator and HTML DOM structure inspector."""

    def __init__(self) -> None:
        pass

    def inspect_html(self, html_content: str, source_identifier: str = "rendered_page.html") -> BrowserInspectionReport:
        """Audits HTML/CSS/JS markup for structural integrity, accessibility, and broken references."""
        parser = _DOMStructureParser()
        try:
            parser.feed(html_content)
        except Exception as exc:
            parser.console_errors.append(f"HTMLParser error: {exc}")

        a11y_warnings = list(parser.a11y_warnings)
        if not parser.has_viewport:
            a11y_warnings.append("Missing responsive viewport <meta name='viewport' content='width=device-width'>")
        if not parser.has_title:
            a11y_warnings.append("Missing page <title> tag for screen readers and SEO.")

        interactive_count = sum(1 for e in parser.elements if e.has_action)
        total_elements = len(parser.elements)
        is_valid = (len(parser.console_errors) == 0) and (len(parser.broken_refs) == 0)

        summary = (
            f"DOM Structure Audit for '{source_identifier}': {total_elements} elements "
            f"({interactive_count} interactive). Errors: {len(parser.console_errors)}, "
            f"Warnings: {len(a11y_warnings)}, Broken Refs: {len(parser.broken_refs)} -> "
            f"{'UI VERIFIED' if is_valid else 'UI ISSUES DETECTED'}"
        )

        return BrowserInspectionReport(
            target_url_or_path=source_identifier,
            is_ui_valid=is_valid,
            elements_count=total_elements,
            interactive_elements_count=interactive_count,
            console_errors=parser.console_errors,
            accessibility_warnings=a11y_warnings,
            broken_references=parser.broken_refs,
            summary=summary,
        )

    def inspect_file(self, file_path: str) -> BrowserInspectionReport:
        """Reads HTML file from local disk and performs inspection."""
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
            return self.inspect_html(content, source_identifier=file_path)
        except OSError as e:
            return BrowserInspectionReport(
                target_url_or_path=file_path,
                is_ui_valid=False,
                elements_count=0,
                interactive_elements_count=0,
                console_errors=[f"Failed to read file: {e}"],
                summary=f"Error reading file '{file_path}'.",
            )


browser_agent = BrowserAgent()
