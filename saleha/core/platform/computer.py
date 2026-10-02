"""
Desktop control for agents (Computer Use): see windows as text, click buttons
by name, type into the focused field.

Two deliberate limits, stated plainly:

1. The agent reads the desktop as a *list of named controls* (buttons, edit
   boxes, menus), not pixels: no vision model is needed to decide what to
   click. Screenshots are for the *person* to verify what happened.
2. Clicks and typing run through the same approval gate as shell commands:
   in a chat the person approves each one, unless they allowed the session.

Windows-only: anywhere else every call fails with a plain message instead of
importing half of PyWinAuto and crashing.
"""

from __future__ import annotations

import os
import sys
import time
from typing import Any, Dict, List

SHOT_DIR = os.path.join(os.path.expanduser("~"), ".saleha", "shots")
MAX_SHOTS = 20
MAX_CONTROLS = 120

# Keys an agent may press. Anything else is refused: the agent types text
# with computer_type and clicks with computer_click.
ALLOWED_KEYS = frozenset({
    "ENTER", "TAB", "ESC", "ESCAPE", "BACKSPACE", "DELETE", "UP", "DOWN",
    "LEFT", "RIGHT", "HOME", "END", "PAGEUP", "PAGEDOWN", "F1", "F2", "F3",
    "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12",
})


class ComputerError(Exception):
    """The desktop could not be read or driven, in plain words."""


def _require_windows() -> None:
    if sys.platform != "win32":
        raise ComputerError("Computer Use needs Windows; this engine runs elsewhere.")


def _uia() -> Any:
    _require_windows()
    try:
        from pywinauto import Desktop
        return Desktop(backend="uia")
    except ImportError as exc:
        raise ComputerError("Desktop control libraries are not installed (pywinauto).") from exc


def _window(desktop: Any, title: str) -> Any:
    matches = [w for w in desktop.windows() if title.lower() in (w.window_text() or "").lower()]
    if not matches:
        raise ComputerError(f"No open window has '{title}' in its title.")
    if len(matches) > 1:
        names = ", ".join(f"'{w.window_text()}'" for w in matches[:5])
        raise ComputerError(f"'{title}' matches several windows ({names}); be more specific.")
    return matches[0]


def list_windows() -> List[Dict[str, Any]]:
    """Open windows: title and process id, longest taskbar order first."""
    desktop = _uia()
    out = []
    for w in desktop.windows():
        try:
            title = w.window_text() or ""
        except Exception:
            continue
        if not title.strip():
            continue
        try:
            pid = w.process_id()
        except Exception:
            pid = 0
        out.append({"title": title, "pid": pid})
    return out


def list_controls(window_title: str) -> List[Dict[str, Any]]:
    """Clickable/typeable controls of one window, as text: name, kind, position."""
    desktop = _uia()
    window = _window(desktop, window_title)
    found: List[Dict[str, Any]] = []
    try:
        descendants = window.descendants()
    except Exception as exc:
        raise ComputerError(f"Could not read '{window_title}': {exc}") from exc
    for el in descendants:
        if len(found) >= MAX_CONTROLS:
            break
        try:
            name = (el.window_text() or "").strip()
            kind = el.element_info.control_type or ""
        except Exception:
            continue
        if not name or kind in ("Pane", "Custom", "Group", "Window"):
            continue
        try:
            rect = el.rectangle()
            box = [rect.left, rect.top, rect.right, rect.bottom]
        except Exception:
            box = []
        found.append({"name": name, "kind": kind, "box": box})
    if not found:
        raise ComputerError(f"'{window_title}' shows no named buttons or fields to use.")
    return found


def click(window_title: str, control_name: str) -> str:
    """Click the control whose name contains `control_name` (case-insensitive)."""
    desktop = _uia()
    window = _window(desktop, window_title)
    try:
        window.set_focus()
    except Exception:
        pass
    target = None
    try:
        for el in window.descendants():
            try:
                name = (el.window_text() or "")
            except Exception:
                continue
            if name and control_name.lower() in name.lower():
                target = el
                break
    except Exception as exc:
        raise ComputerError(f"Could not read '{window_title}': {exc}") from exc
    if target is None:
        raise ComputerError(f"'{window_title}' has no control named like '{control_name}'.")
    try:
        target.click_input()
    except Exception as exc:
        raise ComputerError(f"Could not click '{control_name}': {exc}") from exc
    return f"Clicked '{control_name}' in '{window_title}'."


