"""
Tests for ClusterTrainer and multi-GPU cluster configuration generator.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from saleha.core.training.cluster_trainer import ClusterConfig, ClusterTrainer


class TestClusterTrainer(unittest.TestCase):
    def setUp(self) -> None:
        self._temp_dir = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temp_dir.name)

    def tearDown(self) -> None:
        self._temp_dir.cleanup()

    def test_deepspeed_zero3_config(self) -> None:
        cfg = ClusterConfig(
            num_gpus=4,
            gpu_type="H100",
            micro_batch_size=4,
            gradient_accumulation_steps=4,
        )
        trainer = ClusterTrainer(cfg)
        ds = trainer.generate_deepspeed_config()
        self.assertTrue(ds["bf16"]["enabled"])
        self.assertEqual(ds["zero_optimization"]["stage"], 3)
        self.assertEqual(ds["train_micro_batch_size_per_gpu"], 4)
        self.assertEqual(ds["gradient_accumulation_steps"], 4)
        # H100 parameter offload is "none" because 80GB HBM holds 14B parameters in memory
        self.assertEqual(ds["zero_optimization"]["offload_param"]["device"], "none")

    def test_accelerate_config(self) -> None:
        cfg = ClusterConfig(num_gpus=8, distributed_backend="deepspeed_zero3")
        trainer = ClusterTrainer(cfg)
        accel = trainer.generate_accelerate_config()
        self.assertEqual(accel["num_processes"], 8)
        self.assertEqual(accel["distributed_type"], "DEEPSPEED")
        self.assertEqual(accel["mixed_precision"], "bf16")

    def test_node_setup_script(self) -> None:
        cfg = ClusterConfig(use_flash_attn=True)
        trainer = ClusterTrainer(cfg)
        script = trainer.generate_node_setup_script()
        self.assertIn("deepspeed", script)
        self.assertIn("flash-attn", script)
        self.assertIn("torch==2.5.1", script)

    def test_launch_script_resolves_base_model(self) -> None:
        cfg = ClusterConfig(base_model="qwen2.5-coder:14b", num_gpus=4)
        trainer = ClusterTrainer(cfg)
        launch = trainer.generate_launch_script()
        self.assertIn("Qwen/Qwen2.5-Coder-14B-Instruct", launch)
        self.assertIn("export NUM_GPUS=4", launch)

    def test_generate_cluster_package(self) -> None:
        cfg = ClusterConfig(
            base_model="qwen2.5-coder:14b",
            num_gpus=4,
            output_model_name="test-cluster-14b",
        )
        trainer = ClusterTrainer(cfg)
        out_pkg = trainer.generate_cluster_package(str(self.tmp / "pkg"))

        self.assertTrue(Path(out_pkg["deepspeed_config"]).exists())
        self.assertTrue(Path(out_pkg["accelerate_config"]).exists())
        self.assertTrue(Path(out_pkg["setup_script"]).exists())
        self.assertTrue(Path(out_pkg["launch_script"]).exists())
        self.assertTrue(Path(out_pkg["manifest"]).exists())

        manifest_data = json.loads(Path(out_pkg["manifest"]).read_text(encoding="utf-8"))
        self.assertEqual(manifest_data["config"]["base_model"], "qwen2.5-coder:14b")
        self.assertEqual(manifest_data["config"]["num_gpus"], 4)

    def test_distributed_sft_argument_parsing(self) -> None:
        import sys

        from saleha.core.training.distributed_sft import parse_args
        old_argv = sys.argv
        try:
            sys.argv = [
                "distributed_sft.py",
                "--model_id", "Qwen/Qwen2.5-Coder-14B-Instruct",
                "--dataset_path", "test.jsonl",
                "--output_dir", "out_model",
                "--epochs", "2",
                "--lr", "0.0002",
                "--max_seq_len", "2048",
            ]
            args = parse_args()
            self.assertEqual(args.model_id, "Qwen/Qwen2.5-Coder-14B-Instruct")
            self.assertEqual(args.dataset_path, "test.jsonl")
            self.assertEqual(args.output_dir, "out_model")
            self.assertEqual(args.epochs, 2)
            self.assertEqual(args.lr, 0.0002)
            self.assertEqual(args.max_seq_len, 2048)
        finally:
            sys.argv = old_argv
