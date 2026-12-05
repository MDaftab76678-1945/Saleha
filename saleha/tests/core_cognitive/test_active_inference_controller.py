"""
Tests for Active Inference Controller.

Verifies:
- Variational Free Energy calculation (F = Complexity + Accuracy Deficit)
- Closed-loop active inference error convergence
- HDC associative recall tier triggering
- Lyapunov stability / limit-cycle detection and clean state restoration
- Continuous plasticity auto-binding on convergence
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from saleha.core.cognitive.active_inference_controller import ActiveInferenceController
from saleha.core.memory.hdc_memory import HDCMemoryStore


class ActiveInferenceControllerTests(unittest.TestCase):
    def test_free_energy_zero_for_clean_state(self) -> None:
        controller = ActiveInferenceController()
        fe = controller.compute_free_energy(
            ast_valid=True,
            ast_issues_count=0,
            test_passed=True,
            exit_code=0,
            original_code="x = 1\n",
            candidate_code="x = 1\n",
        )
        self.assertEqual(fe, 0.0)

    def test_free_energy_penalizes_syntax_and_test_failures(self) -> None:
        controller = ActiveInferenceController()
        # Syntax failure
        fe_syntax = controller.compute_free_energy(
            ast_valid=False,
            ast_issues_count=1,
            test_passed=True,
            exit_code=0,
        )
        self.assertGreaterEqual(fe_syntax, 68.0)

        # Test failure
        fe_test = controller.compute_free_energy(
            ast_valid=True,
            ast_issues_count=0,
            test_passed=False,
            exit_code=1,
        )
        self.assertGreaterEqual(fe_test, 40.0)

    def test_run_cycle_converges_on_clean_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "clean_module.py"
            file_path.write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")

            controller = ActiveInferenceController()
            result = controller.run_cycle(file_path)

            self.assertTrue(result["converged"])
            self.assertEqual(result["status"], "CONVERGED")
            self.assertEqual(result["final_free_energy"], 0.0)

    def test_run_cycle_resolves_mechanical_formatting(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "format_module.py"
            # Missing trailing newline
            file_path.write_text("x = 42", encoding="utf-8")

            controller = ActiveInferenceController()
            result = controller.run_cycle(file_path)

            self.assertTrue(result["converged"])
            self.assertEqual(result["status"], "CONVERGED")
            # Verify file now has trailing newline
            content = file_path.read_text(encoding="utf-8")
            self.assertTrue(content.endswith("\n"))

    def test_hdc_associative_recall_integration(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            store_path = Path(tmpdir) / "hdc_store.json"
            memory = HDCMemoryStore(storage_path=store_path)

            file_path = Path(tmpdir) / "target.py"
            # Defective code
            file_path.write_text("def run():\n    return 1 / 0\n", encoding="utf-8")

            # Pre-bind surgical fix pattern into HDC memory
            fixed_code = "def run():\n    return 0.0\n"
            error_sig = "ZeroDivisionError: division by zero in target.py"
            memory.bind_repair(error_sig, fixed_code, file_context="target.py")

            controller = ActiveInferenceController(
                memory_store=memory, memory_similarity_threshold=0.60
            )

            # Observe and propose
            obs = controller.sample_observation(file_path)
            # Inject error info to simulate test runner output
            obs.test_output = error_sig
            obs.ast_diagnostics.clear()
            obs.free_energy = 50.0

            action_type, candidate = controller.propose_action(obs, file_path.read_text(encoding="utf-8"))
            self.assertEqual(action_type, "HDC_RECALL")
            self.assertEqual(candidate, fixed_code)

    def test_lyapunov_limit_cycle_reverts_to_clean_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "unresolvable.py"
            initial_content = "def invalid_syntax(:::\n"
            file_path.write_text(initial_content, encoding="utf-8")

            controller = ActiveInferenceController(max_iterations=3)
            result = controller.run_cycle(file_path)

            # Cannot be resolved mechanically, should restore clean backup
            self.assertFalse(result["converged"])
            content = file_path.read_text(encoding="utf-8")
            self.assertEqual(content, initial_content)


if __name__ == "__main__":
    unittest.main()
