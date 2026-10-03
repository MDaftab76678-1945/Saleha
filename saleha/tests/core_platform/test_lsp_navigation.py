"""Unit tests for Real LSP Navigation Engine."""

from __future__ import annotations

import os
import tempfile
import unittest

from saleha.core.platform.lsp_navigation import LSPNavigationEngine


class LSPNavigationEngineTests(unittest.TestCase):

    def setUp(self) -> None:
        self.tmpdir_obj = tempfile.TemporaryDirectory()
        self.tmpdir = self.tmpdir_obj.name
        self.engine = LSPNavigationEngine(root_dir=self.tmpdir)

        # Create multi-file workspace
        # File 1: utils.py
        utils_code = (
            '"""Utility functions."""\n\n'
            'def format_currency(amount: float, symbol: str = "$") -> str:\n'
            '    """Formats float as currency."""\n'
            '    return f"{symbol}{amount:.2f}"\n\n'
            'class MathHelper:\n'
            '    """Math utility class."""\n'
            '    @staticmethod\n'
            '    def add(a: int, b: int) -> int:\n'
            '        return a + b\n\n'
            '    def multiply(self, a: int, b: int) -> int:\n'
            '        return a * b\n'
        )
        with open(os.path.join(self.tmpdir, "utils.py"), "w", encoding="utf-8") as f:
            f.write(utils_code)

        # File 2: service.py
        service_code = (
            'from utils import format_currency, MathHelper\n\n'
            'def process_transaction(val: float) -> str:\n'
            '    total = MathHelper.add(int(val), 10)\n'
            '    return format_currency(float(total))\n'
        )
        with open(os.path.join(self.tmpdir, "service.py"), "w", encoding="utf-8") as f:
            f.write(service_code)

        # File 3: large.py for folding test
        large_lines = ["def huge_workload():\n", '    """Does heavy processing."""\n']
        for i in range(120):
            large_lines.append(f"    x_{i} = {i} * 2\n")
        large_lines.append("    return x_119\n")
        with open(os.path.join(self.tmpdir, "large.py"), "w", encoding="utf-8") as f:
            f.writelines(large_lines)

        self.engine.index_workspace(force=True)

    def tearDown(self) -> None:
        self.tmpdir_obj.cleanup()

    def test_goto_definition(self) -> None:
        # 1. Top-level function
        defs = self.engine.goto_definition("format_currency")
        self.assertEqual(len(defs), 1)
        self.assertEqual(defs[0].symbol_name, "format_currency")
        self.assertEqual(defs[0].file_path, "utils.py")
        self.assertEqual(defs[0].line, 3)
        self.assertEqual(defs[0].kind, "function")
        self.assertIn("def format_currency", defs[0].signature)

        # 2. Class definition
        class_defs = self.engine.goto_definition("MathHelper")
        self.assertEqual(len(class_defs), 1)
        self.assertEqual(class_defs[0].kind, "class")
        self.assertEqual(class_defs[0].line, 7)

        # 3. Method definition (qualified)
        method_defs = self.engine.goto_definition("MathHelper.add")
        self.assertEqual(len(method_defs), 1)
        self.assertEqual(method_defs[0].kind, "method")
        self.assertEqual(method_defs[0].parent_class, "MathHelper")

        # 4. Method definition (bare)
        bare_defs = self.engine.goto_definition("multiply")
        self.assertEqual(len(bare_defs), 1)
        self.assertEqual(bare_defs[0].symbol_name, "multiply")
        self.assertEqual(bare_defs[0].parent_class, "MathHelper")

    def test_context_aware_ranking(self) -> None:
        # Create same-named function in another file
        other_code = "def format_currency(val: float) -> str:\n    return str(val)\n"
        with open(os.path.join(self.tmpdir, "other.py"), "w", encoding="utf-8") as f:
            f.write(other_code)
        self.engine.invalidate_file("other.py")

        # Looking up format_currency with context_file="service.py"
        # service.py imports utils.py, so utils.py should rank higher than other.py
        defs = self.engine.goto_definition("format_currency", context_file="service.py")
        self.assertGreaterEqual(len(defs), 2)
        self.assertEqual(defs[0].file_path, "utils.py")

    def test_find_references(self) -> None:
        # format_currency is called in service.py
        refs = self.engine.find_references("format_currency")
        self.assertGreaterEqual(len(refs), 1)
        service_ref = [r for r in refs if r.caller_file == "service.py"][0]
        self.assertEqual(service_ref.caller_file, "service.py")
        self.assertEqual(service_ref.caller_line, 5)
        self.assertIn("format_currency", service_ref.source_line)

    def test_inspect_symbol(self) -> None:
        detail = self.engine.inspect_symbol("format_currency")
        self.assertIsNotNone(detail)
        assert detail is not None
        self.assertEqual(detail.symbol, "format_currency")
        self.assertEqual(detail.file_path, "utils.py")
        self.assertIn("Formats float as currency.", detail.docstring)
        self.assertIn("def format_currency", detail.signature)
        self.assertIn('return f"{symbol}{amount:.2f}"', detail.body_snippet)
        self.assertGreaterEqual(len(detail.callers), 1)

    def test_inspect_symbol_cognitive_folding(self) -> None:
        # Huge function > 80 lines should be folded to protect cognitive budget
        detail = self.engine.inspect_symbol("huge_workload", max_lines=40)
        self.assertIsNotNone(detail)
        assert detail is not None
        self.assertIn("Folded", detail.body_snippet)
        self.assertIn("huge_workload", detail.body_snippet)
        self.assertIn("return x_119", detail.body_snippet)

    def test_get_document_symbols(self) -> None:
        syms = self.engine.get_document_symbols("utils.py")
        names = [s.name for s in syms]
        self.assertIn("format_currency", names)
        self.assertIn("MathHelper", names)

        # Check methods under class
        math_cls = [s for s in syms if s.name == "MathHelper"][0]
        method_names = [m.name for m in math_cls.children]
        self.assertIn("add", method_names)
        self.assertIn("multiply", method_names)

    def test_incremental_invalidation(self) -> None:
        # Append a new function to utils.py
        with open(os.path.join(self.tmpdir, "utils.py"), "a", encoding="utf-8") as f:
            f.write("\ndef brand_new_function():\n    return 42\n")

        # Before invalidation, it is not present in cache
        self.assertEqual(len(self.engine.goto_definition("brand_new_function")), 0)

        # Invalidate file in <2ms
        self.engine.invalidate_file("utils.py")

        # Now it is instantly found
        defs = self.engine.goto_definition("brand_new_function")
        self.assertEqual(len(defs), 1)
        self.assertEqual(defs[0].symbol_name, "brand_new_function")

    def test_search_workspace_symbols(self) -> None:
        matches = self.engine.search_workspace_symbols("format")
        self.assertTrue(any(m.symbol_name == "format_currency" for m in matches))

        matches_math = self.engine.search_workspace_symbols("Math")
        self.assertTrue(any(m.symbol_name == "MathHelper" for m in matches_math))


if __name__ == "__main__":
    unittest.main()