def click_at(x: int, y: int) -> str:
    """Click a screen point. Prefer click() by name: points shift when windows move."""
    _require_windows()
    try:
        from pywinauto import mouse
        mouse.click(button="left", coords=(int(x), int(y)))
    except ImportError as exc:
        raise ComputerError("Desktop control libraries are not installed (pywinauto).") from exc
    except Exception as exc:
        raise ComputerError(f"Could not click ({x}, {y}): {exc}") from exc
    return f"Clicked ({int(x)}, {int(y)})."


def type_text(text: str) -> str:
    """Type into whatever has keyboard focus. The person approves each call in chat."""
    _require_windows()
    if not (text or "").strip():
        raise ComputerError("Nothing to type.")
    try:
        from pywinauto.keyboard import send_keys
        # Braces are key-codes to send_keys; escape what the agent meant
        # literally in one pass (two replaces re-escape each other).
        safe = "".join("{{}" if c == "{" else "{}}" if c == "}" else c for c in str(text))
        send_keys(safe, with_spaces=True)
    except ImportError as exc:
        raise ComputerError("Desktop control libraries are not installed (pywinauto).") from exc
    except Exception as exc:
        raise ComputerError(f"Could not type: {exc}") from exc
    return f"Typed {len(str(text))} characters."


def press_key(key: str) -> str:
    """Press one key: ENTER, TAB, ESC, arrows, F1-F12. Anything else is refused."""
    _require_windows()
    name = (key or "").strip().upper()
    if name == "ESCAPE":
        name = "ESC"
    if name not in ALLOWED_KEYS:
        raise ComputerError(f"Key '{key}' is not allowed. Allowed: ENTER, TAB, ESC, arrows, F1-F12.")
    try:
        from pywinauto.keyboard import send_keys
        send_keys("{%s}" % name)
    except ImportError as exc:
        raise ComputerError("Desktop control libraries are not installed (pywinauto).") from exc
    except Exception as exc:
        raise ComputerError(f"Could not press {name}: {exc}") from exc
    return f"Pressed {name}."


def screenshot() -> str:
    """Save what the main screen shows right now; returns the PNG path."""
    _require_windows()
    try:
        import mss
        import mss.tools
    except ImportError as exc:
        raise ComputerError("Screenshot libraries are not installed (mss).") from exc
    os.makedirs(SHOT_DIR, exist_ok=True)
    path = os.path.join(SHOT_DIR, f"shot-{int(time.time())}.png")
    try:
        with mss.mss() as grabber:
            shot = grabber.grab(grabber.monitors[1] if len(grabber.monitors) > 1 else grabber.monitors[0])
            mss.tools.to_png(shot.rgb, shot.size, output=path)
    except Exception as exc:
        raise ComputerError(f"Could not take a screenshot: {exc}") from exc
    try:
        # Oldest by file age, not by name: timestamps sort wrong as text.
        files = sorted(
            (f for f in os.listdir(SHOT_DIR) if f.startswith("shot-") and f.endswith(".png")),
            key=lambda f: os.path.getmtime(os.path.join(SHOT_DIR, f)))
        for old in files[:-MAX_SHOTS]:
            os.remove(os.path.join(SHOT_DIR, old))
    except OSError:
        pass
    return path


COMPUTER_TOOLS = ("computer_windows", "computer_controls", "computer_click",
                  "computer_click_at", "computer_type", "computer_press", "computer_screenshot",
                  "computer_ground")


