"""
Unit tests for Rust Native Intent Kernel & CPG AST Slicer Binding.

Validates:
1. Rust intent kernel binary discovery, availability, and status.
2. CPG 3-Tier hierarchical context slicing for local models (<2000 token ceiling).
3. CLI integration: `saleha ik status`, `saleha ik run --slice-file`, and `saleha ik solve`.
4. Orchestrator integration: `use_cpg_slicer` and `use_rust_kernel` flags.
"""

from pathlib import Path
from unittest.mock import MagicMock

from click.testing import CliRunner

from saleha.agents.coder import CodeResult
from saleha.agents.planner import PlanResult
from saleha.agents.reviewer import ReviewResult
from saleha.cli.commands import cli
from saleha.core.cognitive.cpg_context_slicer import CPGContextSlicer, HierarchicalContextSlice
from saleha.core.platform import intent_kernel
from saleha.orchestrator import SalehaOrchestrator

SAMPLE_MONOLITHIC_CODE = """
import os
import sys
import json
from typing import List, Dict, Optional

GLOBAL_TIMEOUT = 30.0
DEFAULT_HOST = "127.0.0.1"

class MetricsCollector:
    def __init__(self, prefix: str = "metric"):
        self.prefix = prefix
        self.points: List[float] = []

    def record_point(self, value: float) -> None:
        self.points.append(value)

    def compute_average(self) -> float:
        if not self.points:
            return 0.0
        return sum(self.points) / len(self.points)

def helper_format_log(msg: str) -> str:
    return f"[LOG] {msg}"

def target_worker_engine(items: List[float], collector: MetricsCollector) -> float:
    \"\"\"Target function under optimization.\"\"\"
    for val in items:
        collector.record_point(val)
    avg = collector.compute_average()
    formatted = helper_format_log(str(avg))
    return avg

def unrelated_dead_function_one(x: int) -> int:
    return x * x * x

def unrelated_dead_function_two(text: str) -> str:
    return text.upper()
"""


def test_rust_kernel_availability_and_status() -> None:
    assert intent_kernel.is_available() is True
    status = intent_kernel.get_status()
    assert status.get("available") is True
    assert status.get("returncode") == 0
    assert "INTENT KERNEL STATUS" in status.get("stdout", "")


def test_cpg_hierarchical_slicing_token_reduction() -> None:
    # Add dummy code to make file large enough for meaningful AST pruning
    large_code = SAMPLE_MONOLITHIC_CODE + "\n" + "\n".join(
        f"def dead_work_{i}(val: int) -> int:\n    return val * {i}\n" for i in range(50)
    )
    slicer = CPGContextSlicer()
    hier_slice: HierarchicalContextSlice = slicer.slice_hierarchical(
        large_code,
        target_symbol="target_worker_engine",
        max_tokens=2048,
    )

    assert isinstance(hier_slice, HierarchicalContextSlice)
    assert hier_slice.target_symbol == "target_worker_engine"
    assert hier_slice.compression_ratio > 0.0
    assert hier_slice.total_tokens_est < 1000

    # Ensure target function and its dependencies are present
    assert "def target_worker_engine" in hier_slice.tier3_working_slice
    assert "def helper_format_log" in hier_slice.tier3_working_slice
    assert "class MetricsCollector" in hier_slice.tier3_working_slice

    # Ensure unrelated functions were pruned
    assert "def unrelated_dead_function_one" not in hier_slice.tier3_working_slice
    assert "def dead_work_25" not in hier_slice.tier3_working_slice

    rendered = hier_slice.render_prompt_context()
    assert "### Tier 1: Repository & Global Symbol Outlines" in rendered
    assert "### Tier 3: Active Working Slice" in rendered


def test_cli_ik_status_command() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["ik", "status"])
    assert result.exit_code == 0
    assert "Rust Intent Kernel Status" in result.output
    assert "INTENT KERNEL STATUS" in result.output


def test_cli_ik_run_with_slice_file(tmp_path: Path) -> None:
    code_file = tmp_path / "monolith.py"
    large_code = SAMPLE_MONOLITHIC_CODE + "\n" + "\n".join(
        f"def dead_work_{i}(val: int) -> int:\n    return val * {i}\n" for i in range(50)
    )
    code_file.write_text(large_code, encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "ik",
            "run",
            "Inspect memory status",
            "--slice-file",
            str(code_file),
            "--target-symbol",
            "target_worker_engine",
            "--dry-run",
        ],
    )
    assert result.exit_code == 0
    assert "CPG AST Slicer:" in result.output
    assert "Dispatching to Rust Intent Kernel:" in result.output
    assert "Mission completed successfully" in result.output or "INTENT KERNEL" in result.output


def test_orchestrator_cpg_slicing_and_rust_kernel_flags(tmp_path: Path) -> None:
    ctx_dir = tmp_path / "project"
    ctx_dir.mkdir()
    code_file = ctx_dir / "worker.py"
    large_code = SAMPLE_MONOLITHIC_CODE + "\n" + "\n".join(
        f"def dead_work_{i}(val: int) -> int:\n    return val * {i}\n" for i in range(50)
    )
    code_file.write_text(large_code, encoding="utf-8")

    orch = SalehaOrchestrator(model="qwen2.5-coder:3b", max_healing_attempts=2)
    orch.planner = MagicMock()
    orch.planner.create_plan.return_value = PlanResult(
        success=True,
        steps=["Step 1: slice context", "Step 2: compute"],
        raw_response="plan",
        recommendation="proceed",
        complexity_score=0.6,
    )
    orch.coder = MagicMock()
    orch.coder.generate_code.return_value = CodeResult(
        success=True,
        code="def compute(a, b):\n    return a + b\n",
        attempts=1,
        model_used="qwen2.5-coder:3b",
        language="python",
    )
    orch.reviewer = MagicMock()
    orch.reviewer.review_code.return_value = ReviewResult(approved=True, feedback="Approved")

    res = orch.execute_task(
        "Optimize worker metrics",
        context_dir=str(ctx_dir),
        use_cpg_slicer=True,
        use_rust_kernel=True,
    )
    assert res.success is True
    assert res.verified is True
    assert res.rust_kernel_used is True
    assert "Rust Intent Kernel fast-path plan verified and bound." in res.log
    assert hasattr(res, "cpg_slice_applied")

