"""
Tests for AtomicASTMicroTokenizer and nano-level state transition compression.
"""

from __future__ import annotations

import unittest

from saleha.core.cognitive.atomic_ast_tokenizer import (
    AtomicASTMicroTokenizer,
    MicroToken,
    Opcode,
)


class TestAtomicASTMicroTokenizer(unittest.TestCase):
    def setUp(self) -> None:
        self.tokenizer = AtomicASTMicroTokenizer()

    def test_tokenize_basic_function(self) -> None:
        code = (
            "def add(a, b):\n"
            "    c = a + b\n"
            "    return c\n"
        )
        tokens = self.tokenizer.tokenize_source(code)
        self.assertGreater(len(tokens), 0)
        self.assertEqual(tokens[0].opcode, int(Opcode.MODULE_START))
        self.assertEqual(tokens[-1].opcode, int(Opcode.MODULE_END))

        # Check DEF_FUNC token presence
        def_tokens = [t for t in tokens if t.opcode == int(Opcode.DEF_FUNC)]
        self.assertEqual(len(def_tokens), 1)
        self.assertIsNotNone(def_tokens[0].sym_id)
        assert def_tokens[0].sym_id is not None
        self.assertEqual(self.tokenizer.reverse_symbols[def_tokens[0].sym_id], "add")
        self.assertEqual(def_tokens[0].aux_data, 2)  # 2 args (a, b)

        # Check RETURN token presence
        ret_tokens = [t for t in tokens if t.opcode == int(Opcode.RETURN)]
        self.assertEqual(len(ret_tokens), 1)

    def test_control_flow_and_loops(self) -> None:
        code = (
            "def filter_evens(nums):\n"
            "    res = []\n"
            "    for x in nums:\n"
            "        if x > 0:\n"
            "            res.append(x)\n"
            "    return res\n"
        )
        tokens = self.tokenizer.tokenize_source(code)
        opcodes = [t.opcode for t in tokens]
        self.assertIn(int(Opcode.FOR_LOOP), opcodes)
        self.assertIn(int(Opcode.IF_BRANCH), opcodes)
        self.assertIn(int(Opcode.CALL), opcodes)

    def test_serialize_to_tensor_ids(self) -> None:
        code = "x = 42"
        tokens = self.tokenizer.tokenize_source(code)
        tensor_ids = self.tokenizer.serialize_to_tensor_ids(tokens)
        self.assertIsInstance(tensor_ids, list)
        self.assertGreater(len(tensor_ids), 0)
        # Check all are integers
        for item in tensor_ids:
            self.assertIsInstance(item, int)

    def test_compression_stats(self) -> None:
        code = (
            "def compute_cycles(adj, start):\n"
            "    visited = set()\n"
            "    cycles = []\n"
            "    def dfs(curr, path):\n"
            "        if curr in path:\n"
            "            cycles.append(path)\n"
            "            return\n"
            "        visited.add(curr)\n"
            "        for nxt in adj.get(curr, []):\n"
            "            dfs(nxt, path + [curr])\n"
            "    dfs(start, [])\n"
            "    return cycles\n"
        )
        stats = self.tokenizer.compute_compression_stats(code)
        self.assertIn("raw_characters", stats)
        self.assertIn("bpe_estimated_tokens", stats)
        self.assertIn("micro_token_count", stats)
        self.assertIn("compression_ratio", stats)
        self.assertGreater(stats["compression_ratio"], 0.5)

    def test_invalid_syntax_raises_value_error(self) -> None:
        bad_code = "def syntax_error(:"
        with self.assertRaises(ValueError):
            self.tokenizer.tokenize_source(bad_code)


if __name__ == "__main__":
    unittest.main()
