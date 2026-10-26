"""Unit tests for Z3 SMT Mathematical Policy Prover."""

from pathlib import Path
from saleha.core.verification import (
    MathematicalProofCertificate,
    PolicyVerdict,
    Z3PolicyProver,
)


def test_prove_memory_and_quota_safety() -> None:
    prover = Z3PolicyProver()

    # 1. Safe allocation within limits (50 MB, 60s)
    cert_safe = prover.prove_memory_and_quota_safety(
        requested_memory_bytes=50 * 1024 * 1024,
        requested_timeout_sec=60,
    )
    assert cert_safe.verdict == PolicyVerdict.PROVEN_COMPLIANT
    assert "SMT_Z3" in cert_safe.proof_depth
    assert len(cert_safe.verified_invariants) >= 2
    assert cert_safe.certificate_hash != ""

    # 2. Dangerous allocation exceeding 100 MB limit (200 MB)
    cert_unsafe = prover.prove_memory_and_quota_safety(
        requested_memory_bytes=200 * 1024 * 1024,
        requested_timeout_sec=60,
    )
    assert cert_unsafe.verdict == PolicyVerdict.VIOLATION_POSSIBLE
    assert cert_unsafe.counterexample is not None

    # 3. Invalid negative memory
    cert_neg = prover.prove_memory_and_quota_safety(
        requested_memory_bytes=-1024,
        requested_timeout_sec=10,
    )
    assert cert_neg.verdict == PolicyVerdict.VIOLATION_POSSIBLE


def test_prove_path_containment(tmp_path: Path) -> None:
    workspace = tmp_path / "safe_workspace"
    workspace.mkdir()
    prover = Z3PolicyProver(workspace_root=workspace)

    # 1. Contained safe path
    cert_safe = prover.prove_path_containment("src/app/main.py", allowed_dir=workspace)
    assert cert_safe.verdict == PolicyVerdict.PROVEN_COMPLIANT

    # 2. Path traversal attack
    cert_escape = prover.prove_path_containment("../../etc/passwd", allowed_dir=workspace)
    assert cert_escape.verdict == PolicyVerdict.VIOLATION_POSSIBLE
    assert cert_escape.counterexample is not None


def test_prove_database_mutation_policy() -> None:
    prover = Z3PolicyProver()

    # 1. Read-only query on sensitive table is permitted
    cert_read = prover.prove_database_mutation_policy(
        target_table="prod_users",
        sql_operation="SELECT",
    )
    assert cert_read.verdict == PolicyVerdict.PROVEN_COMPLIANT

    # 2. Write operation on staging table is permitted
    cert_stage = prover.prove_database_mutation_policy(
        target_table="staging_orders",
        sql_operation="INSERT",
    )
    assert cert_stage.verdict == PolicyVerdict.PROVEN_COMPLIANT

    # 3. Write / Drop operation on prod table is mathematically forbidden
    cert_drop = prover.prove_database_mutation_policy(
        target_table="prod_users",
        sql_operation="DROP",
    )
    assert cert_drop.verdict == PolicyVerdict.VIOLATION_POSSIBLE
    assert cert_drop.counterexample == {"table": "prod_users", "operation": "DROP"}
