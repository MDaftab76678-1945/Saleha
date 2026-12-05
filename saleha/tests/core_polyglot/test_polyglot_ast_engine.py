"""Unit tests for Native Polyglot AST & Concrete Syntax Tree Engine."""

from __future__ import annotations

import unittest

from saleha.core.polyglot.polyglot_ast_engine import PolyglotASTEngine


class PolyglotASTEngineTests(unittest.TestCase):

    def setUp(self) -> None:
        self.engine = PolyglotASTEngine()

    def test_detect_language(self) -> None:
        self.assertEqual(self.engine.detect_language("server.py"), "python")
        self.assertEqual(self.engine.detect_language("App.tsx"), "typescript")
        self.assertEqual(self.engine.detect_language("main.go"), "go")
        self.assertEqual(self.engine.detect_language("lib.rs"), "rust")
        self.assertEqual(self.engine.detect_language("Service.java"), "java")

    def test_parse_python_ast(self) -> None:
        code = "class Calculator:\n    def add(self, a, b):\n        return a + b\n"
        syms = self.engine.parse_python("calc.py", code)
        self.assertEqual(len(syms), 2)
        names = [s.name for s in syms]
        self.assertIn("Calculator", names)
        self.assertIn("add", names)

    def test_parse_javascript_typescript(self) -> None:
        code = "export async function fetchUser(id: string) {}\nexport class UserService {}\nconst logEvent = () => {}"
        syms = self.engine.parse_javascript_typescript("api.ts", code)
        self.assertEqual(len(syms), 3)
        names = [s.name for s in syms]
        self.assertIn("fetchUser", names)
        self.assertIn("UserService", names)
        self.assertIn("logEvent", names)

    def test_parse_go_functions_and_structs(self) -> None:
        code = "type Server struct {}\nfunc (s *Server) Start() {}\nfunc HandleRequest() {}"
        syms = self.engine.parse_go("server.go", code)
        self.assertEqual(len(syms), 3)
        names = [s.name for s in syms]
        self.assertIn("Server", names)
        self.assertIn("Start", names)
        self.assertIn("HandleRequest", names)

    def test_parse_rust_functions_and_structs(self) -> None:
        code = "pub struct Config {\n    pub port: u16,\n}\npub async fn run_server() {\n    println!(\"ready\");\n}"
        syms = self.engine.parse_rust("main.rs", code)
        self.assertEqual(len(syms), 2)
        names = [s.name for s in syms]
        self.assertIn("Config", names)
        self.assertIn("run_server", names)
        # Block spans must cover balanced braces, not single line
        cfg = next(s for s in syms if s.name == "Config")
        self.assertEqual(cfg.start_line, 1)
        self.assertEqual(cfg.end_line, 3)

    def test_parse_java_classes(self) -> None:
        code = "public class PaymentGateway {\n    public void processPayment() {}\n}"
        syms = self.engine.parse_java("PaymentGateway.java", code)
        self.assertGreater(len(syms), 0)
        self.assertEqual(syms[0].name, "PaymentGateway")

    def test_tree_sitter_available_and_cst_parsing(self) -> None:
        self.assertTrue(self.engine.has_tree_sitter)
        py_code = "def calculate_sum(a: int, b: int) -> int:\n    return a + b\n"
        cst = self.engine.parse_cst("calc.py", py_code)
        self.assertEqual(cst.language, "python")
        self.assertFalse(cst.has_error)
        self.assertGreaterEqual(len(cst.symbols), 1)
        self.assertEqual(cst.symbols[0].name, "calculate_sum")

    def test_has_syntax_errors_across_languages(self) -> None:
        # Python
        self.assertFalse(self.engine.has_syntax_errors("test.py", "def valid_fn():\n    return 42\n"))
        self.assertTrue(self.engine.has_syntax_errors("test.py", "def broken_syntax(:\n    return 42\n"))

        # Rust
        self.assertFalse(self.engine.has_syntax_errors("test.rs", "pub fn add(a: i32, b: i32) -> i32 { a + b }"))
        self.assertTrue(self.engine.has_syntax_errors("test.rs", "pub fn broken( { a + b }"))

        # Go
        self.assertFalse(self.engine.has_syntax_errors("test.go", "package main\nfunc Add(a int, b int) int { return a + b }"))
        self.assertTrue(self.engine.has_syntax_errors("test.go", "func Broken( { return }"))

        # TypeScript
        self.assertFalse(self.engine.has_syntax_errors("test.ts", "export function multiply(a: number, b: number): number { return a * b; }"))
        self.assertTrue(self.engine.has_syntax_errors("test.ts", "function ( { broken syntax }"))


if __name__ == "__main__":
    unittest.main()

