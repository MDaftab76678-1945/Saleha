"""Unit tests for AST-Guided Speculative Prefix Trie (AgSpec Engine)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from saleha.core.cognitive.speculative_trie import ASTSpeculativeTrie, SpeculativeDraft


class TestASTSpeculativeTrie(unittest.TestCase):
    def setUp(self) -> None:
        self.trie = ASTSpeculativeTrie()

    def test_insert_and_speculate(self) -> None:
        self.trie.insert("calculate_total", symbol_kind="function")
        self.trie.insert("calculate_tax", symbol_kind="function")
        self.trie.insert("calibrate_sensor", symbol_kind="function")

        drafts = self.trie.speculate("calc")
        self.assertGreaterEqual(len(drafts), 2)
        completions = [d.completion for d in drafts]
        self.assertIn("ulate_total", completions)
        self.assertIn("ulate_tax", completions)

    def test_index_source_code_extracts_definitions(self) -> None:
        code = """
import os
from math import sqrt, pi

class PaymentProcessor:
    def process_transaction(self, account_id: str, amount: float) -> bool:
        fee = amount * 0.02
        return True
"""
        count = self.trie.index_source_code(code, file_origin="payment.py")
        self.assertGreater(count, 5)

        # Speculate class name
        drafts_class = self.trie.speculate("Pay")
        self.assertTrue(any(d.completion == "mentProcessor" for d in drafts_class))

        # Speculate method name
        drafts_method = self.trie.speculate("process_")
        self.assertTrue(any(d.completion == "transaction" for d in drafts_method))

    def test_index_workspace_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "module_a.py").write_text("def fetch_user_record(user_id: int):\n    pass\n", encoding="utf-8")
            (root / "module_b.py").write_text("def fetch_order_details(order_id: int):\n    pass\n", encoding="utf-8")

            total = self.trie.index_workspace(root)
            self.assertGreater(total, 0)

            drafts = self.trie.speculate("fetch_")
            completions = [d.completion for d in drafts]
            self.assertTrue(any("user_record" in c for c in completions))
            self.assertTrue(any("order_details" in c for c in completions))

    def test_verify_draft_syntactic_validity(self) -> None:
        self.trie.insert("assert isinstance(x, int)", symbol_kind="idiom")

        draft = SpeculativeDraft(
            completion="isinstance(x, int)",
            confidence=0.9,
            depth=18,
            symbol_kind="call",
        )
        self.assertTrue(ASTSpeculativeTrie.verify_draft("assert ", draft))

        bad_draft = SpeculativeDraft(
            completion="def (broken syntax :::",
            confidence=0.1,
            depth=10,
            symbol_kind="broken",
        )
        self.assertFalse(ASTSpeculativeTrie.verify_draft("", bad_draft))
