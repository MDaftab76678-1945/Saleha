"""
Saleha Core: RLVR (Reinforcement Learning with Verifiable Rewards) Dataset Ingester.

Fetches reasoning traces (<think>...</think>) and code solutions paired with
ground-truth assertions from HuggingFace, then physically verifies every single
candidate in an isolated hardware sandbox (UniversalSandbox) before accepting
it into the training corpus.

Guarantees:
- Zero fabricated samples: Only code that exits 0 against real assertions is saved.
- Strict isolation: Runs in UniversalSandbox with memory ceilings and timeout kill.
- ChatML output: Formats verified traces directly for local 4B model fine-tuning.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Generator, List, Optional, Tuple

from saleha.core.sandbox.universal_sandbox import UniversalSandbox


@dataclass
class RLVRSample:
    sample_id: str
    prompt: str
    reasoning_trace: str
    code_solution: str
    ground_truth_tests: List[str]
    difficulty: int = 1
    execution_time_ms: float = 0.0
    verified: bool = False

    def to_chatml(self, system_prompt: str = "You are Saleha, an expert autonomous AI coding assistant. Think carefully before writing code.") -> Dict[str, Any]:
        """Formats the verified sample into standard ChatML messages for SFT / RLVR."""
        assistant_content = f"<think>\n{self.reasoning_trace.strip()}\n</think>\n\n```python\n{self.code_solution.strip()}\n```"
        return {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": self.prompt.strip()},
                {"role": "assistant", "content": assistant_content},
            ],
            "metadata": {
                "id": self.sample_id,
                "difficulty": self.difficulty,
                "verified": self.verified,
                "execution_time_ms": round(self.execution_time_ms, 2),
            },
        }


@dataclass
class RLVRIngestionResult:
    total_fetched: int = 0
    verified_passed: int = 0
    rejected_syntax: int = 0
    rejected_test_failure: int = 0
    rejected_timeout: int = 0
    exported_path: str = ""
    duration_sec: float = 0.0
    errors: List[str] = field(default_factory=list)


class RLVRDatasetIngester:
    """Ingests, sandboxes, and exports verified RLVR reasoning datasets."""

    DEFAULT_DATASET = "allenai/rlvr-code-data-python-r1-format-filtered"

    def __init__(
        self,
        dataset_name: str = DEFAULT_DATASET,
        sandbox_timeout_sec: float = 3.0,
        sandbox_memory_mb: int = 128,
        output_dir: Optional[str] = None,
    ) -> None:
        self.dataset_name = dataset_name
        self.sandbox_timeout_sec = sandbox_timeout_sec
        self.sandbox_memory_mb = sandbox_memory_mb
        self.output_dir = Path(output_dir or os.path.expanduser("~/.saleha/training"))
        self._sandbox = UniversalSandbox(
            memory_limit_mb=sandbox_memory_mb,
            timeout_sec=sandbox_timeout_sec,
        )

    def fetch_hf_rows(
        self,
        offset: int = 0,
        limit: int = 10,
        config: str = "default",
        split: str = "train",
    ) -> List[Dict[str, Any]]:
        """Fetches a batch of rows directly via HuggingFace Serverless Datasets API."""
        url = (
            f"https://datasets-server.huggingface.co/rows"
            f"?dataset={self.dataset_name}&config={config}&split={split}&offset={offset}&limit={limit}"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "Saleha-RLVR-Ingester/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return [item.get("row", {}) for item in data.get("rows", [])]

    def extract_code_and_reasoning(self, assistant_content: str) -> Tuple[str, str]:
        """Separates <think>...</think> reasoning trace from the final Python code block."""
        reasoning = ""
        think_match = re.search(r"<think>(.*?)</think>", assistant_content, re.DOTALL)
        if think_match:
            reasoning = think_match.group(1).strip()
            rest = assistant_content[think_match.end():]
        else:
            rest = assistant_content

        python_blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", rest, re.DOTALL)
        if python_blocks:
            code = python_blocks[0].strip()
        else:
            # Fallback if no markdown fences exist
            code = rest.strip()

        return reasoning, code

    def parse_ground_truth(self, gt: Any) -> List[str]:
        """Normalizes ground truth assertions into a list of assert statement strings."""
        if isinstance(gt, list):
            return [str(item) for item in gt if item]
        if isinstance(gt, str):
            trimmed = gt.strip()
            if trimmed.startswith("[") and trimmed.endswith("]"):
                try:
                    parsed = json.loads(trimmed)
                    if isinstance(parsed, list):
                        return [str(x) for x in parsed if x]
                except Exception:
                    pass
            return [line.strip() for line in trimmed.splitlines() if line.strip()]
        return []

    def verify_sample(self, code: str, tests: List[str]) -> Tuple[bool, float, str]:
        """
        Executes code + ground-truth tests in UniversalSandbox.
        Returns (passed, execution_time_ms, error_detail).
        """
        if not code.strip():
            return False, 0.0, "Empty code solution"
        if not tests:
            return False, 0.0, "Missing ground truth assertions"

        test_harness = "\n".join(tests)
        combined_payload = f"{code}\n\n# --- Ground Truth Tests ---\n{test_harness}\n"

        result = self._sandbox.run_isolated_python_snippet(
            combined_payload,
            timeout_sec=self.sandbox_timeout_sec,
        )

        if result.passed and result.exit_code == 0:
            return True, result.execution_time_ms, ""

        err_msg = result.error or f"Exit code {result.exit_code}"
        return False, result.execution_time_ms, err_msg

    def ingest_and_verify(
        self,
        limit: int = 10,
        offset: int = 0,
        output_filename: str = "saleha_4b_rlvr.jsonl",
        progress_callback: Optional[Callable[[int, int, bool, str], None]] = None,
        rows_provider: Optional[Callable[[int, int], List[Dict[str, Any]]]] = None,
    ) -> RLVRIngestionResult:
        """
        Ingests problem instances, physically verifies each against ground truth,
        and saves verified ChatML samples to disk.
        """
        start_time = time.monotonic()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        out_path = self.output_dir / output_filename

        result = RLVRIngestionResult(exported_path=str(out_path))

        fetcher = rows_provider or self.fetch_hf_rows
        batch_size = min(limit, 20)
        current_offset = offset
        remaining = limit

        with open(out_path, "a", encoding="utf-8") as out_f:
            while remaining > 0:
                fetch_count = min(remaining, batch_size)
                try:
                    rows = fetcher(current_offset, fetch_count)
                except Exception as e:
                    result.errors.append(f"Fetch error at offset {current_offset}: {e}")
                    break

                if not rows:
                    break

                for row in rows:
                    if result.total_fetched >= limit:
                        break

                    result.total_fetched += 1
                    sample_id = str(row.get("id") or f"sample_{result.total_fetched}")
                    messages = row.get("messages", [])
                    user_prompt = ""
                    assistant_content = ""

                    for m in messages:
                        if m.get("role") == "user":
                            user_prompt = m.get("content", "")
                        elif m.get("role") == "assistant":
                            assistant_content = m.get("content", "")

                    if not user_prompt or not assistant_content:
                        result.rejected_syntax += 1
                        continue

                    reasoning, code = self.extract_code_and_reasoning(assistant_content)
                    tests = self.parse_ground_truth(row.get("ground_truth"))

                    passed, exec_ms, err = self.verify_sample(code, tests)

                    if progress_callback:
                        progress_callback(result.total_fetched, limit, passed, sample_id)

                    if passed:
                        result.verified_passed += 1
                        diff_val = row.get("difficulty")
                        difficulty = int(diff_val) if diff_val is not None and str(diff_val).isdigit() else 1
                        sample = RLVRSample(
                            sample_id=sample_id,
                            prompt=user_prompt,
                            reasoning_trace=reasoning,
                            code_solution=code,
                            ground_truth_tests=tests,
                            difficulty=difficulty,
                            execution_time_ms=exec_ms,
                            verified=True,
                        )
                        chatml_line = json.dumps(sample.to_chatml(), ensure_ascii=False)
                        out_f.write(chatml_line + "\n")
                        out_f.flush()
                    else:
                        if "Timeout" in err or "timed out" in err.lower():
                            result.rejected_timeout += 1
                        else:
                            result.rejected_test_failure += 1

                current_offset += len(rows)
                remaining = limit - result.total_fetched
                if result.total_fetched >= limit:
                    break


        result.duration_sec = time.monotonic() - start_time
        return result
