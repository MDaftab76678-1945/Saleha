"""Integration tests for ENRINativeRustBridge against real Rust binaries."""

from __future__ import annotations

from pathlib import Path

from saleha.core.enri import ENRINativeRustBridge, ENRISimulator


def test_enri_native_rust_bridge_end_to_end(tmp_path: Path) -> None:
    bridge = ENRINativeRustBridge()
    status = bridge.capabilities_status()
    assert status.intent_kernel_path is not None
    assert status.sovereign_executor_path is not None
    assert status.inference_router_available is True

    # 1. Anchor real ENRI simulator event into Rust intent-kernel SHA-256 ledger
    sim = ENRISimulator()
    step = sim.step(subject="enri", action="dna_evolved", obj="genome_v2")
    proof_file = tmp_path / "enri_anchors.jsonl"

    r1 = bridge.anchor_event(
        proof_path=proof_file,
        mission="enri-pass-69",
        event_name=step.event.action,
        input_data={"seq": step.event.seq, "subject": step.event.subject},
        output_data={"event_id": step.event.event_id, "genome": step.active_genome_hash},
    )
    assert r1.ok is True
    assert r1.available is True
    assert len(r1.event_hash) >= 16

    verified = bridge.verify_anchor_chain(proof_file)
    assert verified["available"] is True
    assert verified["valid"] is True
    assert verified["events"] >= 1

    # 2. Tampering with the proof file must be caught by the Rust kernel
    tampered = proof_file.read_text(encoding="utf-8").replace("dna_evolved", "tampered_evt")
    proof_file.write_text(tampered, encoding="utf-8")
    broken = bridge.verify_anchor_chain(proof_file)
    assert broken["valid"] is False

    # 3. Execute real sovereign Rust executor binary
    exec_res = bridge.execute_sovereign_task(task="enri_verify_step")
    assert exec_res.success is True
    assert exec_res.audit_chain_intact is True

    # 4. Route through compiled PyO3 inference_router.pyd
    routed = bridge.route_native(
        task_id="enri-route-1",
        prompt="verify local topology",
        complexity_score=0.2,
        privacy_required=True,
        max_budget_usd=0.0,
    )
    assert isinstance(routed, dict)
    assert routed.get("node_id") == "local-ollama-3b"
    assert routed.get("estimated_cost_usd") == 0.0
