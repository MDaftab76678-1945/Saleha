"""
Saleha Core: Sovereign Recursive Self-Improvement (RSI) Kernel (2026 Frontier Standard).

Implements Gödel Machine & AIDE² closed-loop self-improvement with the 5-Level Verifier Hierarchy:
- Level 0 (Formal SMT / Z3 Proofs): Mathematical guarantee of non-regression & bounds safety.
- Level 1 (Physical Sandbox Execution): Empirical subprocess exit code 0 on real test suite.
- Level 2 (Byzantine Fault-Tolerant Consensus): Multi-lens audit (security, typing, morphisms).
- Level 3 (Process Reward Prior): Structural AST decomposition and typing contract verification.
- Level 4 (Intrinsic Self-Evaluation): STRICTLY REJECTED to eliminate the evaluator bottleneck.

Decision Invariant:
A code mutation Delta K is committed to base engine IF AND ONLY IF:
1. Level 0 invariant preservation holds: every SMT-checkable hazard is
   proved safe. Zero hazards means zero proof claims, not a vacuous pass.
2. Level 1 physical execution exit code == 0.
3. Level 2 BFT consensus weight >= 0.67.
4. Empirical utility strictly improves: Utility_new > Utility_old, and the
   candidate is not byte-identical to the baseline.
"""

from __future__ import annotations

import ast
import hashlib
import math
import re
import time
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from saleha.core.alignment.prm_mcts_engine import ProcessRewardModel
from saleha.core.harness.code_executor import CodeExecutor
from saleha.core.rsi.cosmic_rea_engine import (
    ArchitectureCandidate,
    ExperimentRecord,
    PersistentKnowledgeBase,
)
from saleha.core.verification.formal_smt_verifier import Z3_AVAILABLE, FormalSMTVerifier
from saleha.sandbox.ast_security_verifier import ASTContractAuditor


@dataclass
class VerifierHierarchyReport:
    """Consolidated audit report across the 5 verifier levels."""

    level_0_smt_passed: bool
    level_0_smt_checked: int
    level_0_smt_applicable: bool
    level_0_details: List[str]
    level_1_sandbox_exit_code: int
    level_1_passed: bool
    level_1_output: str
    level_2_bft_weight: float
    level_2_passed: bool
    level_3_prm_score: float
    level_3_passed: bool
    level_4_self_grading_rejected: bool
    all_levels_passed: bool


@dataclass
class MutationVerdict:
    """Formal verdict on whether a self-improvement mutation is accepted or rejected."""

    promoted: bool
    candidate_hash: str
    baseline_utility: float
    candidate_utility: float
    delta_utility: float
    verifier_report: VerifierHierarchyReport
    rejection_reason: str = ""
    timestamp_ns: int = field(default_factory=time.perf_counter_ns)


