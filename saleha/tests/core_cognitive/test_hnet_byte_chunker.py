"""
Unit tests for H-Net Tokenizer-Free Dynamic Byte-to-Concept Chunker.
"""

from __future__ import annotations

import unittest

from saleha.core.cognitive.hnet_byte_chunker import (
    HNetChunkingOutput,
    PurePythonByteChunker,
    build_pytorch_hnet_router,
    is_torch_available,
)


class TestHNetByteChunker(unittest.TestCase):
    def test_pure_python_byte_chunking(self) -> None:
        chunker = PurePythonByteChunker(target_ratio=4.0, threshold=0.5)
        raw_code = b"def add_numbers(a, b):\n    return a + b\n"
        out = chunker.chunk_bytes(raw_code)

        self.assertIsInstance(out, HNetChunkingOutput)
        self.assertGreater(len(out.concept_vectors), 0)
        self.assertEqual(len(out.boundary_mask), len(raw_code))
        self.assertEqual(len(out.boundary_probabilities), len(raw_code))
        self.assertGreater(out.compression_ratio, 1.0)

        # Concatenating all chunk bytes must equal the exact original bytes
        reconstructed = b"".join(out.concept_vectors)
        self.assertEqual(reconstructed, raw_code)

    def test_pytorch_hnet_guard(self) -> None:
        if not is_torch_available():
            with self.assertRaises(RuntimeError):
                build_pytorch_hnet_router()
        else:
            import importlib
            torch = importlib.import_module("torch")
            cls = build_pytorch_hnet_router()
            router = cls(d_model=32, target_compression_ratio=4.0)
            indices = torch.randint(0, 255, (2, 16))
            masked_states, p_boundary, aux_loss, dechunk_fn = router(indices)
            self.assertEqual(masked_states.shape, (2, 16, 32))
            self.assertEqual(p_boundary.shape, (2, 16))
            self.assertGreaterEqual(aux_loss.item(), 0.0)

            # Test dechunking
            upsampled = dechunk_fn(masked_states)
            self.assertEqual(upsampled.shape, (2, 16, 32))
