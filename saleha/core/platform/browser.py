"""
A real browser for agents: pages rendered with JavaScript, not raw HTML.

`web_fetch` downloads markup; anything drawn by JavaScript (live rates,
dashboards, most modern sites) arrives empty or stale. These tools drive a
headless Chromium instead and hand the model the text a person would read.
Screenshots go to the shots folder for the person to verify.
"""

from __future__ import annotations

import os
import time
import urllib.parse
from typing import Any

from saleha.core.platform.path_utils import get_saleha_home

SHOT_DIR = str(get_saleha_home() / "shots")
MAX_TEXT = 6000
NAV_TIMEOUT = 25000

_BLOCKED_HOSTS = ("metadata.google.internal",)


class BrowserError(Exception):
    pass


def _check_url(url: str) -> str:
    url = (url or "").strip()
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise BrowserError("Only http:// and https:// pages can be opened.")
    host = (parsed.hostname or "").lower()
    if not host or host in _BLOCKED_HOSTS:
        raise BrowserError(f"Blocked host '{host or 'none'}'.")
    return url


def _launch():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise BrowserError("Playwright is not installed; the browser cannot start.") from exc
    return sync_playwright()


def open_page(url: str) -> str:
    """Open a page with JavaScript and return its readable text and title."""
    url = _check_url(url)
    try:
        with _launch() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                try:
                    page.goto(url, timeout=NAV_TIMEOUT, wait_until="domcontentloaded")
                except Exception:
                    pass  # slow pages still render what they have
                try:
                    page.wait_for_timeout(2500)
                except Exception:
                    pass
                title = ""
                try:
                    title = page.title() or ""
                except Exception:
                    pass
                try:
                    text = page.inner_text("body") or ""
                except Exception:
                    text = ""
            finally:
                browser.close()
    except BrowserError:
        raise
    except Exception as exc:
        raise BrowserError(f"The browser failed on {url}: {exc}") from exc
    words = [" ".join(ln.split()) for ln in text.splitlines()]
    words = [ln for ln in words if ln]
    seen: set = set()
    clean = []
    for ln in words:
        if ln not in seen:
            seen.add(ln)
            clean.append(ln)
    body = "\n".join(clean).strip()
    if not body:
        raise BrowserError(f"{url} showed no readable text (login wall or canvas-only page?).")
    head = f"Page title: {title}\n\n" if title else ""
    text_out = head + body
    if len(text_out) > MAX_TEXT:
        text_out = text_out[:MAX_TEXT] + "\n... [truncated]"
    return text_out


def shoot_page(url: str) -> str:
    """Screenshot a rendered page for the person; returns the PNG path."""
    url = _check_url(url)
    os.makedirs(SHOT_DIR, exist_ok=True)
    path = os.path.join(SHOT_DIR, f"page-{int(time.time())}.png")
    try:
        with _launch() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                try:
                    page.goto(url, timeout=NAV_TIMEOUT, wait_until="domcontentloaded")
                except Exception:
                    pass
                try:
                    page.wait_for_timeout(2500)
                except Exception:
                    pass
                page.screenshot(path=path)
            finally:
                browser.close()
    except BrowserError:
        raise
    except Exception as exc:
        raise BrowserError(f"Could not screenshot {url}: {exc}") from exc
    return path


BROWSER_TOOLS = ("browser_open", "browser_shot")


def register_browser_tools(registry: Any) -> None:
    """Add the browser tools to a ToolRegistry. Import-time safe everywhere."""
    from saleha.core.skills.tool_calling import ToolDefinition, ToolParameter

    registry.register(ToolDefinition(
        name="browser_open",
        description="Open a web page WITH JavaScript and read its visible text. Use this (not web_fetch) for live data, dashboards and modern sites.",
        parameters=[ToolParameter("url", "string", "http(s) page URL.", required=True)],
        handler=lambda url: open_page(url)))
    registry.register(ToolDefinition(
        name="browser_shot",
        description="Screenshot a rendered page for the person. Returns the PNG path.",
        parameters=[ToolParameter("url", "string", "http(s) page URL.", required=True)],
        handler=lambda url: shoot_page(url)))


__all__: list = ["BROWSER_TOOLS", "BrowserError", "open_page", "register_browser_tools", "shoot_page"]