def ground(instruction: str, shot_path: str = "", ollama_model: str = "") -> str:
    """Look at a screenshot and return screen coordinates for an instruction.

    Like "the Save button" -> x=1870 y=940. A vision model does the seeing:
    a local Ollama vision model when named, else Gemini (free quota) with
    the repo's own key. The guess is drawn on a copy for the person to
    verify -- never acted on blindly.
    """
    import base64
    import io as _io
    import json as _json

    _require_windows()
    instruction = (instruction or "").strip()
    if not instruction:
        raise ComputerError("Say what to find, e.g. 'the Save button'.")
    if not shot_path:
        shot_path = screenshot()
    if not os.path.isfile(shot_path):
        raise ComputerError(f"No such screenshot: {shot_path}")
    try:
        from PIL import Image
    except ImportError as exc:
        raise ComputerError("Image libraries are not installed (pillow).") from exc
    try:
        img = Image.open(shot_path).convert("RGB")
    except Exception as exc:
        raise ComputerError(f"Could not read {shot_path}: {exc}") from exc
    width, height = img.size
    buf = _io.BytesIO()
    img.save(buf, format="PNG")
    png_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    ask = (f"Click point for: {instruction}\nReply with ONLY JSON, no other text: "
           f'{{"x": <0-1000>, "y": <0-1000>}} in relative 0-1000 coordinates.')
    if ollama_model:
        text = _ask_ollama_vision(ollama_model, ask, png_b64)
        who = f"ollama/{ollama_model}"
    else:
        text = _ask_gemini_vision(ask, png_b64)
        who = "gemini"
    x, y = _parse_point(text)
    px, py = round(x / 1000 * width), round(y / 1000 * height)
    marked = _mark_point(shot_path, img, px, py, instruction)
    return (f"{instruction} -> screen ({px}, {py}) of {width}x{height} "
            f"(via {who}). Verify: {marked}")


