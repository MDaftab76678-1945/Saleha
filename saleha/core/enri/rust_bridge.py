"""Native Rust Bridge for ENRI Core.

Connects ENRI's event, routing, and execution layers to Saleha's compiled Rust
binaries and PyO3 extension without mocks or silent fallbacks:
- `ik.exe` (intent-kernel): tamper-evident SHA-256 hash-chained proof anchor.
- `saleha-executor.exe`: native sovereign execution & guardrail telemetry.
- `inference_router.pyd` (agent-inference-router): PyO3 native tier router.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from saleha.core.platform.inference_router_bridge import (
    RustInferenceRouterUnavailable,
    rust_inference_router,
)
from saleha.core.platform.intent_kernel import append_event, find_ik, verify_ledger
from saleha.core.platform.sovereign_executor import (
    SovereignExecutionResult,
    find_sovereign_executor,
    run_sovereign_executor,
)


@dataclass(frozen=True)
class RustAnchorReceipt:
    """Measured outcome of anchoring an ENRI event in the Rust intent kernel."""

    ok: bool
    available: bool
    event_hash: str
    detail: str


@dataclass(frozen=True)
class RustNativeStatus:
    """Physical availability of compiled Rust components."""

    intent_kernel_path: str | None
    sovereign_executor_path: str | None
    inference_router_available: bool


class ENRINativeRustBridge:
    """Connects ENRI directly to compiled Rust kernel, executor, and PyO3 router."""

    def __init__(self, register_local_node: bool = True) -> None:
        if (
            register_local_node
            and rust_inference_router.is_available()
            and rust_inference_router.get_node_count() == 0
        ):
            rust_inference_router.register_node("local-ollama-3b", 0.1, 45.0, 0.0, True)

    def capabilities_status(self) -> RustNativeStatus:
        """Report physical availability of Rust binaries and PyO3 extension."""
        return RustNativeStatus(
            intent_kernel_path=find_ik(),
            sovereign_executor_path=find_sovereign_executor(),
            inference_router_available=rust_inference_router.is_available(),
        )

    def anchor_event(
        self,
        proof_path: Path,
        mission: str,
        event_name: str,
        input_data: Any,
        output_data: Any,
    ) -> RustAnchorReceipt:
        """Append an ENRI event to a SHA-256 hash-chained Rust proof ledger."""
        res = append_event(
            proof_path=str(proof_path),
            mission=mission,
            event=event_name,
            input_data=input_data,
            output_data=output_data,
        )
        return RustAnchorReceipt(
            ok=bool(res.get("ok", False)),
            available=bool(res.get("available", False)),
            event_hash=str(res.get("hash", "")),
            detail=str(res.get("detail", "anchored")),
        )

    def verify_anchor_chain(self, proof_path: Path) -> dict[str, Any]:
        """Verify the entire SHA-256 anchor chain using the Rust intent kernel."""
        return verify_ledger(str(proof_path))

    def execute_sovereign_task(
        self,
        task: str,
        agent_did: str = "did:saleha:enri-core",
        tier: str = "sovereign",
        timeout: float = 30.0,
    ) -> SovereignExecutionResult:
        """Run a task telemetry cycle through the compiled saleha-executor binary."""
        return run_sovereign_executor(
            task=task,
            agent_did=agent_did,
            tier=tier,
            timeout=timeout,
        )

    def route_native(
        self,
        task_id: str,
        prompt: str,
        complexity_score: float,
        privacy_required: bool = True,
        max_budget_usd: float = 0.0,
    ) -> dict[str, Any]:
        """Call the compiled PyO3 Rust InferenceRouter; fails closed if absent."""
        if not rust_inference_router.is_available():
            raise RustInferenceRouterUnavailable(
                rust_inference_router.import_error() or "inference_router unavailable"
            )
        return rust_inference_router.route(
            task_id=task_id,
            prompt=prompt,
            complexity_score=float(complexity_score),
            privacy_required=bool(privacy_required),
            max_budget_usd=float(max_budget_usd),
        )
