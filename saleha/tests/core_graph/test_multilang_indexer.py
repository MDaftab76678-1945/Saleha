"""Tests for saleha.core.graph.multilang_indexer (C++, Rust, Solidity definitions)."""
from __future__ import annotations

from saleha.core.graph.multilang_indexer import detect_language, find_definitions


def test_detect_language() -> None:
    assert detect_language("src/main.cpp") == "cxx"
    assert detect_language("include/header.hpp") == "cxx"
    assert detect_language("lib.rs") == "rust"
    assert detect_language("Token.sol") == "solidity"
    assert detect_language("script.py") is None
    assert detect_language("README.md") is None


def test_find_definitions_cpp() -> None:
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
    assert "Graph" in defs
    assert defs["Graph"] == [1]
    assert "add_node" in defs
    assert 5 in defs["add_node"]


def test_find_definitions_rust() -> None:
    rust_code = (
        "pub struct NodeId(u64);\n"
        "\n"
        "pub trait Runner {\n"
        "    async fn execute(&self);\n"
        "}\n"
        "pub fn initialize() {}\n"
    )
    defs = find_definitions(rust_code, "kernel.rs")
    assert "NodeId" in defs
    assert defs["NodeId"] == [1]
    assert "Runner" in defs
    assert defs["Runner"] == [3]
    assert "execute" in defs
    assert "initialize" in defs


def test_find_definitions_solidity() -> None:
    sol_code = (
        "contract Vault {\n"
        "    function deposit() public payable {}\n"
        "}\n"
    )
    defs = find_definitions(sol_code, "Vault.sol")
    assert "Vault" in defs
    assert defs["Vault"] == [1]
    assert "deposit" in defs
    assert defs["deposit"] == [2]


def test_unknown_language_returns_empty() -> None:
    defs = find_definitions("def foo(): pass", "script.py")
    assert defs == {}
