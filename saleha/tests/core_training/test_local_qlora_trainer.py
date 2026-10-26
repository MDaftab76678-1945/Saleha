"""Unit tests for LocalQLoRATrainer and 6GB VRAM QLoRA pipeline."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from saleha.core.training.local_qlora_trainer import (
    LocalQLoRAConfig,
    LocalQLoRAResult,
    LocalQLoRATrainer,
)


class TestLocalQLoRATrainer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.workspace = Path(self.tmpdir.name)
        self.trainer = LocalQLoRATrainer(workspace_root=self.workspace)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_qlora_config_defaults(self) -> None:
        cfg = LocalQLoRAConfig()
        self.assertEqual(cfg.base_model, "qwen2.5-coder:3b")
        self.assertEqual(cfg.max_vram_gb, 4.5)
        self.assertEqual(cfg.lora_rank, 8)
        self.assertEqual(cfg.lora_alpha, 16)
        self.assertIn("q_proj", cfg.target_modules)
        self.assertIn("v_proj", cfg.target_modules)
        self.assertEqual(cfg.output_ollama_model, "saleha-v2.6")

    def test_find_training_interpreter_fallback(self) -> None:
        # When .venv_train does not exist in workspace, falls back to sys.executable
        interp = self.trainer.find_training_interpreter()
        self.assertTrue(str(interp).endswith("python.exe") or str(interp).endswith("python"))

    def test_find_training_interpreter_when_present(self) -> None:
        fake_scripts = self.workspace / ".venv_train" / "Scripts"
        fake_scripts.mkdir(parents=True)
        fake_py = fake_scripts / "python.exe"
        fake_py.write_text("", encoding="utf-8")

        interp = self.trainer.find_training_interpreter()
        self.assertEqual(interp, fake_py)

    def test_dry_run_in_process_with_mock_cuda(self) -> None:
        mock_torch = MagicMock()
        mock_torch.cuda.is_available.return_value = True
        mock_torch.cuda.get_device_properties.return_value.total_memory = 6 * (1024**3)

        mock_peft = MagicMock()
        mock_transformers = MagicMock()
        mock_datasets = MagicMock()

        with patch.dict(
            "sys.modules",
            {
                "torch": mock_torch,
                "peft": mock_peft,
                "transformers": mock_transformers,
                "datasets": mock_datasets,
            },
        ):
            cfg = LocalQLoRAConfig(dry_run=True)
            res = self.trainer.train_in_process(cfg)
            self.assertTrue(res.success)
            self.assertEqual(res.base_model, "qwen2.5-coder:3b")
            self.assertGreaterEqual(res.training_time_sec, 0.0)

    def test_missing_cuda_honesty(self) -> None:
        mock_torch = MagicMock()
        mock_torch.cuda.is_available.return_value = False

        mock_peft = MagicMock()
        mock_transformers = MagicMock()
        mock_datasets = MagicMock()

        with patch.dict(
            "sys.modules",
            {
                "torch": mock_torch,
                "peft": mock_peft,
                "transformers": mock_transformers,
                "datasets": mock_datasets,
            },
        ):
            cfg = LocalQLoRAConfig(dry_run=False)
            res = self.trainer.train_in_process(cfg)
            self.assertFalse(res.success)
            self.assertIn("CUDA is not available", res.error)

    def test_register_with_ollama_modelfile_content(self) -> None:
        adapter_dir = self.workspace / "test_adapter"
        adapter_dir.mkdir(parents=True)
        cfg = LocalQLoRAConfig(output_ollama_model="saleha-test-model")

        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.__enter__.return_value = mock_resp

        with patch("urllib.request.urlopen", return_value=mock_resp):
            modelfile, registered = self.trainer._register_with_ollama(adapter_dir, cfg)
            self.assertTrue(registered)
            self.assertIsNotNone(modelfile)
            content = modelfile.read_text(encoding="utf-8")
            self.assertIn("FROM qwen2.5-coder:3b", content)
            self.assertIn("ADAPTER ", content)
            self.assertIn("PARAMETER temperature 0.2", content)

    def test_train_in_process_dry_run(self) -> None:
        """Verifies in-process training execution with zero subprocess overhead."""
        trainer = LocalQLoRATrainer(workspace_root=self.workspace)
        cfg = LocalQLoRAConfig(dry_run=True)
        res = trainer.train(cfg)
        self.assertTrue(res.success, res.error)
        self.assertEqual(res.base_model, "qwen2.5-coder:3b")

    def test_dispatch_alias_dry_run(self) -> None:
        """Verifies dispatch alias routes directly to in-process execution."""
        trainer = LocalQLoRATrainer(workspace_root=self.workspace)
        cfg = LocalQLoRAConfig(dry_run=True)
        res = trainer.dispatch(cfg)
        self.assertTrue(res.success, res.error)
        self.assertEqual(res.base_model, "qwen2.5-coder:3b")


if __name__ == "__main__":
    unittest.main()
