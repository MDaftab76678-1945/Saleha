"""
Saleha Verification: Sovereign Smart Contract & TLA+ Consensus Verifier.

Two different kinds of check, labelled honestly:

1. Solidity structural audit -- static pattern checks over comment-stripped
   source. These catch missing guards and obvious ordering mistakes; they are
   not a formal proof and do not cover every path.
2. TLA+ consensus check -- structural presence checks on the spec text, plus a
   Z3 proof of the quorum-intersection arithmetic. Z3 proves the arithmetic
   inequality; it does not model or prove the TLA+ specification itself.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

_REPO_ROOT = Path(__file__).resolve().parents[3]


@dataclass
class ContractAuditReport:
    """Outcome of formal invariant audit on a smart contract file."""
    contract_file: str
    invariants_found: List[str]
    has_fund_conservation: bool
    has_reentrancy_protection: bool
    has_access_control: bool
    state_machine_acyclic: bool
    is_compliant: bool
    violations: List[str] = field(default_factory=list)
    analysis_kind: str = "static_structural"


@dataclass
class TLAPropertyReport:
    """Outcome of formal consensus verification on a TLA+ specification."""
    spec_file: str
    properties_checked: List[str]
    quorum_intersection_proved: bool
    two_chain_safety_valid: bool
    locked_qc_safety_valid: bool
    smt_model_verified: bool
    is_compliant: bool
    details: Dict[str, Any] = field(default_factory=dict)
    analysis_kind: str = "static_structural+z3_arithmetic"


@dataclass
class SovereignChainVerificationReport:
    """Combined audit report for sovereign contracts and consensus specifications."""
    contract_report: Optional[ContractAuditReport] = None
    tla_report: Optional[TLAPropertyReport] = None
    is_fully_verified: bool = False
    summary: str = ""


class SovereignChainVerifier:
    """
    Formal invariant and consensus proof verifier for on-chain escrows and TLA+ specs.
    """

    def __init__(self) -> None:
        pass

    @staticmethod
    def _strip_solidity_comments(code: str) -> str:
        """Remove Solidity comments so a phrase in a comment cannot satisfy a check."""
        without_block = re.sub(r"/\*.*?\*/", "", code, flags=re.DOTALL)
        return re.sub(r"//[^\n]*", "", without_block)

    @staticmethod
    def _strip_tla_comments(code: str) -> str:
        """Remove TLA+ comments (`\\*` line and `(* ... *)` block)."""
        without_block = re.sub(r"\(\*.*?\*\)", "", code, flags=re.DOTALL)
        return re.sub(r"\\\*[^\n]*", "", without_block)

    def audit_solidity_contract(
        self,
        file_path: Optional[str] = None,
    ) -> ContractAuditReport:
        """
        Runs static structural checks over a Solidity contract.

        These checks are heuristic: they look for the presence of guards and
        for state mutation before an external value call. They are not a formal
        verification and should not be reported as one.
        """
        target = Path(file_path) if file_path else (_REPO_ROOT / "contracts" / "EscrowMarketplace.sol")
        if not target.is_file():
            return ContractAuditReport(
                contract_file=str(target),
                invariants_found=[],
                has_fund_conservation=False,
                has_reentrancy_protection=False,
                has_access_control=False,
                state_machine_acyclic=False,
                is_compliant=False,
                violations=[f"Contract file not found: {target}"],
            )

        raw_code = target.read_text(encoding="utf-8", errors="replace")
        code = self._strip_solidity_comments(raw_code)
        violations: List[str] = []
        invariants_found: List[str] = []

        # 1. Fund Conservation Check: a tracked total, a mutation, and a
        # balance comparison. A comment saying "Fund Conservation" is not one.
        tracks_total = bool(re.search(r"\btotalLockedFunds\b", code))
        mutates_total = bool(re.search(r"totalLockedFunds\s*[+-]=", code))
        compares_balance = "address(this).balance" in code
        has_fund_conservation = tracks_total and mutates_total and compares_balance
        if has_fund_conservation:
            invariants_found.append("INV-1: Fund Conservation (structural)")
        else:
            violations.append(
                "Missing structural fund-conservation evidence "
                "(tracked total + mutation + balance comparison)"
            )

        # 2. State Machine Check
        has_state_enum = "enum TaskState" in code or "enum EscrowState" in code
        has_state_modifier = "modifier inState" in code or "require(task.state ==" in code
        state_machine_acyclic = bool(has_state_enum and has_state_modifier)
        if state_machine_acyclic:
            invariants_found.append("INV-2: State Machine Forward DAG (structural)")
        else:
            violations.append("State machine transitions lack explicit state guard modifier")

        # 3. Access Control Check
        has_access_control = (
            "onlyRequester" in code
            or "onlyClaimant" in code
            or "msg.sender ==" in code
        )
        if has_access_control:
            invariants_found.append("INV-3: Access Control Authorization (structural)")
        else:
            violations.append("Missing caller authorization modifiers")

        # 4. Reentrancy / Effects-before-Interactions Check. The state must be
        # decremented before the external value call in the same function body.
        has_reentrancy_protection = (
            "nonReentrant" in code
            or bool(re.search(r"tasks\[taskId\]\.state\s*=\s*TaskState::Paid;.*call\{value:", code, re.DOTALL))
            or bool(re.search(r"totalLockedFunds\s*-=.*call\{value:", code, re.DOTALL))
        )
        if has_reentrancy_protection:
            invariants_found.append("INV-4: Reentrancy Invariant (structural)")
        else:
            violations.append("Potential reentrancy: state mutation not verified before external call")

        is_compliant = len(violations) == 0

        return ContractAuditReport(
            contract_file=str(target),
            invariants_found=invariants_found,
            has_fund_conservation=has_fund_conservation,
            has_reentrancy_protection=has_reentrancy_protection,
            has_access_control=has_access_control,
            state_machine_acyclic=state_machine_acyclic,
            is_compliant=is_compliant,
            violations=violations,
            analysis_kind="static_structural",
        )

    def verify_tla_consensus(
        self,
        file_path: Optional[str] = None,
    ) -> TLAPropertyReport:
        """
        Runs structural checks on a TLA+ spec and a Z3 proof of the
        quorum-intersection arithmetic.

        Z3 does not parse or model the TLA+ file. `smt_model_verified` therefore
        means "the arithmetic theorem was machine-proved", not "the spec was
        formally verified".
        """
        target = Path(file_path) if file_path else (_REPO_ROOT / "rust" / "specs-tla" / "HotStuffExtension.tla")
        if not target.is_file():
            return TLAPropertyReport(
                spec_file=str(target),
                properties_checked=[],
                quorum_intersection_proved=False,
                two_chain_safety_valid=False,
                locked_qc_safety_valid=False,
                smt_model_verified=False,
                is_compliant=False,
                details={"error": f"TLA spec file not found: {target}"},
            )

        content = self._strip_tla_comments(
            target.read_text(encoding="utf-8", errors="replace")
        )
        properties_checked: List[str] = []

        # 1. Two-chain commit rule check (structural)
        two_chain_valid = "TwoChainCommitted" in content and "MaxByzantine" in content
        if two_chain_valid:
            properties_checked.append("TwoChainCommitted: 2-chain commit rule (structural)")

        # 2. Locked QC safety check (structural)
        locked_qc_valid = "LockedQCSafety" in content and "hs_locked_qc" in content
        if locked_qc_valid:
            properties_checked.append("LockedQCSafety: locked QC safety (structural)")

        # 3. Z3 proof of the quorum-intersection arithmetic.
        # Theorem: for n >= 3f + 1 and q >= n - f, any two quorums intersect in
        # at least f + 1 nodes (inclusion-exclusion: 2q - n >= f + 1).
        smt_proved = False
        details: Dict[str, Any] = {
            "analysis_kind": "static_structural+z3_arithmetic",
            "z3_checked": False,
        }

        try:
            import z3  # type: ignore

            solver = z3.Solver()
            n = z3.Int("n")
            f = z3.Int("f")
            q = z3.Int("q")
            intersection = z3.Int("intersection")

            solver.add(f >= 0)
            solver.add(n >= 3 * f + 1)
            solver.add(q >= n - f)
            solver.add(q <= n)
            solver.add(intersection == 2 * q - n)

            solver.push()
            solver.add(intersection < f + 1)
            check = solver.check()
            details["z3_checked"] = True

            if check == z3.unsat:
                smt_proved = True
                details["smt_proof"] = (
                    "Z3 returned unsat for the counterexample: the arithmetic "
                    "quorum-intersection bound holds. The TLA+ spec was not modelled."
                )
            elif check == z3.sat:
                details["smt_proof"] = f"Z3 found a counterexample: {solver.model()}"
            else:
                details["smt_proof"] = f"Z3 returned unknown: {solver.reason_unknown()}"
            solver.pop()

        except ImportError:
            details["smt_proof"] = (
                "Z3 is not installed; the quorum arithmetic was not machine-checked."
            )

        is_compliant = two_chain_valid and locked_qc_valid and smt_proved

        return TLAPropertyReport(
            spec_file=str(target),
            properties_checked=properties_checked,
            quorum_intersection_proved=smt_proved,
            two_chain_safety_valid=two_chain_valid,
            locked_qc_safety_valid=locked_qc_valid,
            smt_model_verified=smt_proved,
            is_compliant=is_compliant,
            details=details,
            analysis_kind="static_structural+z3_arithmetic",
        )

    def verify_all(
        self,
        contract_path: Optional[str] = None,
        spec_path: Optional[str] = None,
    ) -> SovereignChainVerificationReport:
        """
        Runs both smart contract audit and consensus specification verification.
        """
        contract_rep = self.audit_solidity_contract(contract_path)
        tla_rep = self.verify_tla_consensus(spec_path)

        all_valid = contract_rep.is_compliant and tla_rep.is_compliant
        summary = (
            f"Contract: compliant={contract_rep.is_compliant} ({len(contract_rep.invariants_found)} invariants) | "
            f"TLA+: compliant={tla_rep.is_compliant} (quorum proved={tla_rep.quorum_intersection_proved})"
        )

        return SovereignChainVerificationReport(
            contract_report=contract_rep,
            tla_report=tla_rep,
            is_fully_verified=all_valid,
            summary=summary,
        )
