"""
Saleha Core: SPICS (Self-Play Invariant Code Synthesis) & Property Fuzzing Engine

Runs a candidate Python function against a chaotic payload corpus inside a
sandboxed subprocess and counts how many calls return without raising.

Honest scope:
- The candidate code is really executed; every pass/fail comes from the
  subprocess result, never from inspecting the payload type.
- A call counts as a pass only when it returns normally. Exceptions,
  timeouts and blocked/sandboxed runs count as failures.
- No hardened patch is synthesized. Rewriting a function into a blanket
  try/except stub hides the failure instead of fixing it, so
  ``hardened_patch_code`` is always None and ``hardening_note`` names the
  payloads that crashed.
"""

from __future__ import annotations

import ast
import json
import random
import time
from dataclasses import dataclass
from typing import Any, List, Optional

from saleha.core.harness.code_executor import CodeExecutor
from saleha.core.security.safety_patterns import check_dangerous

_RESULT_MARKER = "__SPICS_RESULT__"


@dataclass
class FuzzPropertyResult:
    function_name: str
    total_fuzz_trials: int
    passed_trials: int
    failed_trials: int
    crashed_payloads: List[Any]
    invariant_resilience_pct: float
    execution_time_ms: float
    hardened_patch_code: Optional[str] = None
    hardening_note: str = ""
    blocked_reason: Optional[str] = None
    is_real_execution: bool = True