def _parse_point(text: str) -> "tuple[int, int]":
    import json as _json
    import re as _re
    match = _re.search(r"\{[^{}]*\}", text or "")
    if not match:
        raise ComputerError(f"The vision model gave no coordinates: {str(text)[:200]}")
    try:
        data = _json.loads(match.group(0))
        x, y = int(data["x"]), int(data["y"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ComputerError(f"Bad coordinates from vision model: {str(text)[:200]}") from exc
    if not (0 <= x <= 1000 and 0 <= y <= 1000):
        raise ComputerError(f"Coordinates out of range: {x},{y}.")
    return x, y


def _mark_point(shot_path: str, img: Any, px: int, py: int, instruction: str) -> str:
    try:
        from PIL import ImageDraw
    except ImportError as exc:
        raise ComputerError("Image libraries are not installed (pillow).") from exc
    draw = ImageDraw.Draw(img)
    r = 24
    draw.ellipse([px - r, py - r, px + r, py + r], outline=(255, 60, 60), width=4)
    draw.line([px - r - 10, py, px + r + 10, py], fill=(255, 60, 60), width=2)
    draw.line([px, py - r - 10, px, py + r + 10], fill=(255, 60, 60), width=2)
    base, ext = os.path.splitext(shot_path)
    marked = f"{base}-marked{ext or '.png'}"
    try:
        img.save(marked)
    except Exception as exc:
        raise ComputerError(f"Could not save marked screenshot: {exc}") from exc
    return marked


def _ask_ollama_vision(model: str, prompt: str, png_b64: str, timeout: float = 120.0) -> str:
    import urllib.request as _url
    import json as _json
    body = {"model": model, "prompt": prompt, "images": [png_b64],
            "stream": False, "think": False, "options": {"temperature": 0.1}}
    try:
        req = _url.Request("http://127.0.0.1:11434/api/generate",
                           data=_json.dumps(body).encode("utf-8"),
                           headers={"Content-Type": "application/json"})
        with _url.urlopen(req, timeout=timeout) as resp:
            data = _json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        raise ComputerError(f"Vision model '{model}' did not answer: {exc}") from exc
    text = str(data.get("response") or "").strip()
    if not text:
        raise ComputerError(f"Vision model '{model}' said nothing.")
    return text


def _ask_gemini_vision(prompt: str, png_b64: str, timeout: float = 120.0) -> str:
    # INTERIM: Gemini sees for us until Saleha grows her own vision model.
    # Then this becomes the Saleha-vision call and Gemini goes away.
    import urllib.request as _url
    import json as _json
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise ComputerError("No vision model: set GEMINI_API_KEY or pass ollama_model=.")
    body = {"contents": [{"parts": [{"text": prompt},
                                    {"inline_data": {"mime_type": "image/png",
                                                     "data": png_b64}}]}]}
    try:
        req = _url.Request("https://generativelanguage.googleapis.com/v1beta/models/"
                           "gemini-3.8-flash:generateContent",
                           data=_json.dumps(body).encode("utf-8"),
                           headers={"Content-Type": "application/json",
                                    "x-goog-api-key": key})
        with _url.urlopen(req, timeout=timeout) as resp:
            data = _json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        raise ComputerError(f"Gemini vision failed: {exc}") from exc
    try:
        parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
        text = "".join(str(p.get("text", "")) for p in parts).strip()
    except (AttributeError, IndexError, KeyError):
        text = ""
    if not text:
        raise ComputerError(f"Gemini vision said nothing: {str(data)[:200]}")
    return text


def register_computer_tools(registry: Any) -> None:
    """Add the desktop tools to a ToolRegistry. Import-time safe everywhere."""
    from saleha.core.skills.tool_calling import ToolDefinition, ToolParameter

    def _window_list() -> str:
        wins = list_windows()
        if not wins:
            return "No open windows with titles."
        return "\n".join(f"- {w['title']} (pid {w['pid']})" for w in wins[:60])

    def _controls(window_title: str) -> str:
        items = list_controls(window_title)
        lines = []
        for c in items:
            box = f" at {c['box']}" if c["box"] else ""
            lines.append(f"- [{c['kind']}] {c['name']}{box}")
        return "\n".join(lines)

    registry.register(ToolDefinition(
        name="computer_windows", description="List open window titles. Read-only, needs no approval.",
        parameters=[], handler=_window_list))
    registry.register(ToolDefinition(
        name="computer_controls", description="Named buttons/fields of one window (by title part). Read-only.",
        parameters=[ToolParameter("window_title", "string", "Part of the window title.", required=True)],
        handler=_controls))
    registry.register(ToolDefinition(
        name="computer_click", description="Click a named control in a window. Asks the person first in chat.",
        parameters=[ToolParameter("window_title", "string", "Part of the window title.", required=True),
                    ToolParameter("control_name", "string", "Part of the button/field name.", required=True)],
        handler=lambda window_title, control_name: click(window_title, control_name)))
    registry.register(ToolDefinition(
        name="computer_click_at", description="Click screen coordinates x, y. Prefer computer_click by name.",
        parameters=[ToolParameter("x", "integer", "Screen x.", required=True),
                    ToolParameter("y", "integer", "Screen y.", required=True)],
        handler=lambda x, y: click_at(x, y)))
    registry.register(ToolDefinition(
        name="computer_type", description="Type text into the focused field. Asks the person first in chat.",
        parameters=[ToolParameter("text", "string", "Text to type.", required=True)],
        handler=lambda text: type_text(text)))
    registry.register(ToolDefinition(
        name="computer_press", description="Press one key: ENTER, TAB, ESC, arrows, F1-F12.",
        parameters=[ToolParameter("key", "string", "Key name.", required=True)],
        handler=lambda key: press_key(key)))
    registry.register(ToolDefinition(
        name="computer_screenshot", description="Save a screenshot for the person to verify. Returns the PNG path.",
        parameters=[], handler=screenshot))
    registry.register(ToolDefinition(
        name="computer_ground",
        description="Look at a screenshot and return screen coordinates for plain words like 'the Save button'. The guess is drawn on a copy for the person to verify; click only after that.",
        parameters=[ToolParameter("instruction", "string", "What to find, e.g. 'the Save button'.", required=True),
                    ToolParameter("shot_path", "string", "PNG to look at (fresh screenshot if empty).", required=False),
                    ToolParameter("ollama_model", "string", "Local vision model (else Gemini).", required=False)],
        handler=lambda instruction, shot_path="", ollama_model="": ground(instruction, shot_path, ollama_model)))


__all__ = ["COMPUTER_TOOLS", "ComputerError", "click", "click_at", "ground", "list_controls",
           "list_windows", "press_key", "register_computer_tools", "screenshot", "type_text"]
