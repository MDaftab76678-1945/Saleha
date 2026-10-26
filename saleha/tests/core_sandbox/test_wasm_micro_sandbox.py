"""Unit tests for Microsecond Wasm & WASI Component Sandbox Engine."""

from saleha.core.sandbox import (
    MicroExecutionReport,
    MicroSandboxConfig,
    WASICapability,
    WasmMicroSandbox,
)


def test_wasm_micro_sandbox_zero_ambient_authority() -> None:
    sandbox = WasmMicroSandbox()

    # Register tool requiring outbound network
    sandbox.register_tool(
        name="fetch_weather",
        handler=lambda args: f"weather in {args['city']}: sunny",
        required_capabilities=WASICapability.NETWORK_OUTBOUND,
    )

    # 1. Execution without granted capability must fail instantly (Deny-by-default)
    report_denied = sandbox.execute_tool("fetch_weather", {"city": "Berlin"})
    assert report_denied.success is False
    assert "Zero-Ambient-Authority Violation" in (report_denied.error_message or "")

    # 2. Grant capability and verify execution
    sandbox.grant_capability(WASICapability.NETWORK_OUTBOUND)
    report_allowed = sandbox.execute_tool("fetch_weather", {"city": "Berlin"})
    assert report_allowed.success is True
    assert report_allowed.output == "weather in Berlin: sunny"
    assert "NETWORK_OUTBOUND" in report_allowed.capabilities_used
    assert report_allowed.cold_start_micros >= 0.0


def test_wasm_micro_sandbox_memory_wall() -> None:
    cfg = MicroSandboxConfig(max_memory_bytes=500)  # 500 bytes hard wall
    sandbox = WasmMicroSandbox(config=cfg)

    sandbox.register_tool(
        name="echo",
        handler=lambda args: args["data"],
        required_capabilities=WASICapability.NONE,
    )

    # Payload exceeding memory wall
    huge_data = {"data": "X" * 1000}
    report = sandbox.execute_tool("echo", huge_data)
    assert report.success is False
    assert "exceeds Wasm memory wall" in (report.error_message or "")