class SPICSFuzzEngine:
    """Property-based invariant fuzz auditor that executes the target code."""

    def __init__(self, default_trials: int = 100, timeout_sec: int = 20) -> None:
        if not isinstance(default_trials, int) or isinstance(default_trials, bool):
            raise ValueError("default_trials must be an integer")
        if default_trials < 1:
            raise ValueError("default_trials must be at least 1")
        if not isinstance(timeout_sec, int) or isinstance(timeout_sec, bool) or timeout_sec < 1:
            raise ValueError("timeout_sec must be a positive integer")
        self.default_trials = default_trials
        self.timeout_sec = timeout_sec

    def _generate_fuzz_corpus(self, num_trials: int) -> List[Any]:
        """Generates diverse, chaotic fuzz test payloads."""
        if not isinstance(num_trials, int) or isinstance(num_trials, bool) or num_trials < 1:
            raise ValueError("num_trials must be a positive integer")
        corpus: List[Any] = [
            None,
            0,
            -1,
            999999999999999999,
            float("inf"),
            float("-inf"),
            float("nan"),
            "",
            "   ",
            "\x00\xff\xfe",
            "\U0001F680\U0001F525\U00002728",
            [],
            [None, 0, ""],
            {},
            {"nested": {"deep": [None]}},
            True,
            False,
        ]
        rng = random.Random(1337)
        while len(corpus) < num_trials:
            corpus.append(
                rng.choice(
                    [
                        rng.randint(-100000, 100000),
                        "".join(chr(rng.randint(32, 126)) for _ in range(10)),
                        [rng.randint(0, 100) for _ in range(5)],
                        {"key": rng.random()},
                    ]
                )
            )
        return corpus[:num_trials]

    @staticmethod
    def _build_driver(code: str, function_name: str, payloads: List[Any]) -> str:
        """Builds the trusted driver that calls the candidate once per payload."""
        spec = json.dumps({"code": code, "function": function_name, "payloads": payloads})
        return f"""
import json

SPEC = json.loads({spec!r})
namespace = {{}}
results = []
try:
    exec(compile(SPEC["code"], "<candidate>", "exec"), namespace)
    fn = namespace.get(SPEC["function"])
    if not callable(fn):
        results.append({{"ok": False, "error": "function_not_found"}})
    else:
        for payload in SPEC["payloads"]:
            try:
                fn(payload)
                results.append({{"ok": True}})
            except BaseException as exc:
                results.append(
                    {{"ok": False, "error": type(exc).__name__ + ": " + str(exc)[:200]}}
                )
except BaseException as exc:
    results.append({{"ok": False, "error": "load_failed: " + type(exc).__name__ + ": " + str(exc)[:200]}})

print({_RESULT_MARKER!r} + json.dumps(results))
"""

    def fuzz_test_code(
        self,
        code: str,
        function_name: str = "solve",
        num_trials: Optional[int] = None,
    ) -> FuzzPropertyResult:
        """Executes the candidate function against the payload corpus."""
        start_t = time.perf_counter()
        if not isinstance(code, str) or not code.strip():
            raise ValueError("code must be a non-empty string")
        if not isinstance(function_name, str) or not function_name.strip():
            raise ValueError("function_name must be a non-empty string")
        trials = self.default_trials if num_trials is None else num_trials
        if not isinstance(trials, int) or isinstance(trials, bool) or trials < 1:
            raise ValueError("num_trials must be a positive integer")
        corpus = self._generate_fuzz_corpus(trials)

        def _failed(reason: str) -> FuzzPropertyResult:
            duration = (time.perf_counter() - start_t) * 1000.0
            return FuzzPropertyResult(
                function_name=function_name,
                total_fuzz_trials=trials,
                passed_trials=0,
                failed_trials=trials,
                crashed_payloads=[reason],
                invariant_resilience_pct=0.0,
                execution_time_ms=round(duration, 2),
                hardening_note="Not executed; no patch generated.",
                blocked_reason=reason,
                is_real_execution=False,
            )

        try:
            ast.parse(code)
        except SyntaxError as exc:
            return _failed(f"SyntaxError: {exc.msg}")

        danger = check_dangerous(code)
        if danger is not None:
            return _failed(f"Blocked by safety screen: {danger.description}")

        driver = self._build_driver(code, function_name, corpus)
        executor = CodeExecutor(timeout=self.timeout_sec, audit=False)
        execution = executor.execute(driver, allow_dangerous=True)
        if execution.blocked:
            return _failed(f"Sandbox blocked execution: {execution.block_reason}")
        if not execution.success:
            reason = execution.error.strip() or f"driver exited with code {execution.exit_code}"
            return _failed(f"Execution failed: {reason[:300]}")

        payload_results: Optional[List[dict]] = None
        for line in execution.output.splitlines():
            if line.startswith(_RESULT_MARKER):
                try:
                    payload_results = json.loads(line[len(_RESULT_MARKER):])
                except json.JSONDecodeError:
                    payload_results = None
        if isinstance(payload_results, list) and len(payload_results) == 1:
            single = payload_results[0]
            single_error = single.get("error", "") if isinstance(single, dict) else ""
            if "function_not_found" in single_error or "load_failed" in single_error:
                return _failed(single_error)
        if not isinstance(payload_results, list) or len(payload_results) != trials:
            return _failed("Driver produced no parseable per-payload results.")

        passed = 0
        crashes: List[str] = []
        for payload, result in zip(corpus, payload_results, strict=True):
            if isinstance(result, dict) and result.get("ok") is True:
                passed += 1
            else:
                error = result.get("error", "unknown") if isinstance(result, dict) else "malformed"
                crashes.append(f"{payload!r} -> {error}")

        duration = (time.perf_counter() - start_t) * 1000.0
        resilience = round((passed / trials) * 100.0, 1)
        note = (
            "No crashes observed across the executed corpus."
            if not crashes
            else "Crashes observed; review the payloads above. No patch was synthesized."
        )
        return FuzzPropertyResult(
            function_name=function_name,
            total_fuzz_trials=trials,
            passed_trials=passed,
            failed_trials=len(crashes),
            crashed_payloads=crashes[:5],
            invariant_resilience_pct=resilience,
            execution_time_ms=round(duration, 2),
            hardened_patch_code=None,
            hardening_note=note,
        )


spics_fuzz_engine = SPICSFuzzEngine()
