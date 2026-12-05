import unittest

from saleha.cli.tui_canvas import (
    build_file_tree,
    build_tui_layout,
    render_ascii_orbit,
    render_circuit_diagram,
    render_image_preview_box,
)


class TUICanvasTests(unittest.TestCase):
    def test_build_file_tree(self):
        tree = build_file_tree(".", max_depth=1)
        self.assertIsNotNone(tree)
        self.assertTrue(len(tree.children) > 0)

    def test_build_tui_layout_structure(self):
        layout = build_tui_layout(
            active_profile="agent_sde",
            chat_messages=[{"role": "user", "text": "Build auth"}, {"role": "assistant", "text": "Starting swarm"}],
            sec_issues_count=0,
            dag_tasks_count=4,
            visual_canvas_text="[Circuit Block Diagram]",
        )
        self.assertIsNotNone(layout)
        self.assertIsNotNone(layout["header"])
        self.assertIsNotNone(layout["body"])
        self.assertIsNotNone(layout["footer"])
        self.assertIsNotNone(layout["left"])
        self.assertIsNotNone(layout["center"])
        self.assertIsNotNone(layout["right"])

    def test_visual_canvas_renderers(self):
        orbit_ascii = render_ascii_orbit(altitude_km=500.0, body="Mars", period_min=110.0, speed_km_s=3.4)
        self.assertIn("Keplerian Orbit: Mars", orbit_ascii)
        self.assertIn("500.0 km", orbit_ascii)

        circuit_ascii = render_circuit_diagram(module_name="counter_16", width=16, circuit_class="counter")
        self.assertIn("Module: counter_16", circuit_ascii)
        self.assertIn("16-bit COUNTER", circuit_ascii)

        img_box = render_image_preview_box(file_path="assets/test.svg", prompt="cyber network", width=512, height=512)
        self.assertIn("Visual Asset: test.svg", img_box)
        self.assertIn("512x512", img_box)

    def test_start_tui_canvas_interactive_commands(self):
        from unittest.mock import MagicMock

        from saleha.cli.tui_canvas import start_tui_canvas

        mock_console = MagicMock()
        mock_console.input.side_effect = [
            "/image test prompt",
            "/silicon 16-bit up counter",
            "/orbit",
            "/exit",
        ]
        start_tui_canvas(console=mock_console, interactive=True)
        self.assertEqual(mock_console.input.call_count, 4)


if __name__ == "__main__":
    unittest.main()


