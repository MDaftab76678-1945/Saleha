"""Tests for saleha.core.graph.multilang_indexer (C++, Rust, Solidity definitions)."""
from __future__ import annotations

import unittest

from saleha.core.graph.multilang_indexer import detect_language, find_definitions


class MultilangIndexerTests(unittest.TestCase):
    def test_detect_language(self) -> None:
        self.assertEqual(detect_language("src/main.cpp"), "cxx")
        self.assertEqual(detect_language("include/header.hpp"), "cxx")
        self.assertEqual(detect_language("lib.rs"), "rust")
        self.assertEqual(detect_language("Token.sol"), "solidity")
        self.assertIsNone(detect_language("script.py"))
        self.assertIsNone(detect_language("README.md"))

    def test_find_definitions_cpp(self) -> None:
        cpp_code = (
            "class Graph {\n"
            "public:\n"
            "    void add_node(int id);\n"
            "};\n"
            "void Graph::add_node(int id) {\n"
            "    // body\n"
            "}\n"
        )
        defs = find_definitions(cpp_code, "graph.cpp")
        self.assertIn("Graph", defs)
        self.assertEqual(defs["Graph"], [1])
        self.assertIn("add_node", defs)
        self.assertIn(5, defs["add_node"])

    def test_find_definitions_rust(self) -> None:
        rust_code = (
            "pub struct NodeId(u64);\n"
            "\n"
            "pub trait Runner {\n"
            "    async fn execute(&self);\n"
            "}\n"
            "pub fn initialize() {}\n"
        )
        defs = find_definitions(rust_code, "kernel.rs")
        self.assertIn("NodeId", defs)
        self.assertEqual(defs["NodeId"], [1])
        self.assertIn("Runner", defs)
        self.assertEqual(defs["Runner"], [3])
        self.assertIn("execute", defs)
        self.assertIn("initialize", defs)

    def test_find_definitions_solidity(self) -> None:
        sol_code = (
            "contract Vault {\n"
            "    function deposit() public payable {}\n"
            "}\n"
        )
        defs = find_definitions(sol_code, "Vault.sol")
        self.assertIn("Vault", defs)
        self.assertEqual(defs["Vault"], [1])
        self.assertIn("deposit", defs)
        self.assertEqual(defs["deposit"], [2])

    def test_unknown_language_returns_empty(self) -> None:
        defs = find_definitions("def foo(): pass", "script.py")
        self.assertEqual(defs, {})


if __name__ == "__main__":
    unittest.main()
