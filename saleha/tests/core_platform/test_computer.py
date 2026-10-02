"""Desktop control without a desktop: everything is faked except the rules."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from unittest import mock

from saleha.core.platform import computer
from saleha.core.platform.computer import ComputerError
from saleha.core.skills.tool_calling import ToolRegistry


class _Rect:
    def __init__(self) -> None:
        self.left, self.top, self.right, self.bottom = 1, 2, 3, 4


class _El:
    clicked: list = []

    def __init__(self, name: str, kind: str = "Button") -> None:
        self._name = name
        self._kind = kind
        self.element_info = mock.Mock(control_type=kind)

    def window_text(self) -> str:
        return self._name

    def rectangle(self) -> _Rect:
        return _Rect()

    def click_input(self) -> None:
        _El.clicked.append(self._name)


class _Win:
    def __init__(self, title: str, controls: list) -> None:
        self._title = title
        self._controls = controls

    def window_text(self) -> str:
        return self._title

    def process_id(self) -> int:
        return 4242

    def set_focus(self) -> None:
        pass

    def descendants(self) -> list:
        return self._controls


def _desktop(titles: list) -> mock.Mock:
    d = mock.Mock()
    d.windows.return_value = [_Win(t, [_El("Save"), _El("Cancel")]) for t in titles]
    return d


class ComputerTests(unittest.TestCase):
    def test_windows_and_controls_are_text(self) -> None:
        with mock.patch("pywinauto.Desktop", return_value=_desktop(["Notes", ""])) :
            wins = computer.list_windows()
        self.assertEqual(wins, [{"title": "Notes", "pid": 4242}])
        with mock.patch("pywinauto.Desktop", return_value=_desktop(["Notes"])):
            ctrls = computer.list_controls("notes")
        self.assertEqual([(c["name"], c["kind"]) for c in ctrls], [("Save", "Button"), ("Cancel", "Button")])
        self.assertEqual(ctrls[0]["box"], [1, 2, 3, 4])

    def test_click_needs_one_match(self) -> None:
        with mock.patch("pywinauto.Desktop", return_value=_desktop(["Notes", "Notebook"])):
            with self.assertRaises(ComputerError) as two:
                computer.click("note", "Save")
            self.assertIn("several windows", str(two.exception))
            with self.assertRaises(ComputerError):
                computer.click("notes", "Nope")
            _El.clicked.clear()
            self.assertIn("Clicked", computer.click("notes", "sav"))
            self.assertEqual(_El.clicked, ["Save"])

    def test_keys_are_allowlisted(self) -> None:
        with self.assertRaises(ComputerError) as bad:
            computer.press_key("SUPER")
        self.assertIn("not allowed", str(bad.exception))
        sent: list = []
        fake_kb = mock.Mock()
        fake_kb.send_keys.side_effect = lambda s, **_: sent.append(s)
        with mock.patch.dict(sys.modules, {"pywinauto.keyboard": fake_kb}):
            computer.press_key("enter")
            computer.type_text("hi {there}")
        self.assertEqual(sent, ["{ENTER}", "hi {{}there{}}"])
        with self.assertRaises(ComputerError):
            computer.type_text("   ")

    def test_screenshot_saves_and_prunes(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            import time as _time
            base = _time.time() - 100
            for i in range(3):
                p = os.path.join(tmp, f"shot-{i}.png")
                open(p, "w").write("old")
                os.utime(p, (base + i, base + i))
            shot = mock.Mock(rgb=b"123", size=(2, 1))
            grabber = mock.Mock()
            grabber.monitors = [{"x": 0}, {"x": 1}]
            grabber.grab.return_value = shot
            ctx = mock.MagicMock()
            ctx.__enter__.return_value = grabber
            fake_mss = mock.Mock()
            fake_mss.mss.return_value = ctx
            fake_tools = mock.Mock()
            # Attribute access, not sys.modules: `import mss` then `mss.tools`
            # reads the attribute off the mocked module.
            fake_mss.tools = fake_tools
            written: list = []

            def _write_png(rgb: bytes, size: object, output: str) -> None:
                with open(output, "w") as fh:
                    fh.write("png")
                written.append(output)

            fake_tools.to_png.side_effect = _write_png
            with mock.patch.dict(sys.modules, {"mss": fake_mss, "mss.tools": fake_tools}), \
                    mock.patch.object(computer, "SHOT_DIR", tmp), \
                    mock.patch.object(computer, "MAX_SHOTS", 2):
                path = computer.screenshot()
            self.assertTrue(path.startswith(tmp))
            self.assertEqual(sorted(os.listdir(tmp)), sorted([os.path.basename(path), "shot-2.png"]))

    def test_ground_returns_scaled_point_with_proof(self) -> None:
        from PIL import Image
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            shot = os.path.join(tmp, "s.png")
            Image.new("RGB", (200, 100), "white").save(shot)
            with mock.patch.object(computer, "_ask_gemini_vision", return_value='{"x": 500, "y": 250}'):
                out = computer.ground("the thing", shot_path=shot)
            self.assertIn("(100, 25)", out)
            self.assertIn("-marked.png", out)
            self.assertTrue(os.path.isfile(out.rsplit("Verify: ", 1)[1].rstrip(".")))

    def test_ground_refuses_garbage(self) -> None:
        from PIL import Image
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            shot = os.path.join(tmp, "s.png")
            Image.new("RGB", (10, 10), "white").save(shot)
            with mock.patch.object(computer, "_ask_gemini_vision", return_value="no json here"):
                with self.assertRaises(ComputerError):
                    computer.ground("x", shot_path=shot)
            with self.assertRaises(ComputerError):
                computer.ground("   ", shot_path=shot)

    def test_tools_register_and_refuse_gracefully(self) -> None:
        reg = ToolRegistry()
        for name in computer.COMPUTER_TOOLS:
            self.assertIsNotNone(reg.get(name), name)
        bad = reg.execute("computer_press", key="SUPER")
        self.assertFalse(bad.success)
        self.assertIn("not allowed", bad.error)

    def test_off_windows_everything_says_so(self) -> None:
        with mock.patch.object(computer.sys, "platform", "linux"):
            for fn in (computer.list_windows, computer.screenshot):
                with self.assertRaises(ComputerError) as err:
                    fn()
                self.assertIn("Windows", str(err.exception))


if __name__ == "__main__":
    unittest.main()