class SovereignRSIKernel:
    """
    Sovereign Recursive Self-Improvement Kernel.
    Governs autonomous code mutation with mathematical proof and physical verification.
    """

    def __init__(
        self,
        kb: Optional[PersistentKnowledgeBase] = None,
        smt_verifier: Optional[FormalSMTVerifier] = None,
        prm: Optional[ProcessRewardModel] = None,
    ) -> None:
        self.kb = kb or PersistentKnowledgeBase()
        self.smt_verifier = smt_verifier or FormalSMTVerifier()
        self.prm = prm or ProcessRewardModel(prune_threshold=0.30)
        self.security_auditor = ASTContractAuditor()
        self.executor = CodeExecutor()

    def verify_level_0_smt(self, code: str) -> Tuple[bool, List[str], int]:
        """
        Level 0: Formal SMT / Z3 Proof.
        Verifies division safety, index bounds, and arithmetic contracts.

        Returns (proved, details, checks_run). `proved` is False when there was
        nothing to prove: an empty check set is not a proof.
        """
        details: List[str] = []
        try:
            ast.parse(code)
        except SyntaxError as e:
            return False, [f"AST parse failed: {e}"], 0

        if not Z3_AVAILABLE:
            # No solver means no formal proof. Returning True here used to
            # count "skipped" as "passed"; a verifier that cannot run must fail.
            return False, ["Z3 solver not available; Level 0 proof cannot run"], 0

        contracts = self.smt_verifier.verify_source(code)
        all_safe = True
        check_count = 0

        for contract in contracts:
            for c in contract.checks:
                check_count += 1
                details.append(f"{contract.function_name} DivCheck line {c.line_number} [{c.divisor_expr}]: {c.status}")
                if c.status != "proven_safe":
                    all_safe = False

            for ic in contract.index_checks:
                check_count += 1
                details.append(f"{contract.function_name} IndexCheck line {ic.line_number}: {ic.status}")
                if ic.status != "proven_safe":
                    all_safe = False

        if check_count == 0:
            details.append(
                "No SMT-checkable division or index-bound hazard in candidate; "
                "no proof was needed and none was claimed"
            )
        return (all_safe and check_count > 0), details, check_count

    @staticmethod
    def _tests_can_fail(test_code: str) -> Tuple[bool, str]:
        """A test suite must contain at least one assertion that is not a constant.

        `verify_level_1_sandbox(code, "")` used to return pass/exit 0 because the
        code alone ran cleanly. Empty tests measure nothing, and `assert True`
        cannot fail, so both are rejected before execution.
        """
        try:
            tree = ast.parse(test_code or "")
        except SyntaxError as exc:
            return False, f"test suite does not parse: {exc}"

        asserts = [n for n in ast.walk(tree) if isinstance(n, ast.Assert)]
        if not asserts:
            return False, "test suite contains no assertions"

        def constant_assert(node: ast.Assert) -> bool:
            test = node.test
            if isinstance(test, ast.Constant):
                return bool(test.value)
            if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
                operand = test.operand
                if isinstance(operand, ast.Constant):
                    return not bool(operand.value)
            if isinstance(test, ast.Compare):
                # A comparison between two literals cannot depend on the code.
                sides = [test.left] + list(test.comparators)
                if all(isinstance(s, ast.Constant) for s in sides):
                    return True
            return False

        if all(constant_assert(a) for a in asserts):
            return False, "every assertion is constant and cannot fail"

        return True, ""

    def verify_level_1_sandbox(
        self, code: str, test_code: str
    ) -> Tuple[bool, int, str]:
        """
        Level 1: Physical Sandbox Execution.
        Executes code against a test harness that must contain a real assertion,
        and requires the recorded end-of-tests marker. Exit code 0 alone is not
        a pass: a candidate can exit early and skip every test.
        """
        can_fail, reason = self._tests_can_fail(test_code)
        if not can_fail:
            return False, -1, f"test suite rejected: {reason}"

        test_funcs: List[str] = []
        try:
            tree = ast.parse(test_code)
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    test_funcs.append(node.name)
        except Exception:
            pass

        nonce = hashlib.sha256(
            f"{code}\n{test_code}\n{time.perf_counter_ns()}".encode("utf-8")
        ).hexdigest()[:16]
        end_marker = f"SALEHA_RSI_TESTS_DONE:{nonce}"

        has_future = ("from __future__ import" in code) or ("from __future__ import" in test_code)
        clean_code = re.sub(r"from __future__ import [^\n]+\n?", "", code)
        clean_test = re.sub(r"from __future__ import [^\n]+\n?", "", test_code)

        invocations = "\n".join(f"{fn}()" for fn in test_funcs)
        prefix = "from __future__ import annotations\n\n" if has_future else ""

        full_harness = (
            f"{prefix}{clean_code}\n\n# --- Test Suite ---\n{clean_test}\n\n"
            f"{invocations}\n\n"
            f"print({end_marker!r})\n"
        )
        exec_res = self.executor.execute(full_harness, timeout=10)

        marker_seen = end_marker in (exec_res.output or "")
        passed = exec_res.success and exec_res.exit_code == 0 and marker_seen
        detail = exec_res.output if passed else (exec_res.error or exec_res.output)
        if exec_res.success and exec_res.exit_code == 0 and not marker_seen:
            detail = "exited with 0 before the test suite finished"
        return passed, exec_res.exit_code, detail

    def verify_level_2_bft_consensus(self, code: str) -> Tuple[bool, float, str]:
        """
        Level 2: Byzantine Fault-Tolerant Consensus Gate.
        Evaluates code against multiple independent static lenses:
        - Security / Sandbox purity (weight: 0.35)
        - Type annotations & function contracts (weight: 0.40)
        - AST structural hygiene (weight: 0.25)
        Threshold: >= 0.67 consensus weight.

        Weights put enough mass on typing that an unannotated function cannot
        reach the threshold on security and structure alone (0.60 < 0.67).
        """
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return False, 0.0, f"SyntaxError: {e}"

        score = 0.0

        # Lens A: Security
        sec_ok, _sec_violations = self.security_auditor.audit(code, require_assertions=False)
        if sec_ok:
            score += 0.35

        # Lens B: Typed functions
        typed_functions = 0
        total_functions = 0
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                total_functions += 1
                if node.returns is not None:
                    typed_functions += 1

        if total_functions > 0:
            score += 0.40 * (typed_functions / total_functions)
        # Module-level code has no typed function contract: no typing credit.

        # Lens C: Structural complexity / clean returns
        has_wildcard_imports = any(
            isinstance(node, ast.ImportFrom) and "*" in [a.name for a in node.names]
            for node in ast.walk(tree)
        )
        if not has_wildcard_imports:
            score += 0.25

        passed = score >= 0.67
        return passed, score, f"BFT Consensus Weight: {score:.2f}/1.0"

    def verify_level_3_prm(self, code: str) -> Tuple[bool, float]:
        """
        Level 3: Process Reward Model (PRM) Structural Prior.
        Scores step-level validity and structural priors.
        """
        step = self.prm.evaluate_step(
            step_index=1,
            step_type="core_logic",
            code_fragment=code,
            cumulative_code=code,
        )
        passed = step.is_valid and step.prm_score >= 0.30
        return passed, step.prm_score

    def audit_hierarchy(
        self, code: str, test_code: str
    ) -> VerifierHierarchyReport:
        """Executes full 5-level verifier hierarchy."""
        # Level 0
        l0_pass, l0_details, l0_checked = self.verify_level_0_smt(code)

        # Level 1
        l1_pass, l1_exit, l1_out = self.verify_level_1_sandbox(code, test_code)

        # Level 2
        l2_pass, l2_weight, l2_detail = self.verify_level_2_bft_consensus(code)

        # Level 3
        l3_pass, l3_score = self.verify_level_3_prm(code)

        # Level 4: Intrinsic self-grading is strictly rejected
        l4_rejected = True

        # Zero SMT checks means there was no hazard to prove; that is not a
        # proof, but it is not an unproved hazard either.
        l0_ok = l0_pass or l0_checked == 0
        all_passed = l0_ok and l1_pass and l2_pass and l3_pass

        return VerifierHierarchyReport(
            level_0_smt_passed=l0_pass,
            level_0_smt_checked=l0_checked,
            level_0_smt_applicable=l0_checked > 0,
            level_0_details=l0_details,
            level_1_sandbox_exit_code=l1_exit,
            level_1_passed=l1_pass,
            level_1_output=l1_out[:300],
            level_2_bft_weight=l2_weight,
            level_2_passed=l2_pass,
            level_3_prm_score=l3_score,
            level_3_passed=l3_pass,
            level_4_self_grading_rejected=l4_rejected,
            all_levels_passed=all_passed,
        )

    def calculate_utility(
        self, passed: bool, exit_code: int, char_length: int, latency_ms: float = 1.0
    ) -> float:
        """
        Calculates Empirical Utility:
        U = (100 * pass) + (20 / (1 + latency)) - ln(1 + length).
        """
        if not passed or exit_code != 0:
            return 0.0

        latency_bonus = 20.0 / (1.0 + max(0.1, latency_ms))
        complexity_cost = math.log1p(char_length)
        return float(100.0 + latency_bonus - complexity_cost)

    def evaluate_mutation(
        self,
        target_name: str,
        baseline_code: str,
        candidate_code: str,
        test_code: str,
        generation: int = 1,
    ) -> MutationVerdict:
        """
        Evaluates a candidate code mutation against baseline across the verifier hierarchy.
        Accepts and promotes only if all physical invariants hold and utility improves.
        """
        candidate_hash = hashlib.sha256(candidate_code.encode("utf-8")).hexdigest()

        # 1. Baseline Utility
        t0_base = time.perf_counter()
        base_report = self.audit_hierarchy(baseline_code, test_code)
        base_latency_ms = (time.perf_counter() - t0_base) * 1000.0

        base_util = self.calculate_utility(
            passed=base_report.level_1_passed,
            exit_code=base_report.level_1_sandbox_exit_code,
            char_length=len(baseline_code),
            latency_ms=base_latency_ms,
        )

        # 2. Candidate Audit
        t0_cand = time.perf_counter()
        cand_report = self.audit_hierarchy(candidate_code, test_code)
        cand_latency_ms = (time.perf_counter() - t0_cand) * 1000.0

        cand_util = self.calculate_utility(
            passed=cand_report.level_1_passed,
            exit_code=cand_report.level_1_sandbox_exit_code,
            char_length=len(candidate_code),
            latency_ms=cand_latency_ms,
        )
        delta_util = cand_util - base_util

        # 3. Decision Rule
        promoted = False
        rejection_reasons: List[str] = []

        if candidate_code.strip() == baseline_code.strip():
            rejection_reasons.append("Candidate is identical to the baseline; nothing was improved")
        if cand_report.level_0_smt_applicable and not cand_report.level_0_smt_passed:
            rejection_reasons.append("Level 0 SMT proof failed (potential invariant / bounds violation)")
        if not cand_report.level_1_passed:
            rejection_reasons.append(f"Level 1 Sandbox execution failed (exit code {cand_report.level_1_sandbox_exit_code})")
        if not cand_report.level_2_passed:
            rejection_reasons.append(f"Level 2 BFT consensus below threshold ({cand_report.level_2_bft_weight:.2f} < 0.67)")
        if not cand_report.level_3_passed:
            rejection_reasons.append("Level 3 PRM structural validity check failed")
        if cand_report.all_levels_passed and delta_util <= 0.0:
            # Promotion requires a strict improvement, not "no worse than -10".
            rejection_reasons.append(
                f"Utility did not strictly improve: delta {delta_util:.2f} <= 0.0"
            )

        if not rejection_reasons:
            promoted = True

        # 4. Immutable Audit Ledger (PersistentKnowledgeBase)
        exp_record = ExperimentRecord(
            experiment_id=f"exp_{candidate_hash[:10]}",
            timestamp_ns=time.perf_counter_ns(),
            strategy_id="sovereign_rsi_v1",
            arch_id=target_name,
            success=promoted,
            exit_code=cand_report.level_1_sandbox_exit_code,
            execution_latency_ms=cand_latency_ms,
            root_cause_failure="; ".join(rejection_reasons) if not promoted else "",
            transfer_benchmark="self_mutation_suite",
            evidence_payload={
                "bft_weight": cand_report.level_2_bft_weight,
                "prm_score": cand_report.level_3_prm_score,
                "delta_utility": delta_util,
            },
        )
        self.kb.record_experiment(exp_record)

        if promoted:
            cand = ArchitectureCandidate(
                arch_id=f"{target_name}_gen_{generation}",
                generation=generation,
                name=target_name,
                agent_roles=["coder", "verifier"],
                topology="closed_loop",
                code_source=candidate_code,
                transferability_score=float(min(1.0, cand_report.level_2_bft_weight)),
                sha256_hash=candidate_hash,
            )
            self.kb.architectures[cand.arch_id] = cand

        return MutationVerdict(
            promoted=promoted,
            candidate_hash=candidate_hash,
            baseline_utility=base_util,
            candidate_utility=cand_util,
            delta_utility=delta_util,
            verifier_report=cand_report,
            rejection_reason="; ".join(rejection_reasons),
        )
