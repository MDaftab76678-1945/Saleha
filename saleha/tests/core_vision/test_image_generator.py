"""
Tests for Saleha Visual Image & Asset Synthesis Engine (saleha/core/vision/image_generator.py).
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.vision.image_generator import SalehaImageGenerator


class ImageGeneratorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.out_dir = Path(self.tmp_dir.name)
        self.gen = SalehaImageGenerator(default_output_dir=str(self.out_dir))

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_generate_svg_creates_valid_xml(self) -> None:
        target = self.out_dir / "nebula.svg"
        res = self.gen.generate(
            prompt="celestial spiral galaxy",
            output_path=str(target),
            format="svg",
            width=640,
            height=480,
            seed=42,
        )
        self.assertTrue(res.success)
        self.assertEqual(res.generator_mode, "vector_svg")
        self.assertTrue(target.is_file())
        self.assertGreater(target.stat().st_size, 100)

        content = target.read_text(encoding="utf-8")
        self.assertTrue(content.startswith("<svg"))
        self.assertIn("celestial spiral galaxy", content)
        self.assertIn('viewBox="0 0 640 480"', content)

    def test_generate_png_creates_valid_png_header(self) -> None:
        from PIL import Image

        target = self.out_dir / "planet.png"
        res = self.gen.generate(
            prompt="deep space exoplanet",
            output_path=str(target),
            format="png",
            width=256,
            height=256,
            seed=101,
        )
        self.assertTrue(res.success)
        self.assertEqual(res.generator_mode, "procedural_raster")
        self.assertTrue(target.is_file())

        # Validate PNG magic bytes: \x89PNG\r\n\x1a\n
        header = target.read_bytes()[:8]
        self.assertEqual(header, b"\x89PNG\r\n\x1a\n")

        # Open and inspect with Pillow
        with Image.open(str(target)) as img:
            self.assertEqual(img.size, (256, 256))
            self.assertEqual(img.format, "PNG")

    def test_generate_webp_creates_valid_webp(self) -> None:
        target = self.out_dir / "satellite.webp"
        res = self.gen.generate(
            prompt="planetary satellite orbit",
            output_path=str(target),
            format="webp",
            width=128,
            height=128,
            seed=202,
        )
        self.assertTrue(res.success)
        self.assertTrue(target.is_file())
        self.assertGreater(target.stat().st_size, 50)

        # Validate RIFF header
        header = target.read_bytes()[:12]
        self.assertTrue(header.startswith(b"RIFF"))
        self.assertIn(b"WEBP", header)

    def test_deterministic_seed_reproducibility(self) -> None:
        f1 = self.out_dir / "run1.png"
        f2 = self.out_dir / "run2.png"
        f3 = self.out_dir / "run3.png"

        self.gen.generate("quantum crystal", output_path=str(f1), seed=999)
        self.gen.generate("quantum crystal", output_path=str(f2), seed=999)
        self.gen.generate("quantum crystal", output_path=str(f3), seed=888)

        # Same seed must yield identical bytes
        self.assertEqual(f1.read_bytes(), f2.read_bytes())
        # Different seed must yield distinct bytes
        self.assertNotEqual(f1.read_bytes(), f3.read_bytes())

    def test_unsupported_format_returns_clean_error(self) -> None:
        res = self.gen.generate("test prompt", format="invalid_format")
        self.assertFalse(res.success)
        self.assertIn("Unsupported format", str(res.error))

    def test_cli_image_command_execution(self) -> None:
        target = self.out_dir / "cli_test.png"
        runner = CliRunner()
        result = runner.invoke(
            cli,
            ["image", "supernova event", "-f", "png", "-o", str(target), "--seed", "7", "--json"],
        )
        self.assertEqual(result.exit_code, 0, f"{result.output}{result.exception!r}")

        parsed = json.loads(result.output)
        self.assertTrue(parsed["success"])
        self.assertEqual(parsed["format"], "png")
        self.assertTrue(target.is_file())
        self.assertGreater(target.stat().st_size, 100)


if __name__ == "__main__":
    unittest.main()
